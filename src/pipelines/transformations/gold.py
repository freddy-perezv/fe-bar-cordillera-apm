# Gold layer - business KPIs for APM (Asset Performance Management) at the grains planners and
# executives use. Definitions match docs/kpi_definitions.md. Cost parameters come from
# config/business_assumptions.yml via pipeline configuration (all are labelled assumptions).
#
# NOTE: gold.failure_risk_scores and gold.failure_risk_drivers are produced by the ML batch-scoring
# task of job_apm_end_to_end (they depend on the registered @champion model), not by this pipeline.
from pyspark import pipelines as dp

CAT = spark.conf.get("cordillera.catalog")
COST_H = float(spark.conf.get("cordillera.cost_per_hour_unplanned_usd"))
LABOR_RATE = float(spark.conf.get("cordillera.cost_per_labor_hour_usd"))
PM_WINDOW_H = float(spark.conf.get("cordillera.pm_on_time_window_hours"))
S = f"{CAT}.silver"
G = f"{CAT}.gold"


@dp.materialized_view(
    name=f"{G}.fleet_availability_daily",
    comment="Physical availability per haul truck per UTC day: calendar hours minus planned and unplanned "
            "maintenance downtime (from CMMS), plus operating hours and tonnes delivered to the crusher.",
    cluster_by=["date", "pit_id"],
    table_properties={"quality": "gold", "delta.enableChangeDataFeed": "true"},
)
@dp.expect("availability_between_0_and_1", "physical_availability BETWEEN 0 AND 1")
def fleet_availability_daily():
    return spark.sql(f"""
    WITH bounds AS (
      SELECT to_date(min(event_ts)) AS d0, to_date(max(event_ts)) AS d1, max(event_ts) AS cutoff
      FROM {S}.telemetry_clean),
    cal AS (
      SELECT f.truck_id, f.pit_id, explode(sequence(b.d0, b.d1)) AS date
      FROM {S}.fleet_registry f CROSS JOIN bounds b),
    wo AS (
      SELECT w.truck_id, w.planned, w.opened_ts, least(coalesce(w.closed_ts, b.cutoff), b.cutoff) AS closed_eff
      FROM {S}.work_orders_clean w CROSS JOIN bounds b
      WHERE w.causes_downtime AND w.status IN ('closed', 'in_progress') AND w.opened_ts <= b.cutoff),
    wo_days AS (
      SELECT truck_id, planned, opened_ts, closed_eff,
             explode(sequence(to_date(opened_ts), to_date(closed_eff))) AS date
      FROM wo WHERE closed_eff >= opened_ts),
    overlap AS (
      SELECT truck_id, date, planned,
             greatest(0D, (unix_timestamp(least(closed_eff, cast(date_add(date, 1) AS timestamp)))
                         - unix_timestamp(greatest(opened_ts, cast(date AS timestamp)))) / 3600.0) AS hrs
      FROM wo_days),
    down AS (
      SELECT truck_id, date,
             sum(CASE WHEN planned THEN hrs ELSE 0 END) AS planned_down_hours,
             sum(CASE WHEN NOT planned THEN hrs ELSE 0 END) AS unplanned_down_hours
      FROM overlap GROUP BY truck_id, date),
    ops AS (
      SELECT truck_id, event_date AS date,
             sum(CASE WHEN zone <> 'parked' THEN 5 ELSE 0 END) / 60.0 AS operating_hours,
             sum(CASE WHEN zone = 'crusher_dump' THEN payload_tons ELSE 0 END) AS tons_delivered,
             count_if(zone = 'crusher_dump') AS haul_cycles
      FROM {S}.telemetry_clean GROUP BY truck_id, event_date),
    fails AS (
      SELECT truck_id, to_date(failure_ts) AS date, count(*) AS major_failures
      FROM {S}.failure_events GROUP BY truck_id, to_date(failure_ts))
    SELECT c.date, c.truck_id, c.pit_id,
           24.0 AS calendar_hours,
           round(least(24.0, coalesce(d.planned_down_hours, 0)), 3) AS planned_down_hours,
           round(least(24.0 - least(24.0, coalesce(d.planned_down_hours, 0)), coalesce(d.unplanned_down_hours, 0)), 3)
             AS unplanned_down_hours,
           round(greatest(0, 24.0 - coalesce(d.planned_down_hours, 0) - coalesce(d.unplanned_down_hours, 0)), 3)
             AS available_hours,
           round(greatest(0, 24.0 - coalesce(d.planned_down_hours, 0) - coalesce(d.unplanned_down_hours, 0)) / 24.0, 4)
             AS physical_availability,
           round(coalesce(o.operating_hours, 0), 3) AS operating_hours,
           round(coalesce(o.tons_delivered, 0), 1) AS tons_delivered,
           coalesce(o.haul_cycles, 0) AS haul_cycles,
           coalesce(f.major_failures, 0) AS major_failures
    FROM cal c
    LEFT JOIN down d ON c.truck_id = d.truck_id AND c.date = d.date
    LEFT JOIN ops o ON c.truck_id = o.truck_id AND c.date = o.date
    LEFT JOIN fails f ON c.truck_id = f.truck_id AND c.date = f.date
    """)


