# Databricks notebook source
# MAGIC %md
# MAGIC # 05 · Champion / challenger promotion + real-time serving
# MAGIC `@challenger` is promoted to `@champion` **only if** it beats the current champion on the *same, current*
# MAGIC test window (PR-AUC, with recall@80 %P as tie-breaker) and beats the logistic-regression baseline.
# MAGIC The serving endpoint `apm-failure-risk` is then pointed at the champion version.

# COMMAND ----------
# MAGIC %pip install -q lightgbm==4.6.0 "mlflow[databricks]>=3.4" scikit-learn==1.6.1 "databricks-sdk>=0.81"
# MAGIC %restart_python

# COMMAND ----------
import os, sys, json, time
ROOT = os.path.abspath(os.path.join(os.getcwd(), "..", ".."))
sys.path.insert(0, ROOT)
import mlflow, pandas as pd
from mlflow import MlflowClient
from src.jobs._common import param, record_evidence
from src.ml.features import feature_columns
from src.ml.metrics import pr_auc, threshold_at_precision

CAT = param(dbutils, "catalog", "fe_bar_cordillera")
ENDPOINT = param(dbutils, "serving_endpoint", "apm-failure-risk")
RUN_ID = param(dbutils, "job_run_id", "")
MODEL = f"{CAT}.ml.truck_failure_risk"
mlflow.set_registry_uri("databricks-uc")
client = MlflowClient()

test = spark.table(f"{CAT}.ml.truck_features_hourly").where("split = 'test'").toPandas()

def score(version):
    m = mlflow.pyfunc.load_model(f"models:/{MODEL}/{version}")
    p = m.predict(test[feature_columns()])["risk_score"].values
    _, _, rec = threshold_at_precision(test["label"].values, p, 0.8)
    return {"version": str(version), "test_pr_auc": pr_auc(test["label"], p), "test_recall_at_80p": rec}

chal = client.get_model_version_by_alias(MODEL, "challenger")
base = client.get_model_version_by_alias(MODEL, "baseline")
res_chal, res_base = score(chal.version), score(base.version)
try:
    champ = client.get_model_version_by_alias(MODEL, "champion")
    res_champ = score(champ.version) if champ.version != chal.version else res_chal
except Exception:
    champ, res_champ = None, None

beats_baseline = res_chal["test_pr_auc"] > res_base["test_pr_auc"]
beats_champion = res_champ is None or (res_chal["test_pr_auc"], res_chal["test_recall_at_80p"]) > \
                 (res_champ["test_pr_auc"], res_champ["test_recall_at_80p"])
promote = beats_baseline and beats_champion and (champ is None or champ.version != chal.version)
if promote:
    client.set_registered_model_alias(MODEL, "champion", chal.version)
    client.set_model_version_tag(MODEL, chal.version, "promoted_by_job_run", RUN_ID)
decision = {"challenger": res_chal, "baseline": res_base, "previous_champion": res_champ,
            "beats_baseline": beats_baseline, "beats_champion": beats_champion, "promoted": promote}
print(json.dumps(decision, indent=2))
if champ is None and not promote:
    raise Exception("No champion exists and challenger did not beat the baseline - refusing to serve a weak model")

# COMMAND ----------
# MAGIC %md ## Serving endpoint → champion version (scale-to-zero, Small)

# COMMAND ----------
from databricks.sdk import WorkspaceClient
from databricks.sdk.service.serving import (EndpointCoreConfigInput, ServedEntityInput, EndpointTag,
                                            AiGatewayConfig, AiGatewayInferenceTableConfig)
w = WorkspaceClient()
champion_version = client.get_model_version_by_alias(MODEL, "champion").version
entity = ServedEntityInput(entity_name=MODEL, entity_version=str(champion_version), workload_size="Small",
                           scale_to_zero_enabled=True, name="truck_failure_risk_champion")
gateway = AiGatewayConfig(inference_table_config=AiGatewayInferenceTableConfig(
    enabled=True, catalog_name=CAT, schema_name="ml", table_name_prefix="apm_failure_risk"))
existing = {e.name for e in w.serving_endpoints.list()}
if ENDPOINT not in existing:
    w.serving_endpoints.create(name=ENDPOINT, config=EndpointCoreConfigInput(name=ENDPOINT, served_entities=[entity]),
                               ai_gateway=gateway,
                               tags=[EndpointTag(key="domain", value="apm"), EndpointTag(key="cost_center", value="engineering")])
    action = "created"
else:
    cur = w.serving_endpoints.get(ENDPOINT)
    cur_v = cur.config.served_entities[0].entity_version if cur.config and cur.config.served_entities else None
    if str(cur_v) != str(champion_version) and not (cur.state and str(cur.state.config_update) == "EndpointStateConfigUpdate.IN_PROGRESS"):
        w.serving_endpoints.update_config(name=ENDPOINT, served_entities=[entity])
        action = f"updated {cur_v} -> {champion_version}"
    else:
        action = f"unchanged (serving v{cur_v})"
print("endpoint", ENDPOINT, action)

record_evidence(spark, CAT, "register_and_promote", {**decision, "champion_version": champion_version,
                                                    "endpoint": ENDPOINT, "endpoint_action": action}, RUN_ID)
