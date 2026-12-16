# Databricks notebook source
# MAGIC %md
# MAGIC # 10a · Apply governance as code
# MAGIC Tags (schema, table, column), column comments, least-privilege grants for the four APM groups and the App
# MAGIC service principal, then measures coverage (every object tagged/commented?) as evidence.
# MAGIC Grants to principals that do not exist are recorded — never silently skipped.

# COMMAND ----------
import os, sys, json, yaml
ROOT = os.path.abspath(os.path.join(os.getcwd(), "..", ".."))
sys.path.insert(0, ROOT)
from src.jobs._common import param, record_evidence

CAT = param(dbutils, "catalog", "fe_bar_cordillera")
RUN_ID = param(dbutils, "job_run_id", "")
APP = param(dbutils, "app_name", "cordillera-apm-control-tower")
gov = yaml.safe_load(open(os.path.join(ROOT, "src", "governance", "governance.yml")))

def tag_sql(d):
    return ", ".join(f"'{k}' = '{v}'" for k, v in d.items())

tables = spark.sql(f"""SELECT table_schema, table_name, table_type FROM {CAT}.information_schema.tables
                       WHERE table_schema IN ('bronze','silver','gold','ml','ops')""").collect()
KIND = {"MANAGED": "TABLE", "EXTERNAL": "TABLE", "VIEW": "VIEW", "MATERIALIZED_VIEW": "MATERIALIZED VIEW",
        "STREAMING_TABLE": "STREAMING TABLE", "METRIC_VIEW": "VIEW"}

# COMMAND ----------
# MAGIC %md ## Tags

# COMMAND ----------
results = {"schema_tags": {}, "table_tags": {"ok": 0, "failed": []}, "column_tags": {}, "comments": {"ok": 0, "failed": []}}
for schema, lt in gov["layer_tags"].items():
    tags = {**gov["common_tags"], **lt}
    try:
        spark.sql(f"ALTER SCHEMA {CAT}.{schema} SET TAGS ({tag_sql(tags)})")
        results["schema_tags"][schema] = "ok"
    except Exception as e:
        results["schema_tags"][schema] = f"error: {str(e)[:200]}"
try:
    spark.sql(f"ALTER CATALOG {CAT} SET TAGS ({tag_sql({**gov['common_tags'], 'data_classification': 'internal'})})")
    results["catalog_tags"] = "ok"
except Exception as e:
    results["catalog_tags"] = f"error: {str(e)[:200]}"

for t in tables:
    fq = f"{CAT}.{t.table_schema}.{t.table_name}"
    tags = {**gov["common_tags"], **gov["layer_tags"][t.table_schema]}
    kind = KIND.get(t.table_type, "TABLE")
    try:
        spark.sql(f"ALTER {kind} {fq} SET TAGS ({tag_sql(tags)})")
        results["table_tags"]["ok"] += 1
    except Exception as e:
        try:  # SET TAG works on every securable type
            for k, v in tags.items():
                spark.sql(f"SET TAG ON TABLE {fq} `{k}` = `{v}`")
            results["table_tags"]["ok"] += 1
        except Exception as e2:
            results["table_tags"]["failed"].append({"table": fq, "error": str(e2)[:160]})

for tname, cols in gov["column_tags"].items():
    for col, tags in cols.items():
        fq = f"{CAT}.{tname}"
        try:
            for k, v in tags.items():
                spark.sql(f"SET TAG ON COLUMN {fq}.{col} `{k}` = `{v}`")
            results["column_tags"][f"{tname}.{col}"] = "ok"
        except Exception as e:
            results["column_tags"][f"{tname}.{col}"] = f"error: {str(e)[:160]}"
print(json.dumps(results["table_tags"], indent=1)[:2000])

# COMMAND ----------
# MAGIC %md ## Column comments (only where missing)

# COMMAND ----------
cols = spark.sql(f"""SELECT table_schema, table_name, column_name, comment FROM {CAT}.information_schema.columns
                     WHERE table_schema IN ('gold','ml','ops') AND (comment IS NULL OR comment = '')""").collect()
ttype = {(t.table_schema, t.table_name): t.table_type for t in tables}
for c in cols:
    text = gov["column_comments"].get(c.column_name)
    if not text:
        continue
    fq = f"{CAT}.{c.table_schema}.{c.table_name}"
    if ttype.get((c.table_schema, c.table_name)) in ("METRIC_VIEW",):
        continue
    try:
        spark.sql(f"COMMENT ON COLUMN {fq}.`{c.column_name}` IS '{text}'")
        results["comments"]["ok"] += 1
    except Exception as e:
        results["comments"]["failed"].append({"column": f"{fq}.{c.column_name}", "error": str(e)[:120]})

# COMMAND ----------
# MAGIC %md ## Grants (groups + App service principal)

# COMMAND ----------
grant_log = []
def grant(securable, privs, principal):
    for p in privs:
        stmt = f"GRANT {p} ON {securable} TO `{principal}`"
        try:
            spark.sql(stmt); grant_log.append({"principal": principal, "securable": securable, "privilege": p, "status": "granted"})
        except Exception as e:
            msg = str(e)
            status = "principal_does_not_exist" if "PRINCIPAL_DOES_NOT_EXIST" in msg else f"error: {msg[:140]}"
            grant_log.append({"principal": principal, "securable": securable, "privilege": p, "status": status})

for group, items in gov["grants"].items():
    for it in items:
        grant(it["securable"].replace("fe_bar_cordillera", CAT), it["privileges"], group)

from databricks.sdk import WorkspaceClient
w = WorkspaceClient()
try:
    sp_app_id = w.apps.get(APP).service_principal_client_id
    for it in gov["app_grants"]:
        grant(it["securable"].replace("fe_bar_cordillera", CAT), it["privileges"], sp_app_id)
except Exception as e:
    grant_log.append({"principal": f"app:{APP}", "status": f"app not deployed yet: {str(e)[:100]}"})

import pandas as pd
gl = pd.DataFrame(grant_log)
display(gl)
spark.createDataFrame(gl.astype(str)).write.mode("overwrite").option("overwriteSchema", "true").saveAsTable(f"{CAT}.ops.governance_grant_log")

# COMMAND ----------
# MAGIC %md ## Coverage evidence

# COMMAND ----------
cov = spark.sql(f"""
WITH t AS (SELECT table_schema, table_name, comment FROM {CAT}.information_schema.tables WHERE table_schema IN ('bronze','silver','gold','ml','ops')),
tt AS (SELECT DISTINCT schema_name, table_name FROM {CAT}.information_schema.table_tags WHERE tag_name = 'domain'),
c AS (SELECT table_schema, count(*) n, count_if(comment IS NOT NULL AND comment <> '') commented FROM {CAT}.information_schema.columns
      WHERE table_schema IN ('bronze','silver','gold','ml','ops') GROUP BY table_schema)
SELECT t.table_schema, count(*) tables, count_if(t.comment IS NOT NULL AND t.comment <> '') tables_commented,
       count(tt.table_name) tables_tagged, max(c.n) columns, max(c.commented) columns_commented
FROM t LEFT JOIN tt ON t.table_schema = tt.schema_name AND t.table_name = tt.table_name
LEFT JOIN c ON t.table_schema = c.table_schema GROUP BY t.table_schema ORDER BY 1""").toPandas()
display(cov)
summary = gl.groupby("status").size().to_dict() if len(gl) else {}
record_evidence(spark, CAT, "apply_governance", {"tags": results, "grant_status_counts": summary,
                                                "grants": grant_log, "coverage": cov.to_dict("records")}, RUN_ID)