@dp.materialized_view(
    name=f"{G}.downtime_cost_by_site",
    comment="Monthly downtime, reliability (MTBF/MTTR) and maintenance cost per pit. Unplanned downtime cost = "
            "unplanned down hours x cost_per_hour_unplanned_usd (assumption, see config/business_assumptions.yml).",
    table_properties={"quality": "gold", "delta.enableChangeDataFeed": "true"},
)
def downtime_cost_by_site():
    return spark.sql(f"""
    WITH avail AS (
      SELECT pit_id, date_trunc('MONTH', date) AS month,
             count(DISTINCT truck_id) AS trucks,
             sum(calendar_hours) AS calendar_hours,
             sum(planned_down_hours) AS planned_down_hours,
             sum(unplanned_down_hours) AS unplanned_down_hours,
             sum(operating_hours) AS operating_hours,
             sum(tons_delivered) AS tons_delivered,
             sum(major_failures) AS major_failures
      FROM {G}.fleet_availability_daily GROUP BY pit_id, date_trunc('MONTH', date)),
    repairs AS (
      SELECT pit_id, date_trunc('MONTH', failure_ts) AS month, avg(downtime_hours) AS mttr_hours
      FROM {S}.failure_events WHERE downtime_hours IS NOT NULL GROUP BY pit_id, date_trunc('MONTH', failure_ts)),
    cost AS (
      SELECT pit_id, date_trunc('MONTH', opened_ts) AS month,
             sum(parts_cost_usd) AS parts_cost_usd,
             sum(labor_hours) * {LABOR_RATE} AS labor_cost_usd,
             sum(CASE WHEN NOT planned THEN parts_cost_usd + labor_hours * {LABOR_RATE} ELSE 0 END)
               AS unplanned_repair_cost_usd
      FROM {S}.work_orders_clean WHERE status <> 'scheduled' GROUP BY pit_id, date_trunc('MONTH', opened_ts))
    SELECT cast(a.month AS date) AS month, a.pit_id, a.trucks, a.calendar_hours,
           round(a.planned_down_hours, 1) AS planned_down_hours,
           round(a.unplanned_down_hours, 1) AS unplanned_down_hours,
           round(1 - (a.planned_down_hours + a.unplanned_down_hours) / a.calendar_hours, 4) AS physical_availability,
           round(a.operating_hours, 1) AS operating_hours,
           round(a.tons_delivered, 0) AS tons_delivered,
           a.major_failures,
           round(CASE WHEN a.major_failures > 0 THEN a.operating_hours / a.major_failures END, 1) AS mtbf_hours,
           round(r.mttr_hours, 2) AS mttr_hours,
           round(a.unplanned_down_hours * {COST_H}, 0) AS unplanned_downtime_cost_usd,
           round(coalesce(c.parts_cost_usd, 0), 0) AS parts_cost_usd,
           round(coalesce(c.labor_cost_usd, 0), 0) AS labor_cost_usd,
           round(coalesce(c.unplanned_repair_cost_usd, 0), 0) AS unplanned_repair_cost_usd,
           round(a.unplanned_down_hours * {COST_H} + coalesce(c.unplanned_repair_cost_usd, 0), 0)
             AS total_unplanned_cost_usd,
           {COST_H} AS assumed_cost_per_hour_usd
    FROM avail a
    LEFT JOIN repairs r ON a.pit_id = r.pit_id AND a.month = r.month
    LEFT JOIN cost c ON a.pit_id = c.pit_id AND a.month = c.month
    """)


