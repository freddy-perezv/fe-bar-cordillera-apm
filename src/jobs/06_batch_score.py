# Databricks notebook source
# MAGIC %md
# MAGIC # 06 · Batch scoring with `@champion` → `gold.failure_risk_scores`
# MAGIC Scores every truck-hour, then keeps one row per truck per day (end-of-day state) with the prescriptive
# MAGIC economics planners rank by: expected USD avoided if the alert is actioned now (all inputs are assumptions
# MAGIC from config/business_assumptions.yml — *simulated, to be validated in pilot with customer baseline*).

# COMMAND ----------
# MAGIC %pip install -q lightgbm==4.6.0 "mlflow[databricks]>=3.4" scikit-learn==1.6.1
# MAGIC %restart_python

# COMMAND ----------
import os, sys, json
ROOT = os.path.abspath(os.path.join(os.getcwd(), "..", ".."))
sys.path.insert(0, ROOT)
import mlflow, numpy as np, pandas as pd
from mlflow import MlflowClient
from src.jobs._common import param, record_evidence, load_config
from src.ml.features import feature_columns
from src.ml.explain import event_economics, usd_avoided

CAT = param(dbutils, "catalog", "fe_bar_cordillera")
RUN_ID = param(dbutils, "job_run_id", "")
MODEL = f"{CAT}.ml.truck_failure_risk"
cfg = load_config()
mlflow.set_registry_uri("databricks-uc")
champ = MlflowClient().get_model_version_by_alias(MODEL, "champion")
model = mlflow.pyfunc.load_model(f"models:/{MODEL}@champion")
thr = float(champ.tags.get("alert_threshold"))
print("champion version", champ.version, "threshold", thr)

# COMMAND ----------
feat = spark.table(f"{CAT}.ml.truck_features_hourly").toPandas()
pred = model.predict(feat[feature_columns()])
scored = pd.concat([feat[["truck_id", "hour_ts", "label", "hours_to_failure", "split"]].reset_index(drop=True),
                    pred.reset_index(drop=True)], axis=1)
scored["model_version"] = str(champ.version)
(spark.createDataFrame(scored).write.mode("overwrite").option("overwriteSchema", "true")
      .saveAsTable(f"{CAT}.ml.risk_scores_hourly"))
spark.sql(f"COMMENT ON TABLE {CAT}.ml.risk_scores_hourly IS 'Hourly champion scores with top-3 TreeSHAP drivers (all truck-hours).'")

# COMMAND ----------
# MAGIC %md ## Daily grain + prescriptive economics

# COMMAND ----------
scored["score_date"] = scored["hour_ts"].dt.date
scored = scored.sort_values(["truck_id", "hour_ts"])
day_max = scored.groupby(["truck_id", "score_date"])["risk_score"].max().rename("max_risk_score_day")
daily = scored.groupby(["truck_id", "score_date"]).tail(1).set_index(["truck_id", "score_date"]).join(day_max).reset_index()
fleet = spark.table(f"{CAT}.silver.fleet_registry").select("truck_id", "pit_id").toPandas()
daily = daily.merge(fleet, on="truck_id", how="left")

econ = {m: event_economics(cfg, m) for m in list(cfg["repair_hours_by_failure_mode"]) + [None]}
daily["expected_unplanned_cost_usd"] = [round(r * econ[m if m in econ else None]["unplanned_cost_usd"], 0)
                                        for r, m in zip(daily["risk_score"], daily["likely_failure_mode"])]
daily["usd_avoided_if_actioned"] = [round(usd_avoided(r, cfg, m), 0) for r, m in
                                    zip(daily["risk_score"], daily["likely_failure_mode"])]
daily["alert"] = daily["risk_score"] >= thr
daily["recommended_action"] = np.select(
    [daily["risk_band"] == "high", daily["risk_band"] == "medium"],
    ["Schedule planned repair within 24 h", "Inspect at next shift change"], default="Monitor")
latest = daily["score_date"].max()
daily["is_latest"] = daily["score_date"] == latest
daily["priority_rank"] = None
mask = daily["is_latest"]
daily.loc[mask, "priority_rank"] = daily.loc[mask, "usd_avoided_if_actioned"].rank(ascending=False, method="first").astype(int)
daily = daily.rename(columns={"hour_ts": "scored_hour_ts", "label": "actual_failure_within_72h"})
daily["actual_failure_within_72h"] = np.where(daily["scored_hour_ts"] > daily["scored_hour_ts"].max() - pd.Timedelta(hours=72),
                                              None, daily["actual_failure_within_72h"])
