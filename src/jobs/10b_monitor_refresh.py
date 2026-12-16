# Databricks notebook source
# MAGIC %md
# MAGIC # 10b · Data quality monitoring, freshness/volume SLAs, model drift (PSI)
# MAGIC * Lakehouse Monitoring (data quality monitoring) profiles on silver telemetry, gold availability and risk scores
# MAGIC * Schema-level anomaly detection (freshness + completeness) on `silver` and `gold`
# MAGIC * Freshness & volume SLA checks → `ops.data_health_checks`
# MAGIC * Monthly PSI on the risk-score distribution and key features → `ml.risk_score_drift_monthly`

# COMMAND ----------
# MAGIC %pip install -q "databricks-sdk>=0.81"
# MAGIC %restart_python

# COMMAND ----------
import os, sys, json, datetime as dt
ROOT = os.path.abspath(os.path.join(os.getcwd(), "..", ".."))
sys.path.insert(0, ROOT)
import numpy as np, pandas as pd
from databricks.sdk import WorkspaceClient
from src.jobs._common import param, record_evidence
from src.ml.metrics import psi

CAT = param(dbutils, "catalog", "fe_bar_cordillera")
RUN_ID = param(dbutils, "job_run_id", "")
w = WorkspaceClient()
me = w.current_user.me().user_name
ASSETS = f"/Workspace/Users/{me}/cordillera_apm_monitoring"
H = {"Accept": "application/json", "Content-Type": "application/json"}

# COMMAND ----------
# MAGIC %md ## 1 · Lakehouse Monitoring profiles (create once, refresh every run)

# COMMAND ----------
MONITORS = {
    f"{CAT}.silver.telemetry_clean": {"time_series": {"timestamp_col": "event_ts", "granularities": ["1 day"]}},
    f"{CAT}.gold.fleet_availability_daily": {"snapshot": {}},
    f"{CAT}.gold.failure_risk_scores": {"time_series": {"timestamp_col": "scored_hour_ts", "granularities": ["1 week"]}},
}
monitor_status = {}
for table, spec in MONITORS.items():
    try:
        try:
            w.api_client.do("GET", f"/api/2.1/unity-catalog/tables/{table}/monitor", headers=H)
            exists = True
        except Exception:
            exists = False
        if not exists:
            body = {"assets_dir": ASSETS, "output_schema_name": f"{CAT}.ops", **spec}
            w.api_client.do("POST", f"/api/2.1/unity-catalog/tables/{table}/monitor", body=body, headers=H)
            monitor_status[table] = "created"
        else:
            r = w.api_client.do("POST", f"/api/2.1/unity-catalog/tables/{table}/monitor/refreshes", headers=H)
            monitor_status[table] = f"refresh queued {r.get('refresh_id')}"
    except Exception as e:
        monitor_status[table] = f"error: {str(e)[:200]}"
print(json.dumps(monitor_status, indent=2))

# COMMAND ----------
# MAGIC %md ## 2 · Schema-level anomaly detection (freshness / completeness)

# COMMAND ----------
anomaly = {}
for schema in ["silver", "gold"]:
    try:
        sid = w.schemas.get(f"{CAT}.{schema}").schema_id
        try:
            w.api_client.do("POST", "/api/data-quality/v1/monitors", headers=H,
                            body={"object_type": "schema", "object_id": sid, "anomaly_detection_config": {}})
            anomaly[schema] = "enabled"
        except Exception as e:
            anomaly[schema] = "already enabled" if "ALREADY_EXISTS" in str(e) or "already exists" in str(e).lower() else f"error: {str(e)[:200]}"
    except Exception as e:
        anomaly[schema] = f"error: {str(e)[:200]}"
print(anomaly)

# COMMAND ----------
# MAGIC %md ## 3 · Freshness & volume SLAs

# COMMAND ----------
now = dt.datetime.now(dt.timezone.utc)
SLA_H = {"bronze.telemetry_raw": 26, "silver.telemetry_clean": 26, "gold.fleet_availability_daily": 26,
         "gold.failure_risk_scores": 26, "gold.truck_health_snapshot": 26}
