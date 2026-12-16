# Databricks notebook source
# MAGIC %md
# MAGIC # 04 · Train the 72-hour haul-truck failure model (champion candidate + baseline challenger)
# MAGIC * Features: hourly aggregates → rolling 24 h / 7 d mean, 24 h slope, z-score vs the truck's own lagged baseline
# MAGIC * Label: major unplanned failure (silver.failure_events) within the next 72 h
# MAGIC * Split: strictly chronological train / val / test with a 72 h embargo between partitions
# MAGIC * Automated leakage tests must pass before any model is logged
# MAGIC * MLflow tracking + Unity Catalog registry: LightGBM candidate vs logistic-regression baseline

# COMMAND ----------
# MAGIC %pip install -q lightgbm==4.6.0 "mlflow[databricks]>=3.4" scikit-learn==1.6.1
# MAGIC %restart_python

# COMMAND ----------
import os, sys, json, tempfile, datetime as dt
ROOT = os.path.abspath(os.path.join(os.getcwd(), "..", ".."))
sys.path.insert(0, ROOT)
import numpy as np, pandas as pd, joblib, mlflow, lightgbm, sklearn
from mlflow.models import infer_signature
from src.jobs._common import param, record_evidence, load_config
from src.ml.features import (feature_columns, build_features, add_labels, time_split, SENSORS, HORIZON_H)
from src.ml.train_core import fit_lgbm, fit_logreg, evaluate, LGBM_PARAMS
from src.ml.risk_model import CordilleraRiskModel

CAT = param(dbutils, "catalog", "fe_bar_cordillera")
RUN_ID = param(dbutils, "job_run_id", "")
MODEL = f"{CAT}.ml.truck_failure_risk"
cfg = load_config()
USER = spark.sql("SELECT current_user()").first()[0]
mlflow.set_registry_uri("databricks-uc")
mlflow.set_experiment(f"/Users/{USER}/cordillera_apm_truck_failure_risk")

# COMMAND ----------
# MAGIC %md ## 1 · Hourly aggregation (Spark) → features (pandas, backward-looking only)

# COMMAND ----------
sensor_aggs = ",\n".join(f"avg({s}) AS {s}" for s in SENSORS)
hourly = spark.sql(f"""
  SELECT truck_id, date_trunc('HOUR', event_ts) AS hour_ts, {sensor_aggs},
         avg(payload_tons) AS payload_tons,
         avg(CASE WHEN payload_tons > 50 THEN 1.0 ELSE 0.0 END) AS loaded_frac,
         count(*) AS obs_count
  FROM {CAT}.silver.telemetry_clean GROUP BY truck_id, date_trunc('HOUR', event_ts)""").toPandas()
wo = spark.sql(f"SELECT truck_id, wo_type, failure_code, opened_ts, closed_ts FROM {CAT}.silver.work_orders_clean").toPandas()
fails = (spark.sql(f"SELECT truck_id, failure_mode, failure_ts FROM {CAT}.silver.failure_events").toPandas())
fails["failure_ts"] = pd.to_datetime(fails["failure_ts"], utc=True).dt.tz_localize(None)
print(hourly.shape, wo.shape, fails.shape)

feats = build_features(hourly, wo)
lab = add_labels(feats, fails)
start = lab["hour_ts"].min().normalize()
sp = time_split(lab, start)
bounds = {r.boundary: str(r.ts) for r in sp["_bounds"].itertuples()}
for k in ["train", "val", "test"]:
    print(k, len(sp[k]), "positives", int(sp[k]["label"].sum()))
print(bounds)

# COMMAND ----------
# MAGIC %md ## 2 · Automated leakage tests (fail the task if any test fails)

# COMMAND ----------
from src.ml.leakage import run_leakage_suite
leak = run_leakage_suite(hourly, wo, fails, sp, feature_columns(), horizon_h=HORIZON_H)
print(json.dumps(leak, indent=2, default=str))
assert all(t["pass"] for t in leak["tests"]), "Leakage test failed - refusing to train"

# COMMAND ----------
# MAGIC %md ## 3 · Persist the feature table (one row per truck-hour, with split assignment)

# COMMAND ----------
def assign_split(ts):
    b = {k: pd.Timestamp(v) for k, v in bounds.items()}
    return np.select([ts < b["train_end"], (ts >= b["val_start"]) & (ts < b["val_end"]), ts >= b["test_start"]],
                     ["train", "val", "test"], default="embargo")
lab["split"] = assign_split(lab["hour_ts"])
lab["next_failure_mode"] = lab["next_failure_mode"].astype("string")
(spark.createDataFrame(lab).write.mode("overwrite").option("overwriteSchema", "true")
      .option("delta.enableChangeDataFeed", "true").saveAsTable(f"{CAT}.ml.truck_features_hourly"))
spark.sql(f"""COMMENT ON TABLE {CAT}.ml.truck_features_hourly IS
 'Model features per truck-hour (backward-looking rolling windows), 72 h label, and chronological split. Built by job_apm_end_to_end/train_failure_model.'""")
try:
    spark.sql(f"ALTER TABLE {CAT}.ml.truck_features_hourly ALTER COLUMN truck_id SET NOT NULL")
    spark.sql(f"ALTER TABLE {CAT}.ml.truck_features_hourly ALTER COLUMN hour_ts SET NOT NULL")
    spark.sql(f"ALTER TABLE {CAT}.ml.truck_features_hourly ADD CONSTRAINT truck_features_pk PRIMARY KEY (truck_id, hour_ts)")
except Exception as e:
    print("PK constraint:", str(e)[:200])

# COMMAND ----------
# MAGIC %md ## 4 · Train + evaluate both models, log to MLflow, register in Unity Catalog

