# Silver layer - cleaned, conformed, deduplicated. Named expectations drop bad rows; the quarantine
# table keeps them (with the list of failed rules) for root-cause analysis instead of silently losing data.
from pyspark import pipelines as dp
from pyspark.sql import functions as F
from pyspark.sql.window import Window

from dq_rules import PSI_TO_BAR, TELEMETRY_RULES, WORK_ORDER_DROP_RULES, WORK_ORDER_WARN_RULES

CAT = spark.conf.get("cordillera.catalog")
GOV = f"{CAT}.ops"   # UC functions for row filters / column masks live in the ops schema

TELEMETRY_CLEAN_SCHEMA = f"""
truck_id STRING COMMENT 'Haul truck asset id (T001-T060)',
event_ts TIMESTAMP COMMENT 'Event timestamp normalised to UTC',
event_date DATE COMMENT 'UTC date of event_ts',
pit_id STRING COMMENT 'Pit the truck is assigned to (PIT_NORTE, PIT_SUR, PIT_ESTE)',
zone STRING COMMENT 'Haul-cycle zone: shovel_queue, shovel_loading, haul_road_loaded, crusher_dump, haul_road_empty, parked',
engine_coolant_temp_c DOUBLE COMMENT 'Engine coolant temperature, degC (normalised)',
hydraulic_pressure_bar DOUBLE COMMENT 'Hoist/steering hydraulic supply pressure, bar (normalised)',
transmission_oil_temp_c DOUBLE COMMENT 'Transmission oil temperature, degC (normalised)',
brake_temp_c DOUBLE COMMENT 'Service brake temperature, degC (normalised)',
vibration_rms DOUBLE COMMENT 'Frame/drivetrain vibration RMS, mm/s',
payload_tons DOUBLE COMMENT 'Payload from strut-pressure payload meter, tonnes',
speed_kph DOUBLE COMMENT 'Ground speed, km/h',
fuel_rate_lph DOUBLE COMMENT 'Fuel burn rate, litres/hour',
lat DOUBLE COMMENT 'GNSS latitude (synthetic site)',
lon DOUBLE COMMENT 'GNSS longitude (synthetic site)',
shift_id STRING COMMENT 'Shift id S<yyyymmdd>-<D|N> in site local time',
operator_id STRING MASK {GOV}.mask_operator_id COMMENT 'Pseudonymised operator id - masked for non planner/engineer groups',
source_unit_system STRING COMMENT 'metric or imperial (legacy gateway) before normalisation',
_ingest_ts TIMESTAMP COMMENT 'Bronze ingestion time'
"""


@dp.temporary_view(comment="Telemetry with units normalised to metric and timestamps to UTC, deduplicated.")
def telemetry_normalized():
    raw = spark.read.table(f"{CAT}.bronze.telemetry_raw")
    imperial = F.col("temp_unit") == F.lit("F")
    psi = F.col("pressure_unit") == F.lit("psi")

    def c(col):
        return F.when(imperial, (F.col(col) - 32) * 5 / 9).otherwise(F.col(col))

    return (raw
            .withColumn("event_ts", F.to_timestamp("event_ts"))   # ISO-8601 with offset -> UTC instant
            .withColumn("engine_coolant_temp_c", F.round(c("engine_coolant_temp_c"), 2))
            .withColumn("transmission_oil_temp_c", F.round(c("transmission_oil_temp_c"), 2))
            .withColumn("brake_temp_c", F.round(c("brake_temp_c"), 2))
            .withColumn("hydraulic_pressure_bar",
                        F.round(F.when(psi, F.col("hydraulic_pressure_bar") * PSI_TO_BAR)
                                .otherwise(F.col("hydraulic_pressure_bar")), 2))
            .withColumn("source_unit_system", F.when(imperial | psi, "imperial").otherwise("metric"))
            .withColumn("event_date", F.to_date("event_ts"))
            .dropDuplicates(["truck_id", "event_ts"]))


@dp.materialized_view(
    name=f"{CAT}.silver.telemetry_clean",
    comment="Clean haul-truck telemetry (UTC, metric units, deduplicated, range-checked). "
            "Rows failing any expectation are dropped here and kept in silver.telemetry_quarantine.",
    schema=TELEMETRY_CLEAN_SCHEMA,
    row_filter=f"ROW FILTER {GOV}.pit_row_filter ON (pit_id)",
    cluster_by=["truck_id", "event_date"],
    table_properties={"quality": "silver", "delta.enableRowTracking": "true"},
)
@dp.expect_all_or_drop(TELEMETRY_RULES)
def telemetry_clean():
    return spark.read.table("telemetry_normalized").select(
        "truck_id", "event_ts", "event_date", "pit_id", "zone", "engine_coolant_temp_c",
        "hydraulic_pressure_bar", "transmission_oil_temp_c", "brake_temp_c", "vibration_rms", "payload_tons",
        "speed_kph", "fuel_rate_lph", "lat", "lon", "shift_id", "operator_id", "source_unit_system", "_ingest_ts")


@dp.materialized_view(
    name=f"{CAT}.silver.telemetry_quarantine",
    comment="Telemetry rows that failed at least one silver expectation, with the failed rule names. "
            "Used for DQ root-cause analysis (sensor faults, lost asset tags, calibration errors).",
    table_properties={"quality": "quarantine"},
)
def telemetry_quarantine():
    df = spark.read.table("telemetry_normalized")
    checks = [F.when(~F.coalesce(F.expr(rule), F.lit(False)), F.lit(name)) for name, rule in TELEMETRY_RULES.items()]
    return (df.withColumn("failed_rules", F.filter(F.array(*checks), lambda x: x.isNotNull()))
              .where(F.size("failed_rules") > 0)
              .withColumn("quarantined_at", F.current_timestamp()))