checks = []
for t, sla in SLA_H.items():
    sch, tbl = t.split(".")
    # information_schema works for tables, streaming tables and materialized views alike
    lm = spark.sql(f"""SELECT last_altered FROM {CAT}.information_schema.tables
                       WHERE table_schema = '{sch}' AND table_name = '{tbl}'""").first()[0]
    last = lm.replace(tzinfo=dt.timezone.utc) if lm.tzinfo is None else lm
    age_h = (now - last).total_seconds() / 3600
    checks.append({"check": f"freshness:{t}", "value": str(round(age_h, 2)), "rule": f"last write <= {sla} h", "pass": age_h <= sla,
                   "checked_at": now})
vol = spark.sql(f"SELECT event_date, count(*) n FROM {CAT}.silver.telemetry_clean GROUP BY event_date ORDER BY event_date").toPandas()
full = vol.iloc[1:-1]   # first/last day are partial (UTC boundaries)
mean, last_full = full["n"].mean(), full["n"].iloc[-1]
dev = abs(last_full - mean) / mean
checks.append({"check": "volume:silver.telemetry_clean_last_full_day", "value": f"{int(last_full)} rows vs mean {int(mean)} ({dev:.1%})",
               "rule": "within +/-20 % of trailing mean", "pass": dev <= 0.2, "checked_at": now})
spark.createDataFrame(pd.DataFrame(checks).assign(value=lambda x: x["value"].astype(str))) \
     .write.mode("append").option("mergeSchema", "true").saveAsTable(f"{CAT}.ops.data_health_checks")
for c in checks:
    print("PASS" if c["pass"] else "FAIL", c["check"], c["value"])

# COMMAND ----------
# MAGIC %md ## 4 · Monthly PSI drift (risk score + key features) vs the first full month

# COMMAND ----------
scores = spark.table(f"{CAT}.ml.risk_scores_hourly").select("hour_ts", "risk_score").toPandas()
feats = spark.sql(f"""SELECT hour_ts, hyd_press_z_24h, coolant_z_24h, trans_temp_z_24h, brake_temp_z_24h, vibration_z_24h
                      FROM {CAT}.ml.truck_features_hourly""").toPandas()
scores["month"] = scores["hour_ts"].dt.to_period("M").astype(str)
feats["month"] = feats["hour_ts"].dt.to_period("M").astype(str)
months = sorted(scores["month"].unique())
base_m = months[1] if len(months) > 2 else months[0]   # first month is partial
rows = []
for m in months:
    r = {"month": m, "baseline_month": base_m, "n": int((scores["month"] == m).sum()),
         "psi_risk_score": psi(scores.loc[scores["month"] == base_m, "risk_score"], scores.loc[scores["month"] == m, "risk_score"]),
         "mean_risk_score": float(scores.loc[scores["month"] == m, "risk_score"].mean())}
    for f in ["hyd_press_z_24h", "coolant_z_24h", "trans_temp_z_24h", "brake_temp_z_24h", "vibration_z_24h"]:
        a = feats.loc[feats["month"] == base_m, f].dropna(); b = feats.loc[feats["month"] == m, f].dropna()
        r[f"psi_{f}"] = psi(a, b) if len(a) and len(b) else None
    r["status"] = "significant_drift" if r["psi_risk_score"] >= 0.25 else ("moderate_drift" if r["psi_risk_score"] >= 0.10 else "stable")
    rows.append(r)
drift = pd.DataFrame(rows)
spark.createDataFrame(drift).write.mode("overwrite").option("overwriteSchema", "true").saveAsTable(f"{CAT}.ml.risk_score_drift_monthly")
spark.sql(f"COMMENT ON TABLE {CAT}.ml.risk_score_drift_monthly IS 'Monthly Population Stability Index of the champion risk score and key z-score features vs the first full month. <0.10 stable, 0.10-0.25 moderate, >=0.25 significant.'")
display(drift)

record_evidence(spark, CAT, "monitor_refresh", {"lakehouse_monitors": monitor_status, "anomaly_detection": anomaly,
                                               "sla_checks": [{**c, "checked_at": str(c["checked_at"])} for c in checks],
                                               "psi_monthly": drift.to_dict("records")}, RUN_ID)