# COMMAND ----------
def log_candidate(kind, model, metrics, per_event, params):
    meta = {"kind": kind, "alert_threshold": metrics["alert_threshold"], "horizon_hours": HORIZON_H,
            "features": feature_columns(), "bounds": bounds}
    with tempfile.TemporaryDirectory() as d:
        joblib.dump(model, f"{d}/model.joblib")
        json.dump(meta, open(f"{d}/meta.json", "w"))
        X_ex = sp["test"][feature_columns()].head(5)
        sample_out = CordilleraRiskModel()
        sample_out.model, sample_out.meta, sample_out.cols = model, meta, feature_columns()
        y_ex = sample_out.predict(None, X_ex)
        with mlflow.start_run(run_name=f"{kind}_{dt.datetime.utcnow():%Y%m%d_%H%M}") as run:
            mlflow.log_params({**params, "model_kind": kind, "horizon_h": HORIZON_H, "n_features": len(feature_columns()),
                               "train_rows": len(sp["train"]), "val_rows": len(sp["val"]), "test_rows": len(sp["test"]),
                               **{f"bound_{k}": v for k, v in bounds.items()}})
            mlflow.log_metrics({k: float(v) for k, v in metrics.items() if isinstance(v, (int, float)) and v is not None})
            mlflow.log_dict({"per_event": per_event}, "eval/test_per_event.json")
            mlflow.log_dict(leak, "eval/leakage_report.json")
            info = mlflow.pyfunc.log_model(
                name="model", python_model=CordilleraRiskModel(),
                artifacts={"model": f"{d}/model.joblib", "meta": f"{d}/meta.json"},
                code_paths=[os.path.join(ROOT, "src")],
                pip_requirements=[f"lightgbm=={lightgbm.__version__}", f"scikit-learn=={sklearn.__version__}",
                                  f"pandas=={pd.__version__}", f"numpy=={np.__version__}", "joblib", "pyyaml"],
                signature=infer_signature(X_ex, y_ex), input_example=X_ex,
                registered_model_name=MODEL)
            return run.info.run_id, info.registered_model_version

results = {}
lgbm = fit_lgbm(sp["train"], sp["val"])
m_lgbm = evaluate(lgbm, sp["val"], sp["test"], fails, cfg["model_policy"]["alert_precision_target"])
pe_lgbm = m_lgbm.pop("_per_event")
results["lightgbm"] = (lgbm, m_lgbm, pe_lgbm, {**LGBM_PARAMS, "best_iteration": int(lgbm.best_iteration_ or 0)})

lr = fit_logreg(sp["train"])
m_lr = evaluate(lr, sp["val"], sp["test"], fails, cfg["model_policy"]["alert_precision_target"])
pe_lr = m_lr.pop("_per_event")
results["logistic_regression"] = (lr, m_lr, pe_lr, {"C": 0.5, "class_weight": "balanced"})

versions = {}
for kind, (model, metrics, pe, params) in results.items():
    run_id, version = log_candidate(kind, model, metrics, pe, params)
    versions[kind] = {"run_id": run_id, "version": str(version), "metrics": metrics}
    print(kind, "v", version, {k: round(v, 4) for k, v in metrics.items() if isinstance(v, float)})

# COMMAND ----------
# MAGIC %md ## 5 · Tag versions; best new model by **validation** PR-AUC becomes `@challenger`

# COMMAND ----------
from mlflow import MlflowClient
client = MlflowClient()
data_cutoff = str(lab["hour_ts"].max())
for kind, v in versions.items():
    for k, val in {"model_kind": kind, "data_cutoff": data_cutoff, "alert_threshold": v["metrics"]["alert_threshold"],
                   "val_pr_auc": v["metrics"]["val_pr_auc"], "test_pr_auc": v["metrics"]["test_pr_auc"],
                   "training_job_run_id": RUN_ID, "synthetic_data": "true"}.items():
        client.set_model_version_tag(MODEL, v["version"], k, str(val))
best = max(versions, key=lambda k: versions[k]["metrics"]["val_pr_auc"])
client.set_registered_model_alias(MODEL, "challenger", versions[best]["version"])
client.set_registered_model_alias(MODEL, "baseline", versions["logistic_regression"]["version"])
dbutils.jobs.taskValues.set("challenger_version", versions[best]["version"])
dbutils.jobs.taskValues.set("baseline_version", versions["logistic_regression"]["version"])

# global importance (mean |TreeSHAP| on test) for the model card / governance page
from src.ml.risk_model import contributions
c = contributions(lgbm, sp["test"][feature_columns()].astype(float))
imp = pd.DataFrame({"feature": feature_columns(), "mean_abs_shap": np.abs(c).mean(axis=0)}).sort_values("mean_abs_shap", ascending=False)
spark.createDataFrame(imp.assign(model_version=versions["lightgbm"]["version"])).write.mode("overwrite") \
     .option("overwriteSchema", "true").saveAsTable(f"{CAT}.ml.global_feature_importance")
display(imp.head(15))

record_evidence(spark, CAT, "train_failure_model", {
    "bounds": bounds, "rows": {k: int(len(sp[k])) for k in ["train", "val", "test"]},
    "positives": {k: int(sp[k]["label"].sum()) for k in ["train", "val", "test"]},
    "leakage": leak, "versions": {k: {"version": v["version"], "run_id": v["run_id"], "metrics": v["metrics"]}
                                  for k, v in versions.items()},
    "challenger": best, "top_features": imp.head(10).to_dict("records"),
    "lib_versions": {"lightgbm": lightgbm.__version__, "sklearn": sklearn.__version__, "mlflow": mlflow.__version__}}, RUN_ID)