@dp.materialized_view(
    name=f"{CAT}.silver.fleet_registry",
    comment="Haul-truck asset registry: one row per truck with pit assignment and commissioning year.",
    table_properties={"quality": "silver"},
)
@dp.expect_or_drop("valid_truck_id", "truck_id RLIKE '^T[0-9]{3}$'")
def fleet_registry():
    return (spark.read.table(f"{CAT}.bronze.fleet_registry_raw")
            .select("truck_id", "pit_id", "model_class", F.col("commissioning_year").cast("int"),
                    F.col("frailty").cast("double").alias("sim_frailty_factor"))
            .dropDuplicates(["truck_id"]))


@dp.materialized_view(
    name=f"{CAT}.silver.work_orders_clean",
    comment="CMMS work orders, deduplicated by wo_id (latest extract wins), failure codes normalised, "
            "timestamps typed (UTC), pit attached from the fleet registry, downtime hours derived.",
    row_filter=f"ROW FILTER {GOV}.pit_row_filter ON (pit_id)",
    cluster_by=["truck_id", "opened_ts"],
    table_properties={"quality": "silver", "delta.enableChangeDataFeed": "true"},
)
@dp.expect_all_or_drop(WORK_ORDER_DROP_RULES)
@dp.expect_all(WORK_ORDER_WARN_RULES)
def work_orders_clean():
    w = Window.partitionBy("wo_id").orderBy(F.col("_ingest_ts").desc(), F.col("_source_file").desc())
    wo = (spark.read.table(f"{CAT}.bronze.cmms_work_orders_raw")
          .withColumn("_rn", F.row_number().over(w)).where("_rn = 1").drop("_rn")
          .withColumn("failure_code", F.lower(F.trim("failure_code")))
          .withColumn("opened_ts", F.to_timestamp("opened_ts"))
          .withColumn("closed_ts", F.to_timestamp("closed_ts"))
          .withColumn("due_ts", F.to_timestamp("due_ts")))
    fleet = spark.read.table(f"{CAT}.silver.fleet_registry").select("truck_id", "pit_id")
    return (wo.join(fleet, "truck_id", "left")
              .withColumn("duration_hours",
                          F.round((F.unix_timestamp("closed_ts") - F.unix_timestamp("opened_ts")) / 3600.0, 2))
              .withColumn("failure_class",
                          F.when(F.col("failure_code").isin("hydraulic_leak", "cooling_degradation",
                                                            "transmission_wear", "brake_fade"), "major")
                          .when(F.col("failure_code").isNotNull(), "minor"))
              .select("wo_id", "truck_id", "pit_id", "wo_type", "priority", "status", "failure_code",
                      "failure_class", "parts_cost_usd", "labor_hours", "opened_ts", "closed_ts", "due_ts",
                      "duration_hours", "causes_downtime", "planned", "crew_id", "_ingest_ts"))


@dp.materialized_view(
    name=f"{CAT}.silver.failure_events",
    comment="Major unplanned haul-truck failures (corrective WOs with a major failure code). "
            "This is the LABEL source for the 72 h failure model - used for training/evaluation only.",
    table_properties={"quality": "silver", "usage": "ml_label_only"},
)
@dp.expect_or_fail("failure_has_timestamp", "failure_ts IS NOT NULL")
def failure_events():
    return (spark.read.table(f"{CAT}.silver.work_orders_clean")
            .where("wo_type = 'corrective' AND failure_class = 'major'")
            .select(F.col("wo_id").alias("failure_id"), "truck_id", "pit_id",
                    F.col("failure_code").alias("failure_mode"), F.col("opened_ts").alias("failure_ts"),
                    F.col("closed_ts").alias("return_to_service_ts"),
                    F.col("duration_hours").alias("downtime_hours"), "parts_cost_usd", "labor_hours"))


@dp.materialized_view(
    name=f"{CAT}.silver.operators_shifts",
    comment="Pseudonymised operator roster per shift/truck. operator_id is masked for non planner/engineer groups.",
    schema=f"""shift_id STRING, shift_date DATE, shift STRING, pit_id STRING, truck_id STRING,
               operator_id STRING MASK {GOV}.mask_operator_id, crew STRING""",
    table_properties={"quality": "silver"},
)
def operators_shifts():
    return (spark.read.table(f"{CAT}.bronze.operators_shifts_raw")
            .select("shift_id", F.to_date(F.col("shift_date").cast("string"), "yyyyMMdd").alias("shift_date"),
                    "shift", "pit_id", "truck_id", "operator_id", "crew")
            .dropDuplicates(["shift_id", "truck_id"]))


@dp.materialized_view(
    name=f"{CAT}.silver.pit_geometry",
    comment="Site geometry for the control-tower map: pits, haul roads, shovels, crushers (GeoJSON geometry).",
    table_properties={"quality": "silver"},
)
def pit_geometry():
    return (spark.read.table(f"{CAT}.bronze.pit_geometry_raw")
            .select("feature_id", "feature_type", "name", "pit_id",
                    F.col("bench_elevation_m").cast("double"), "geometry_type", "geometry_json")
            .dropDuplicates(["feature_id"]))
