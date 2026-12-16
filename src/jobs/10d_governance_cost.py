# Databricks notebook source
# MAGIC %md
# MAGIC # 10d · Governance tax = governance / DQ / monitoring compute as % of total product compute
# MAGIC Two methods, both reported (see docs/governance.md §Governance tax):
# MAGIC 1. **Billing (authoritative)** — `system.billing.usage` DBUs attributed by `usage_metadata.job_id`,
# MAGIC    `dlt_pipeline_id`, `warehouse_id`, `endpoint_name` for this product's resources (lags a few hours).
# MAGIC 2. **Run-time proxy (immediate)** — serverless task seconds from the Jobs API + pipeline flow seconds from
# MAGIC    the event log, split into governance (quality gate, governance job, quarantine flow) vs. everything else.

# COMMAND ----------
# MAGIC %pip install -q "databricks-sdk>=0.81"
# MAGIC %restart_python

# COMMAND ----------
import os, sys, json, datetime as dt
ROOT = os.path.abspath(os.path.join(os.getcwd(), "..", ".."))
sys.path.insert(0, ROOT)
import pandas as pd
from databricks.sdk import WorkspaceClient
from src.jobs._common import param, record_evidence

CAT = param(dbutils, "catalog", "fe_bar_cordillera")
PIPELINE_ID = param(dbutils, "pipeline_id")
WAREHOUSE_ID = param(dbutils, "warehouse_id")
RUN_ID = param(dbutils, "job_run_id", "")
w = WorkspaceClient()
WS_ID = str(w.get_workspace_id())
jobs = {j.settings.name: j.job_id for j in w.jobs.list() if j.settings.name in ("job_apm_end_to_end", "job_apm_governance")}
GOV_TASKS = {"quality_gate", "apply_governance", "monitor_refresh", "lineage_export", "governance_cost"}
print(jobs)

# COMMAND ----------
# MAGIC %md ## Method 1 · billing

# COMMAND ----------
job_list = ",".join(f"'{v}'" for v in jobs.values())
bill = spark.sql(f"""
WITH u AS (
  SELECT u.*, coalesce(p.pricing.effective_list.default, p.pricing.default) AS price
  FROM system.billing.usage u
  LEFT JOIN system.billing.list_prices p ON u.sku_name = p.sku_name AND u.cloud = p.cloud
       AND u.usage_start_time >= p.price_start_time AND (p.price_end_time IS NULL OR u.usage_start_time < p.price_end_time)
  WHERE u.workspace_id = '{WS_ID}' AND u.usage_date >= current_date() - INTERVAL 7 DAYS)
SELECT CASE
         WHEN usage_metadata.job_id = '{jobs.get("job_apm_governance")}' THEN 'governance_job'
         WHEN billing_origin_product IN ('LAKEHOUSE_MONITORING', 'DATA_QUALITY_MONITORING')
              AND to_json(usage_metadata) LIKE '%{CAT}%' THEN 'dq_monitoring'
         WHEN usage_metadata.job_id = '{jobs.get("job_apm_end_to_end")}' THEN 'e2e_job_tasks'
         WHEN usage_metadata.dlt_pipeline_id = '{PIPELINE_ID}' THEN 'medallion_pipeline'
         WHEN usage_metadata.warehouse_id = '{WAREHOUSE_ID}' THEN 'sql_warehouse'
         WHEN usage_metadata.endpoint_name IN ('apm-failure-risk', 'cordillera-apm-ai-search') THEN 'serving_and_search'
         WHEN custom_tags['project'] = 'cordillera_apm' THEN 'other_tagged'
       END AS category,
       CAST(sum(usage_quantity) AS DOUBLE) AS dbus, CAST(sum(usage_quantity * price) AS DOUBLE) AS usd_list
FROM u
WHERE usage_metadata.job_id IN ({job_list}) OR usage_metadata.dlt_pipeline_id = '{PIPELINE_ID}'
   OR usage_metadata.warehouse_id = '{WAREHOUSE_ID}'
   OR usage_metadata.endpoint_name IN ('apm-failure-risk', 'cordillera-apm-ai-search')
   OR custom_tags['project'] = 'cordillera_apm'
   OR (billing_origin_product IN ('LAKEHOUSE_MONITORING', 'DATA_QUALITY_MONITORING') AND to_json(usage_metadata) LIKE '%{CAT}%')
GROUP BY 1""").toPandas()
print(bill.to_string() if len(bill) else "billing: no rows yet (system.billing.usage lags a few hours)")

