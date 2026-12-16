# Databricks notebook source
# MAGIC %md
# MAGIC # 00 · UC bootstrap (idempotent)
# MAGIC Creates the Unity Catalog objects the pipeline depends on *before* it runs:
# MAGIC landing volume, governance functions (column mask on `operator_id`, row filter by `pit_id`),
# MAGIC and the planner ↔ pit assignment table that drives the row filter.

# COMMAND ----------
import os, sys
ROOT = os.path.abspath(os.path.join(os.getcwd(), "..", ".."))
sys.path.insert(0, ROOT)
from src.jobs._common import param, record_evidence

CAT = param(dbutils, "catalog", "fe_bar_cordillera")
print("catalog:", CAT, "| bundle root:", ROOT)

# COMMAND ----------
for schema, comment in [
    ("bronze", "Raw ingestion (Auto Loader) - append-only, source fidelity"),
    ("silver", "Cleaned, conformed, deduplicated, expectation-checked"),
    ("gold", "Business KPIs, model outputs, metric views, knowledge base"),
    ("ml", "Features, model registry, evaluation artifacts"),
    ("ops", "Operational serving (Lakebase synced tables), governance functions, run evidence"),
]:
    spark.sql(f"CREATE SCHEMA IF NOT EXISTS {CAT}.{schema} COMMENT '{comment}'")
spark.sql(f"CREATE VOLUME IF NOT EXISTS {CAT}.bronze.landing COMMENT 'Landing zone for Auto Loader (telemetry, CMMS, geometry, roster)'")

# COMMAND ----------
# MAGIC %md ### Planner ↔ pit assignments (drives the row filter)

# COMMAND ----------
spark.sql(f"""
CREATE TABLE IF NOT EXISTS {CAT}.ops.planner_pit_assignments (
  principal STRING COMMENT 'User or service principal (as returned by current_user())',
  pit_id STRING COMMENT 'Pit the planner is responsible for',
  assigned_at TIMESTAMP)
COMMENT 'Maps maintenance planners to the pits they plan for. Used by ops.pit_row_filter.'
""")
# demo assignment: the deploying user plans Pit Norte when acting as a planner
me = spark.sql("SELECT current_user()").first()[0]
spark.sql(f"""
MERGE INTO {CAT}.ops.planner_pit_assignments t
USING (SELECT '{me}' AS principal, 'PIT_NORTE' AS pit_id) s
ON t.principal = s.principal AND t.pit_id = s.pit_id
WHEN NOT MATCHED THEN INSERT (principal, pit_id, assigned_at) VALUES (s.principal, s.pit_id, current_timestamp())
""")

# COMMAND ----------
# MAGIC %md ### Column mask + row filter functions

# COMMAND ----------
spark.sql(f"""
CREATE OR REPLACE FUNCTION {CAT}.ops.mask_operator_id(operator_id STRING)
RETURNS STRING
COMMENT 'Column mask: pseudonymised operator id visible only to apm_planners and apm_engineers; others see OP-******'
RETURN CASE
  WHEN is_account_group_member('apm_planners') OR is_account_group_member('apm_engineers') THEN operator_id
  ELSE 'OP-******'
END
""")

spark.sql(f"""
CREATE OR REPLACE FUNCTION {CAT}.ops.pit_row_filter(p_pit_id STRING)
RETURNS BOOLEAN
COMMENT 'Row filter: apm_planners only see the pits assigned to them in ops.planner_pit_assignments; engineers, executives and auditors see all pits'
RETURN CASE
  WHEN is_account_group_member('apm_engineers') OR is_account_group_member('apm_executives')
       OR is_account_group_member('apm_auditors') THEN TRUE
  WHEN is_account_group_member('apm_planners') THEN
       p_pit_id IN (SELECT pit_id FROM {CAT}.ops.planner_pit_assignments WHERE principal = current_user())
  ELSE TRUE
END
""")
display(spark.sql(f"SELECT routine_name, comment FROM {CAT}.information_schema.routines WHERE routine_schema = 'ops'"))

# COMMAND ----------
record_evidence(spark, CAT, "uc_bootstrap", {"catalog": CAT, "functions": ["mask_operator_id", "pit_row_filter"]})