daily["alert_threshold"] = thr
cols = ["truck_id", "score_date", "pit_id", "scored_hour_ts", "risk_score", "max_risk_score_day", "risk_band", "alert",
        "alert_threshold", "likely_failure_mode", "expected_unplanned_cost_usd", "usd_avoided_if_actioned",
        "recommended_action", "priority_rank", "is_latest", "actual_failure_within_72h", "model_version"]
out = daily[cols].copy()
out["priority_rank"] = out["priority_rank"].astype("float").astype("Int64")
out["actual_failure_within_72h"] = out["actual_failure_within_72h"].astype("float").astype("Int64")

sdf = spark.createDataFrame(out)
sdf.write.mode("overwrite").option("overwriteSchema", "true").saveAsTable(f"{CAT}.gold.failure_risk_scores")
spark.sql(f"ALTER TABLE {CAT}.gold.failure_risk_scores SET TBLPROPERTIES (delta.enableChangeDataFeed = true, quality = 'gold')")
for c in ["truck_id", "score_date"]:
    spark.sql(f"ALTER TABLE {CAT}.gold.failure_risk_scores ALTER COLUMN {c} SET NOT NULL")
try:
    spark.sql(f"ALTER TABLE {CAT}.gold.failure_risk_scores ADD CONSTRAINT failure_risk_scores_pk PRIMARY KEY (truck_id, score_date)")
except Exception as e:
    print("pk exists:", str(e)[:120])
spark.sql(f"""COMMENT ON TABLE {CAT}.gold.failure_risk_scores IS
 'Daily (end-of-day) probability of a major haul-truck failure within 72 h from the @champion model, with risk band,
  likely failure mode, expected unplanned cost and USD avoided if actioned (simulated, to be validated in pilot with customer baseline).'""")

top = out[out["is_latest"]].sort_values("priority_rank").head(10)
display(top)
record_evidence(spark, CAT, "batch_score", {
    "champion_version": champ.version, "threshold": thr, "hourly_rows": len(scored), "daily_rows": len(out),
    "latest_date": str(latest), "alerts_latest_day": int(out.loc[out["is_latest"], "alert"].sum()),
    "usd_avoided_latest_day_total": float(out.loc[out["is_latest"] & out["alert"], "usd_avoided_if_actioned"].sum()),
    "top10": top.astype(str).to_dict("records")}, RUN_ID)

# COMMAND ----------
# MAGIC %md ## Champion performance summary (feeds the App, the What-if simulator and the deck)

# COMMAND ----------
# Evaluate the champion on the CURRENT held-out test window (so the summary always matches the served model)
from src.ml.metrics import event_metrics, pr_auc as _prauc, precision_recall_at, threshold_at_precision
test = scored[scored["split"] == "test"]
fails = spark.sql(f"SELECT truck_id, failure_mode, failure_ts FROM {CAT}.silver.failure_events").toPandas()
fails["failure_ts"] = pd.to_datetime(fails["failure_ts"], utc=True).dt.tz_localize(None)
ev = event_metrics(test[["truck_id", "hour_ts", "risk_score"]].rename(columns={"risk_score": "score"}), fails, thr)
tprec, trec = precision_recall_at(test["label"].values, test["risk_score"].values, thr)
_, _, rec80 = threshold_at_precision(test["label"].values, test["risk_score"].values, 0.8)
m = mlflow.get_run(champ.run_id).data.metrics
summary = pd.DataFrame([{
    "model_name": MODEL, "champion_version": str(champ.version), "model_kind": champ.tags.get("model_kind"),
    "alert_threshold": thr, "data_cutoff": champ.tags.get("data_cutoff"),
    "test_pr_auc": _prauc(test["label"], test["risk_score"]), "val_pr_auc": m.get("val_pr_auc"),
    "test_recall_at_80_precision": rec80,
    "test_precision_at_threshold": tprec, "test_recall_at_threshold": trec,
    "event_recall": ev["event_recall"], "actionable_event_recall_24h": ev["actionable_event_recall"],
    "median_lead_time_hours": ev["median_lead_time_hours"],
    "false_alarm_rate_per_truck_week": ev["false_alarm_rate_per_truck_week"],
    "test_events_evaluated": ev["events_evaluated"], "mlflow_run_id": champ.run_id,
    "label": "champion metrics on held-out synthetic test window (recomputed at scoring time)"}])
spark.createDataFrame(summary).write.mode("overwrite").option("overwriteSchema", "true").saveAsTable(f"{CAT}.gold.model_performance_summary")
spark.sql(f"COMMENT ON TABLE {CAT}.gold.model_performance_summary IS 'One row: @champion model test metrics (PR-AUC, recall@80%P, lead time, false alarms, actionable recall). Synthetic data.'")
display(summary)