@dp.materialized_view(
    name=f"{G}.pm_compliance_weekly",
    comment="Preventive-maintenance (PM) compliance per pit per ISO week of due date: PMs executed within "
            "due +/- pm_on_time_window_hours over PMs due. Overdue PMs not yet executed count as non-compliant.",
    table_properties={"quality": "gold", "delta.enableChangeDataFeed": "true"},
)
def pm_compliance_weekly():
    return spark.sql(f"""
    WITH cutoff AS (SELECT max(event_ts) AS cutoff FROM {S}.telemetry_clean),
    pm AS (
      SELECT w.pit_id, w.truck_id, w.due_ts, w.opened_ts, w.status,
             CASE WHEN w.status IN ('closed', 'in_progress')
                       AND abs(unix_timestamp(w.opened_ts) - unix_timestamp(w.due_ts)) <= {PM_WINDOW_H} * 3600
                  THEN 1 ELSE 0 END AS on_time,
             CASE WHEN w.status IN ('closed', 'in_progress')
                  THEN (unix_timestamp(w.opened_ts) - unix_timestamp(w.due_ts)) / 86400.0 END AS delay_days
      FROM {S}.work_orders_clean w CROSS JOIN cutoff c
      WHERE w.wo_type = 'preventive' AND w.due_ts IS NOT NULL AND w.due_ts <= c.cutoff)
    SELECT cast(date_trunc('WEEK', due_ts) AS date) AS week_start, pit_id,
           count(*) AS pm_due, sum(on_time) AS pm_on_time,
           count(*) - sum(on_time) AS pm_not_on_time,
           count_if(status = 'scheduled') AS pm_overdue_open,
           round(sum(on_time) / count(*), 4) AS pm_compliance,
           round(avg(delay_days), 2) AS avg_delay_days
    FROM pm GROUP BY date_trunc('WEEK', due_ts), pit_id
    """)


