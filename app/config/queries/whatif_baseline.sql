-- Baseline calibration for the What-if simulator (full months only, simulated data)
WITH m AS (
  SELECT month, sum(major_failures) AS failures, sum(unplanned_down_hours) AS unplanned_h
  FROM fe_bar_cordillera.gold.downtime_cost_by_site
  WHERE month > (SELECT min(month) FROM fe_bar_cordillera.gold.downtime_cost_by_site)
    AND month < (SELECT max(month) FROM fe_bar_cordillera.gold.downtime_cost_by_site)
  GROUP BY month),
f AS (SELECT avg(downtime_hours) AS hours_per_major_failure FROM fe_bar_cordillera.silver.failure_events WHERE downtime_hours IS NOT NULL),
pm AS (SELECT avg(avg_delay_days) AS pm_slip_days FROM fe_bar_cordillera.gold.pm_compliance_weekly)
SELECT avg(m.failures) AS major_failures_per_month,
       max(f.hours_per_major_failure) AS hours_per_major_failure,
       greatest(avg(m.unplanned_h) - avg(m.failures) * max(f.hours_per_major_failure), 0) AS minor_unplanned_hours_per_month,
       greatest(max(pm.pm_slip_days), 0) AS pm_slip_days,
       max(s.actionable_event_recall_24h) AS event_recall,
       max(s.false_alarm_rate_per_truck_week) AS false_alarms_per_truck_week
FROM m CROSS JOIN f CROSS JOIN pm CROSS JOIN fe_bar_cordillera.gold.model_performance_summary s
