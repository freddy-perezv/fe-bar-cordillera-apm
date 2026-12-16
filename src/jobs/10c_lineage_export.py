# Databricks notebook source
# MAGIC %md
# MAGIC # 10c · Unity Catalog lineage export
# MAGIC Pulls table- and column-level lineage for this catalog from `system.access.table_lineage` and
# MAGIC `system.access.column_lineage`, and resolves the full upstream chain of `gold.fleet_availability_daily`
# MAGIC (the KPI behind fleet availability) back to the landing volume.

# COMMAND ----------
import os, sys, json
ROOT = os.path.abspath(os.path.join(os.getcwd(), "..", ".."))
sys.path.insert(0, ROOT)
from src.jobs._common import param, record_evidence

CAT = param(dbutils, "catalog", "fe_bar_cordillera")
RUN_ID = param(dbutils, "job_run_id", "")
TARGET = f"{CAT}.gold.fleet_availability_daily"

# COMMAND ----------
edges = spark.sql(f"""
SELECT DISTINCT source_table_full_name AS source, source_type, target_table_full_name AS target, target_type,
       entity_type, max(event_time) OVER (PARTITION BY source_table_full_name, target_table_full_name) AS last_seen
FROM system.access.table_lineage
WHERE (target_table_catalog = '{CAT}' OR source_table_catalog = '{CAT}')
  AND event_date >= current_date() - INTERVAL 30 DAYS
  AND (source_table_full_name IS NOT NULL OR source_path IS NOT NULL)
""")
edges.write.mode("overwrite").option("overwriteSchema", "true").saveAsTable(f"{CAT}.ops.lineage_table_edges")
e = edges.select("source", "target").distinct().toPandas().dropna()

# walk upstream from the KPI table
chain, frontier, seen = [], [TARGET], set()
while frontier:
    t = frontier.pop()
    for s in e.loc[e["target"] == t, "source"].unique():
        chain.append({"source": s, "target": t})
        if s not in seen:
            seen.add(s); frontier.append(s)
print(json.dumps(chain, indent=1))

paths = spark.sql(f"""SELECT DISTINCT source_path, target_table_full_name FROM system.access.table_lineage
                      WHERE target_table_catalog = '{CAT}' AND source_path IS NOT NULL
                      AND event_date >= current_date() - INTERVAL 30 DAYS""").toPandas()

cols = spark.sql(f"""
SELECT DISTINCT source_table_full_name AS source_table, source_column_name AS source_column,
       target_table_full_name AS target_table, target_column_name AS target_column
FROM system.access.column_lineage
WHERE target_table_full_name = '{TARGET}' AND event_date >= current_date() - INTERVAL 30 DAYS
ORDER BY target_column, source_table, source_column""").toPandas()
display(cols)

record_evidence(spark, CAT, "lineage_export", {
    "target": TARGET, "upstream_table_chain": chain, "landing_paths": paths.to_dict("records"),
    "column_lineage": cols.to_dict("records"), "edges_total": int(len(e))}, RUN_ID)