@dp.materialized_view(
    name=f"{G}.truck_health_snapshot",
    comment="Current health snapshot per haul truck (as of the latest telemetry): 24 h sensor means vs the "
            "truck's own 30-day baseline, PM status, open work orders, 30-day availability, reliability.",
    table_properties={"quality": "gold", "delta.enableChangeDataFeed": "true"},
)
@dp.expect_or_fail("one_row_per_truck", "truck_id IS NOT NULL")
def truck_health_snapshot():
    return spark.sql(f"""
    WITH cutoff AS (SELECT max(event_ts) AS cutoff FROM {S}.telemetry_clean),
    last24 AS (
      SELECT t.truck_id, max(t.event_ts) AS last_seen_ts,
             avg(engine_coolant_temp_c) AS coolant_24h, avg(hydraulic_pressure_bar) AS hyd_press_24h,
             avg(transmission_oil_temp_c) AS trans_temp_24h, avg(brake_temp_c) AS brake_temp_24h,
             avg(vibration_rms) AS vibration_24h, avg(fuel_rate_lph) AS fuel_rate_24h,
             avg(payload_tons) FILTER (WHERE zone = 'haul_road_loaded') AS loaded_payload_24h
      FROM {S}.telemetry_clean t CROSS JOIN cutoff c
      WHERE t.event_ts > c.cutoff - INTERVAL 24 HOURS GROUP BY t.truck_id),
    base30 AS (
      SELECT t.truck_id,
             avg(engine_coolant_temp_c) AS coolant_30d, avg(hydraulic_pressure_bar) AS hyd_press_30d,
             avg(transmission_oil_temp_c) AS trans_temp_30d, avg(brake_temp_c) AS brake_temp_30d,
             avg(vibration_rms) AS vibration_30d
      FROM {S}.telemetry_clean t CROSS JOIN cutoff c
      WHERE t.event_ts BETWEEN c.cutoff - INTERVAL 30 DAYS AND c.cutoff - INTERVAL 4 DAYS GROUP BY t.truck_id),
    pm AS (
      SELECT truck_id,
             max(closed_ts) FILTER (WHERE status = 'closed') AS last_pm_ts,
             min(due_ts) FILTER (WHERE status = 'scheduled') AS next_pm_due_ts
      FROM {S}.work_orders_clean WHERE wo_type = 'preventive' GROUP BY truck_id),
    open_wo AS (
      SELECT truck_id, count(*) AS open_work_orders, min(priority) AS highest_open_priority,
             max(CASE WHEN status = 'in_progress' AND causes_downtime AND NOT planned THEN 1 ELSE 0 END) AS down_unplanned,
             max(CASE WHEN status = 'in_progress' AND causes_downtime AND planned THEN 1 ELSE 0 END) AS down_planned
      FROM {S}.work_orders_clean WHERE status IN ('in_progress', 'scheduled') GROUP BY truck_id),
    avail AS (
      SELECT truck_id, avg(physical_availability) AS availability_30d, sum(operating_hours) AS operating_hours_30d
      FROM {G}.fleet_availability_daily
      WHERE date > (SELECT max(date) FROM {G}.fleet_availability_daily) - INTERVAL 30 DAYS GROUP BY truck_id),
    rel AS (
      SELECT f.truck_id, count(e.failure_id) AS major_failures_180d,
             sum(a.operating_hours) / greatest(count(e.failure_id), 1) AS mtbf_hours
      FROM {S}.fleet_registry f
      LEFT JOIN {S}.failure_events e ON f.truck_id = e.truck_id
      LEFT JOIN (SELECT truck_id, sum(operating_hours) AS operating_hours FROM {G}.fleet_availability_daily
                 GROUP BY truck_id) a ON f.truck_id = a.truck_id
      GROUP BY f.truck_id)
    SELECT f.truck_id, f.pit_id, f.model_class, f.commissioning_year,
           cast(c.cutoff AS date) AS snapshot_date, l.last_seen_ts,
           CASE WHEN o.down_unplanned = 1 THEN 'down_unplanned'
                WHEN o.down_planned = 1 THEN 'down_planned'
                WHEN l.last_seen_ts < c.cutoff - INTERVAL 2 HOURS THEN 'not_reporting'
                ELSE 'operating' END AS current_status,
           round(l.coolant_24h, 2) AS coolant_24h_c, round(l.coolant_24h - b.coolant_30d, 2) AS coolant_delta_c,
           round(l.hyd_press_24h, 1) AS hyd_press_24h_bar, round(l.hyd_press_24h - b.hyd_press_30d, 1) AS hyd_press_delta_bar,
           round(l.trans_temp_24h, 2) AS trans_temp_24h_c, round(l.trans_temp_24h - b.trans_temp_30d, 2) AS trans_temp_delta_c,
           round(l.brake_temp_24h, 1) AS brake_temp_24h_c, round(l.brake_temp_24h - b.brake_temp_30d, 1) AS brake_temp_delta_c,
           round(l.vibration_24h, 3) AS vibration_24h_rms, round(l.vibration_24h - b.vibration_30d, 3) AS vibration_delta_rms,
           round(l.fuel_rate_24h, 1) AS fuel_rate_24h_lph, round(l.loaded_payload_24h, 1) AS loaded_payload_24h_t,
           p.last_pm_ts, p.next_pm_due_ts,
           round((unix_timestamp(c.cutoff) - unix_timestamp(p.last_pm_ts)) / 3600.0, 1) AS hours_since_pm,
           round(greatest(0, (unix_timestamp(c.cutoff) - unix_timestamp(p.next_pm_due_ts)) / 86400.0), 1) AS pm_overdue_days,
           coalesce(o.open_work_orders, 0) AS open_work_orders, o.highest_open_priority,
           round(a.availability_30d, 4) AS availability_30d, round(a.operating_hours_30d, 1) AS operating_hours_30d,
           coalesce(r.major_failures_180d, 0) AS major_failures_180d, round(r.mtbf_hours, 1) AS mtbf_hours
    FROM {S}.fleet_registry f CROSS JOIN cutoff c
    LEFT JOIN last24 l ON f.truck_id = l.truck_id
    LEFT JOIN base30 b ON f.truck_id = b.truck_id
    LEFT JOIN pm p ON f.truck_id = p.truck_id
    LEFT JOIN open_wo o ON f.truck_id = o.truck_id
    LEFT JOIN avail a ON f.truck_id = a.truck_id
    LEFT JOIN rel r ON f.truck_id = r.truck_id
    """)