# COMMAND ----------
# MAGIC %md ## Method 2 · run-time proxy (serverless seconds)

# COMMAND ----------
rows = []
for name, jid in jobs.items():
    for r in w.jobs.list_runs(job_id=jid, completed_only=True, limit=10, expand_tasks=True):
        for t in r.tasks or []:
            secs = ((t.end_time or 0) - (t.start_time or 0)) / 1000 if t.end_time and t.start_time else 0
            if t.pipeline_task or t.run_job_task or t.condition_task:
                continue  # pipeline counted from its event log; run_job_task counted via the child job
            rows.append({"job": name, "run_id": r.run_id, "task": t.task_key, "seconds": secs,
                         "governance": name == "job_apm_governance" or t.task_key in GOV_TASKS})
tasks = pd.DataFrame(rows)
tasks["seconds"] = tasks["seconds"].astype(float)

flows = spark.sql(f"""
WITH f AS (SELECT origin.flow_name AS flow, origin.update_id AS upd, timestamp,
                  details:flow_progress:status::string AS status
           FROM event_log('{PIPELINE_ID}') WHERE event_type = 'flow_progress')
SELECT flow, upd, CAST((unix_millis(max(timestamp)) - unix_millis(min(timestamp))) / 1000.0 AS DOUBLE) AS seconds
FROM f GROUP BY flow, upd""").toPandas()
flows["governance"] = flows["flow"].str.contains("quarantine")
proxy = pd.DataFrame([
    {"category": "governance_tasks", "seconds": tasks.loc[tasks.governance, "seconds"].sum()},
    {"category": "quarantine_flow", "seconds": flows.loc[flows.governance, "seconds"].sum()},
    {"category": "product_tasks", "seconds": tasks.loc[~tasks.governance, "seconds"].sum()},
    {"category": "pipeline_flows", "seconds": flows.loc[~flows.governance, "seconds"].sum()},
])
gov_s = proxy.loc[proxy.category.isin(["governance_tasks", "quarantine_flow"]), "seconds"].sum()
tot_s = proxy["seconds"].sum()
display(proxy)

# COMMAND ----------
billing_available = len(bill) > 0 and bill["dbus"].fillna(0).sum() > 0
gov_cats = ["governance_job", "dq_monitoring"]
report = []
if billing_available:
    tot = bill["dbus"].sum()
    for _, b in bill.iterrows():
        report.append({"category": b["category"], "dbus": float(b["dbus"]), "usd_list": float(b["usd_list"] or 0),
                       "share_of_total": float(b["dbus"] / tot), "method": "billing system.billing.usage (7 d)"})
    report.append({"category": "GOVERNANCE_TAX", "dbus": float(bill.loc[bill.category.isin(gov_cats), "dbus"].sum()),
                   "usd_list": float(bill.loc[bill.category.isin(gov_cats), "usd_list"].fillna(0).sum()),
                   "share_of_total": float(bill.loc[bill.category.isin(gov_cats), "dbus"].sum() / tot),
                   "method": "billing: governance job + DQ monitoring / all product DBUs (quality_gate task inside e2e job not separable)"})
for _, p in proxy.iterrows():
    report.append({"category": f"proxy:{p['category']}", "dbus": None, "usd_list": None,
                   "share_of_total": float(p["seconds"] / tot_s) if tot_s else None,
                   "method": f"run-time proxy: {p['seconds']:.0f} serverless seconds"})
report.append({"category": "GOVERNANCE_TAX_PROXY", "dbus": None, "usd_list": None,
               "share_of_total": float(gov_s / tot_s) if tot_s else None,
               "method": "run-time proxy: (governance tasks + quarantine flow) / all task + flow seconds, last 10 runs"})
rep = pd.DataFrame(report)
spark.createDataFrame(rep).write.mode("overwrite").option("overwriteSchema", "true").saveAsTable(f"{CAT}.ops.governance_cost_report")
spark.sql(f"COMMENT ON TABLE {CAT}.ops.governance_cost_report IS 'Governance tax: governance/DQ/monitoring compute share of total product compute (billing + run-time proxy).'")
display(rep)
record_evidence(spark, CAT, "governance_cost", {"billing_available": bool(billing_available), "report": rep.to_dict("records"),
                                               "task_seconds": tasks.groupby(["job", "task"])["seconds"].sum().reset_index().to_dict("records")}, RUN_ID)
