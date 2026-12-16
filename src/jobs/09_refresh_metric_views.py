# Databricks notebook source
# MAGIC %md
# MAGIC # 09 · Metric views (governed KPI layer)
# MAGIC Applies the committed YAML metric-view definitions in `src/governance/metric_views/` so the App,
# MAGIC the AI/BI dashboard and the Genie Agent all read the same KPI definitions (single source of truth).

# COMMAND ----------
import os, sys, glob, json
ROOT = os.path.abspath(os.path.join(os.getcwd(), "..", ".."))
sys.path.insert(0, ROOT)
from src.jobs._common import param, record_evidence

CAT = param(dbutils, "catalog", "fe_bar_cordillera")
RUN_ID = param(dbutils, "job_run_id", "")

applied = {}
for path in sorted(glob.glob(os.path.join(ROOT, "src", "governance", "metric_views", "*.sql"))):
    sql = open(path).read().replace("${catalog}", CAT).strip().rstrip(";")
    spark.sql(sql)
    applied[os.path.basename(path)] = "applied"
print(applied)

# COMMAND ----------
# consistency check: the metric view must reproduce the gold table exactly (single source of truth)
mv = spark.sql(f"SELECT MEASURE(`Physical Availability`) AS a, MEASURE(`Unplanned Down Hours`) AS u FROM {CAT}.gold.apm_fleet_availability").first()
raw = spark.sql(f"SELECT sum(available_hours)/sum(calendar_hours) a, sum(unplanned_down_hours) u FROM {CAT}.gold.fleet_availability_daily").first()
cost = spark.sql(f"""SELECT `Pit`, MEASURE(`Unplanned Downtime Cost USD`) cost, MEASURE(`MTBF Hours`) mtbf, MEASURE(`MTTR Hours`) mttr
                     FROM {CAT}.gold.apm_downtime_cost GROUP BY ALL ORDER BY cost DESC""").toPandas()
check = {"metric_view_availability": mv.a, "gold_availability": raw.a, "match": abs(mv.a - raw.a) < 1e-9,
         "metric_view_unplanned_hours": mv.u, "gold_unplanned_hours": raw.u}
print(json.dumps(check, indent=2, default=str))
display(cost)
record_evidence(spark, CAT, "refresh_metric_views", {"applied": applied, "consistency": check,
                                                    "cost_by_pit": cost.to_dict("records")}, RUN_ID)
assert check["match"], "metric view diverges from gold table"
