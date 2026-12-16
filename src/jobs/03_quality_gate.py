# Databricks notebook source
# MAGIC %md
# MAGIC # 03 · Quality gate
# MAGIC Blocks the ML stage if the medallion output is not trustworthy. Reads named-expectation results from
# MAGIC the Spark Declarative Pipeline event log, runs SLA checks (volume, completeness, propagation, referential
# MAGIC integrity, quarantine rate) and decides whether the model must be retrained (task value `retrain`).

# COMMAND ----------
import os, sys, json, datetime as dt
ROOT = os.path.abspath(os.path.join(os.getcwd(), "..", ".."))
sys.path.insert(0, ROOT)
from src.jobs._common import param, record_evidence

CAT = param(dbutils, "catalog", "fe_bar_cordillera")
PIPELINE_ID = param(dbutils, "pipeline_id")
FORCE = param(dbutils, "force_retrain", "false").lower() == "true"
RUN_ID = param(dbutils, "job_run_id", "")
MODEL = f"{CAT}.ml.truck_failure_risk"

# COMMAND ----------
# MAGIC %md ## 1 · Expectation results from the pipeline event log

# COMMAND ----------
spark.sql(f"CREATE OR REPLACE TEMP VIEW ev AS SELECT * FROM event_log('{PIPELINE_ID}')")
exp = spark.sql("""
WITH x AS (
  SELECT timestamp, origin.update_id AS update_id, origin.flow_name AS flow_name,
         explode(from_json(details:flow_progress:data_quality:expectations,
           'array<struct<name:string,dataset:string,passed_records:bigint,failed_records:bigint>>')) AS e
  FROM ev WHERE event_type = 'flow_progress' AND details:flow_progress:data_quality:expectations IS NOT NULL),
latest AS (
  SELECT e.dataset AS dataset, e.name AS expectation, max_by(e.passed_records, timestamp) AS passed_records,
         max_by(e.failed_records, timestamp) AS failed_records, max(timestamp) AS measured_at,
         max_by(update_id, timestamp) AS update_id
  FROM x GROUP BY e.dataset, e.name)
SELECT dataset, expectation, passed_records, failed_records,
       round(failed_records / greatest(passed_records + failed_records, 1), 6) AS failure_rate,
       measured_at, update_id
FROM latest ORDER BY dataset, expectation
""")
display(exp)
from pyspark.sql import functions as F
(exp.withColumn("gate_run_id", F.lit(RUN_ID))
    .write.mode("overwrite").option("overwriteSchema", "true").saveAsTable(f"{CAT}.ops.dq_expectation_results"))
spark.sql(f"COMMENT ON TABLE {CAT}.ops.dq_expectation_results IS 'Latest pass/fail counts per named expectation (from the pl_apm_medallion event log). Feeds the App Governance page.'")

# COMMAND ----------
# MAGIC %md ## 2 · SLA checks

# COMMAND ----------
q = lambda s: spark.sql(s).first()
bronze = q(f"SELECT count(*) n, max(to_timestamp(event_ts)) mx FROM {CAT}.bronze.telemetry_raw")
silver = q(f"SELECT count(*) n, count(DISTINCT truck_id) trucks, max(event_ts) mx FROM {CAT}.silver.telemetry_clean")
quar = q(f"SELECT count(*) n FROM {CAT}.silver.telemetry_quarantine")
gold = q(f"SELECT count(*) n, max(date) mx FROM {CAT}.gold.fleet_availability_daily")
orphan = q(f"""SELECT count(*) n FROM {CAT}.silver.work_orders_clean w
               LEFT ANTI JOIN {CAT}.silver.fleet_registry f ON w.truck_id = f.truck_id""")
snap = q(f"SELECT count(*) n, count(DISTINCT truck_id) d FROM {CAT}.gold.truck_health_snapshot")
last_update = q(f"""SELECT max(timestamp) ts FROM ev WHERE event_type = 'update_progress'
                    AND details:update_progress:state = 'COMPLETED'""")

quarantine_rate = quar.n / max(bronze.n, 1)
lag_h = (bronze.mx - silver.mx).total_seconds() / 3600 if bronze.mx and silver.mx else None
checks = [
    {"check": "silver_volume", "value": silver.n, "rule": "> 2,000,000 rows", "pass": silver.n > 2_000_000},
    {"check": "fleet_completeness", "value": silver.trucks, "rule": "60 trucks reporting", "pass": silver.trucks == 60},
    {"check": "quarantine_rate", "value": round(quarantine_rate, 5), "rule": "< 2 %", "pass": quarantine_rate < 0.02},
    {"check": "bronze_to_silver_propagation_lag_h", "value": lag_h, "rule": "<= 1 h", "pass": lag_h is not None and lag_h <= 1},
    {"check": "gold_availability_rows", "value": gold.n, "rule": "= trucks x days", "pass": gold.n >= 60 * 170},
    {"check": "wo_referential_integrity", "value": orphan.n, "rule": "0 orphan work orders", "pass": orphan.n == 0},
    {"check": "health_snapshot_one_row_per_truck", "value": snap.n, "rule": "60 rows, 60 distinct", "pass": snap.n == 60 and snap.d == 60},
    {"check": "pipeline_update_recency_h",
     "value": round((dt.datetime.now(dt.timezone.utc) - last_update.ts.replace(tzinfo=dt.timezone.utc)).total_seconds() / 3600, 2) if last_update.ts else None,
     "rule": "last successful update <= 26 h (daily SLA)",
     "pass": bool(last_update.ts) and (dt.datetime.now(dt.timezone.utc) - last_update.ts.replace(tzinfo=dt.timezone.utc)).total_seconds() <= 26 * 3600},
]
worst_drop = exp.where("dataset = 'telemetry_clean' OR dataset LIKE '%telemetry_clean'").agg({"failure_rate": "max"}).first()[0] or 0
checks.append({"check": "max_expectation_drop_rate_telemetry", "value": worst_drop, "rule": "< 1 % per rule", "pass": worst_drop < 0.01})
for c in checks:
    print(("PASS " if c["pass"] else "FAIL ") + json.dumps(c, default=str))

spark.createDataFrame([{**c, "value": str(c["value"]), "checked_at": dt.datetime.now(dt.timezone.utc)} for c in checks]) \
    .write.mode("append").option("mergeSchema", "true").saveAsTable(f"{CAT}.ops.data_health_checks")

# COMMAND ----------
# MAGIC %md ## 3 · Retrain decision

# COMMAND ----------
from mlflow import MlflowClient
import mlflow
mlflow.set_registry_uri("databricks-uc")
client = MlflowClient()
reason = "force_retrain parameter" if FORCE else None
try:
    champ = client.get_model_version_by_alias(MODEL, "champion")
    cutoff_tag = champ.tags.get("data_cutoff")
    if not reason and (cutoff_tag is None or cutoff_tag < str(silver.mx)):
        reason = f"new data since champion cutoff ({cutoff_tag} < {silver.mx})"
except Exception as e:  # no champion yet
    champ = None
    reason = reason or "no @champion alias registered yet"
retrain = reason is not None
dbutils.jobs.taskValues.set("retrain", "true" if retrain else "false")
print("retrain:", retrain, "|", reason)

failed = [c["check"] for c in checks if not c["pass"]]
record_evidence(spark, CAT, "quality_gate", {"checks": checks, "failed": failed, "retrain": retrain,
                                            "retrain_reason": reason,
                                            "expectations": [r.asDict() for r in exp.collect()]}, RUN_ID)
if failed:
    raise Exception(f"Quality gate FAILED: {failed} - ML stage blocked")
