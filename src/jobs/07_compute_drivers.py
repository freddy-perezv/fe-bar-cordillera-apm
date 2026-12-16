# Databricks notebook source
# MAGIC %md
# MAGIC # 07 · Explainability → `gold.failure_risk_drivers`
# MAGIC Top-3 risk drivers per truck per day (exact TreeSHAP contributions of the champion LightGBM model,
# MAGIC computed at the same truck-hour as the daily risk score), with planner-readable explanations.

# COMMAND ----------
import os, sys
ROOT = os.path.abspath(os.path.join(os.getcwd(), "..", ".."))
sys.path.insert(0, ROOT)
import pandas as pd
from src.jobs._common import param, record_evidence
from src.ml.explain import describe_feature, explain

CAT = param(dbutils, "catalog", "fe_bar_cordillera")
RUN_ID = param(dbutils, "job_run_id", "")

# COMMAND ----------
h = spark.sql(f"""
  SELECT s.truck_id, s.score_date, s.pit_id, s.risk_score, s.is_latest, h.hour_ts AS scored_hour_ts,
         h.driver_1, h.driver_1_shap, h.driver_1_value, h.driver_2, h.driver_2_shap, h.driver_2_value,
         h.driver_3, h.driver_3_shap, h.driver_3_value, s.model_version
  FROM {CAT}.gold.failure_risk_scores s
  JOIN {CAT}.ml.risk_scores_hourly h ON s.truck_id = h.truck_id AND s.scored_hour_ts = h.hour_ts""").toPandas()
rows = []
for r in h.itertuples(index=False):
    for k in (1, 2, 3):
        f, sv, val = getattr(r, f"driver_{k}"), float(getattr(r, f"driver_{k}_shap")), getattr(r, f"driver_{k}_value")
        label, unit = describe_feature(f)
        rows.append({"truck_id": r.truck_id, "score_date": r.score_date, "driver_rank": k, "pit_id": r.pit_id,
                     "feature": f, "feature_label": label, "unit": unit, "feature_value": None if pd.isna(val) else float(val),
                     "shap_value": sv, "direction": "raises_risk" if sv > 0 else "lowers_risk",
                     "explanation": explain(f, None if pd.isna(val) else float(val), sv),
                     "risk_score": float(r.risk_score), "is_latest": bool(r.is_latest), "model_version": r.model_version})
drivers = pd.DataFrame(rows)
spark.createDataFrame(drivers).write.mode("overwrite").option("overwriteSchema", "true") \
     .saveAsTable(f"{CAT}.gold.failure_risk_drivers")
spark.sql(f"ALTER TABLE {CAT}.gold.failure_risk_drivers SET TBLPROPERTIES (delta.enableChangeDataFeed = true, quality = 'gold')")
for c in ["truck_id", "score_date", "driver_rank"]:
    spark.sql(f"ALTER TABLE {CAT}.gold.failure_risk_drivers ALTER COLUMN {c} SET NOT NULL")
try:
    spark.sql(f"ALTER TABLE {CAT}.gold.failure_risk_drivers ADD CONSTRAINT failure_risk_drivers_pk PRIMARY KEY (truck_id, score_date, driver_rank)")
except Exception as e:
    print("pk exists:", str(e)[:120])
spark.sql(f"""COMMENT ON TABLE {CAT}.gold.failure_risk_drivers IS
 'Top-3 TreeSHAP risk drivers per truck per day (log-odds contribution), with plain-language explanation for planners.'""")

latest = drivers[drivers["is_latest"]].sort_values(["risk_score", "driver_rank"], ascending=[False, True])
display(latest.head(15))
record_evidence(spark, CAT, "compute_drivers", {
    "rows": len(drivers), "latest_top_trucks": latest.head(15).astype(str).to_dict("records"),
    "driver_feature_frequency_latest": latest[latest["driver_rank"] == 1]["feature"].value_counts().to_dict()}, RUN_ID)
