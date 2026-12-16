# Bronze layer - raw, append-only ingestion with Auto Loader from the landing UC Volume.
# Pipeline: pl_apm_medallion (Spark Declarative Pipelines, serverless)
from pyspark import pipelines as dp
from pyspark.sql import functions as F

CAT = spark.conf.get("cordillera.catalog")
LANDING = spark.conf.get("cordillera.landing")

TELEMETRY_SCHEMA = """
truck_id STRING, engine_coolant_temp_c DOUBLE, hydraulic_pressure_bar DOUBLE, transmission_oil_temp_c DOUBLE,
brake_temp_c DOUBLE, vibration_rms DOUBLE, payload_tons DOUBLE, speed_kph DOUBLE, fuel_rate_lph DOUBLE,
pit_id STRING, zone STRING, lat DOUBLE, lon DOUBLE, shift_id STRING, operator_id STRING,
temp_unit STRING, pressure_unit STRING, event_ts STRING, _rescued_data STRING
"""

WO_SCHEMA = """
wo_id STRING, truck_id STRING, wo_type STRING, priority INT, status STRING, failure_code STRING,
parts_cost_usd DOUBLE, labor_hours DOUBLE, opened_ts STRING, closed_ts STRING, due_ts STRING,
causes_downtime BOOLEAN, planned BOOLEAN, crew_id STRING, _rescued_data STRING
"""


def _audit(df):
    return (df.withColumn("_ingest_ts", F.current_timestamp())
              .withColumn("_source_file", F.col("_metadata.file_path")))


@dp.table(
    name=f"{CAT}.bronze.telemetry_raw",
    comment="Raw haul-truck telemetry (5-min historian export, parquet) ingested by Auto Loader. "
            "Units and timestamps exactly as sent by the on-board gateway. Synthetic data.",
    cluster_by=["truck_id"],
    table_properties={"quality": "bronze", "delta.enableRowTracking": "true"},
)
@dp.expect("has_rescued_data_empty", "_rescued_data IS NULL")
def telemetry_raw():
    return _audit(spark.readStream.format("cloudFiles")
                  .option("cloudFiles.format", "parquet")
                  .schema(TELEMETRY_SCHEMA)
                  .load(f"{LANDING}/telemetry/"))


@dp.table(
    name=f"{CAT}.bronze.cmms_work_orders_raw",
    comment="Raw CMMS work-order weekly CSV extracts (preventive, corrective, inspection). Synthetic data.",
    table_properties={"quality": "bronze"},
)
def cmms_work_orders_raw():
    return _audit(spark.readStream.format("cloudFiles")
                  .option("cloudFiles.format", "csv")
                  .option("header", "true")
                  .schema(WO_SCHEMA)
                  .load(f"{LANDING}/cmms/"))


@dp.table(
    name=f"{CAT}.bronze.pit_geometry_raw",
    comment="Simplified pit outlines, haul roads, shovels and crushers (one GeoJSON feature per row). Synthetic.",
    table_properties={"quality": "bronze"},
)
def pit_geometry_raw():
    return _audit(spark.readStream.format("cloudFiles")
                  .option("cloudFiles.format", "json")
                  .option("cloudFiles.inferColumnTypes", "true")
                  .load(f"{LANDING}/pit_geometry/"))


@dp.table(
    name=f"{CAT}.bronze.operators_shifts_raw",
    comment="Pseudonymised operator roster per shift and truck (no real names). Synthetic.",
    table_properties={"quality": "bronze"},
)
def operators_shifts_raw():
    return _audit(spark.readStream.format("cloudFiles")
                  .option("cloudFiles.format", "csv")
                  .option("header", "true")
                  .option("cloudFiles.inferColumnTypes", "true")
                  .option("cloudFiles.schemaHints", "shift_date STRING")
                  .load(f"{LANDING}/operators_shifts/"))


@dp.table(
    name=f"{CAT}.bronze.fleet_registry_raw",
    comment="Haul-truck asset registry (pit assignment, class, commissioning year). Synthetic.",
    table_properties={"quality": "bronze"},
)
def fleet_registry_raw():
    return _audit(spark.readStream.format("cloudFiles")
                  .option("cloudFiles.format", "csv")
                  .option("header", "true")
                  .option("cloudFiles.inferColumnTypes", "true")
                  .load(f"{LANDING}/fleet/"))
