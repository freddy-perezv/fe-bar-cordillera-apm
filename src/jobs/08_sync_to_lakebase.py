# Databricks notebook source
# MAGIC %md
# MAGIC # 08 · Lakebase: synced gold tables + operational write-back
# MAGIC 1. Sync `gold.truck_health_snapshot`, `gold.failure_risk_scores`, `gold.failure_risk_drivers` into Lakebase
# MAGIC    Postgres (`cordillera_ops` database, schema `ops`) as **synced tables** (created idempotently, refreshed each run).
# MAGIC 2. Ensure the operational write-back tables exist: `ops.maintenance_actions`, `ops.scenarios`, `ops.alert_acknowledgements`.
# MAGIC 3. Grant the App service principal least-privilege access.
# MAGIC 4. Row-count check (UC vs Postgres) + a write-back round-trip test.
# MAGIC 5. Land the write-back tables back in Delta (`ops.*_history`) so decisions are auditable and analysable in the lakehouse.

# COMMAND ----------
# MAGIC %pip install -q "databricks-sdk>=0.81" "psycopg[binary]>=3.2"
# MAGIC %restart_python

# COMMAND ----------
import os, sys, json, time, datetime as dt
ROOT = os.path.abspath(os.path.join(os.getcwd(), "..", ".."))
sys.path.insert(0, ROOT)
import psycopg
from databricks.sdk import WorkspaceClient
from src.jobs._common import param, record_evidence

CAT = param(dbutils, "catalog", "fe_bar_cordillera")
PROJECT = param(dbutils, "lakebase_project", "cordillera-ops")
PGDB = param(dbutils, "lakebase_database", "cordillera_ops")
APP = param(dbutils, "app_name", "cordillera-apm-control-tower")
RUN_ID = param(dbutils, "job_run_id", "")
BRANCH = f"projects/{PROJECT}/branches/production"
w = WorkspaceClient()
api = w.api_client
H = {"Accept": "application/json", "Content-Type": "application/json"}

SYNCS = [  # (source gold table, primary key)
    ("truck_health_snapshot", ["truck_id"]),
    ("failure_risk_scores", ["truck_id", "score_date"]),
    ("failure_risk_drivers", ["truck_id", "score_date", "driver_rank"]),
]

# COMMAND ----------
# MAGIC %md ## 1 · Synced tables (SNAPSHOT policy: gold tables are rebuilt each run, small, >10 % change)

# COMMAND ----------
def get_synced(name):
    try:
        return api.do("GET", f"/api/2.0/postgres/synced_tables/{name}", headers=H)
    except Exception as e:
        if "NOT_FOUND" in str(e) or "does not exist" in str(e).lower():
            return None
        raise

sync_actions = {}
for table, pk in SYNCS:
    uc_name = f"{CAT}.ops.{table}"
    st = get_synced(uc_name)
    if st is None:
        api.do("POST", "/api/2.0/postgres/synced_tables", query={"synced_table_id": uc_name}, headers=H, body={
            "spec": {"source_table_full_name": f"{CAT}.gold.{table}", "primary_key_columns": pk,
                     "scheduling_policy": "SNAPSHOT", "branch": BRANCH, "postgres_database": PGDB,
                     "create_database_objects_if_missing": True}})
        sync_actions[table] = "created"
    else:
        pid = st.get("status", {}).get("pipeline_id")
        state = st.get("status", {}).get("detailed_state", "")
        if pid and "PROVISIONING" not in state:
            try:
                w.pipelines.start_update(pipeline_id=pid, full_refresh=False)
                sync_actions[table] = f"refresh started (pipeline {pid})"
            except Exception as e:
                sync_actions[table] = f"refresh skipped: {str(e)[:120]}"
        else:
            sync_actions[table] = f"provisioning ({state})"
print(json.dumps(sync_actions, indent=2))

# wait for all syncs to settle (snapshot of ~11k rows takes a few minutes incl. pipeline start)
deadline = time.time() + 40 * 60
states = {}
time.sleep(60)
while time.time() < deadline:
    states = {t: (get_synced(f"{CAT}.ops.{t}") or {}).get("status", {}) for t, _ in SYNCS}
    det = {t: s.get("detailed_state", "?") for t, s in states.items()}
    print(dt.datetime.utcnow().strftime("%H:%M:%S"), det)
    if all(("ONLINE" in d and "UPDATING" not in d and "PIPELINE" not in d) or d.endswith("FAILED") for d in det.values()):
        break
    time.sleep(30)

# COMMAND ----------
# MAGIC %md ## 2 · Connect (OAuth token, no passwords) and create write-back tables

# COMMAND ----------
ep = api.do("GET", f"/api/2.0/postgres/{BRANCH}/endpoints/primary", headers=H)
host = ep["status"]["hosts"]["host"]
cred = api.do("POST", "/api/2.0/postgres/credentials", headers=H, body={"endpoint": f"{BRANCH}/endpoints/primary"})
me = w.current_user.me().user_name
conn = psycopg.connect(host=host, dbname=PGDB, user=me, password=cred["token"], sslmode="require", autocommit=True)
cur = conn.cursor()

DDL = """
CREATE SCHEMA IF NOT EXISTS ops;
CREATE TABLE IF NOT EXISTS ops.maintenance_actions (
  action_id BIGSERIAL PRIMARY KEY,
  truck_id TEXT NOT NULL,
  score_date DATE,
  decision TEXT NOT NULL CHECK (decision IN ('approve', 'reschedule', 'defer')),
  reason_code TEXT NOT NULL,
  comment TEXT,
  scheduled_for TIMESTAMPTZ,
  risk_score DOUBLE PRECISION,
  usd_avoided_estimate DOUBLE PRECISION,
  model_version TEXT,
  decided_by TEXT NOT NULL,
  decided_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  source TEXT NOT NULL DEFAULT 'control_tower',
  is_test BOOLEAN NOT NULL DEFAULT false);
CREATE INDEX IF NOT EXISTS ix_actions_truck ON ops.maintenance_actions (truck_id, decided_at DESC);
CREATE TABLE IF NOT EXISTS ops.scenarios (
  scenario_id BIGSERIAL PRIMARY KEY,
  name TEXT NOT NULL,
  pm_interval_days DOUBLE PRECISION,
  availability_target DOUBLE PRECISION,
  alert_threshold DOUBLE PRECISION,
  inputs JSONB NOT NULL,
  results JSONB NOT NULL,
  expected_failures_avoided DOUBLE PRECISION,
  usd_impact DOUBLE PRECISION,
  created_by TEXT NOT NULL,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  is_test BOOLEAN NOT NULL DEFAULT false);
CREATE TABLE IF NOT EXISTS ops.alert_acknowledgements (
  ack_id BIGSERIAL PRIMARY KEY,
  truck_id TEXT NOT NULL,
  score_date DATE,
  risk_band TEXT,
  note TEXT,
  acknowledged_by TEXT NOT NULL,
  acknowledged_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  is_test BOOLEAN NOT NULL DEFAULT false);
"""
cur.execute(DDL)

# COMMAND ----------
# MAGIC %md ## 3 · Least-privilege grants for the App service principal

# COMMAND ----------
grants = {}
try:
    sp_id = w.apps.get(APP).service_principal_client_id
    cur.execute("SELECT 1 FROM pg_roles WHERE rolname = %s", (sp_id,))
    if cur.fetchone():
        for stmt in [
            f'GRANT USAGE ON SCHEMA ops TO "{sp_id}"',
            f'GRANT SELECT ON ops.truck_health_snapshot, ops.failure_risk_scores, ops.failure_risk_drivers TO "{sp_id}"',
            f'GRANT SELECT, INSERT, UPDATE ON ops.maintenance_actions, ops.scenarios, ops.alert_acknowledgements TO "{sp_id}"',
            f'GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA ops TO "{sp_id}"',
        ]:
            try:
                cur.execute(stmt); grants[stmt.split(" TO ")[0]] = "ok"
            except Exception as e:
                grants[stmt.split(" TO ")[0]] = f"error: {str(e)[:120]}"
    else:
        grants["status"] = "app SP role not yet present in Postgres (created when the app's postgres resource is bound)"
except Exception as e:
    grants["status"] = f"app not deployed yet: {str(e)[:120]}"
print(json.dumps(grants, indent=2))

# COMMAND ----------
# MAGIC %md ## 4 · Row-count check + write-back round-trip test

# COMMAND ----------
counts = []
for table, _ in SYNCS:
    uc = spark.table(f"{CAT}.gold.{table}").count()
    try:
        cur.execute(f"SELECT count(*) FROM ops.{table}")
        pg = cur.fetchone()[0]
    except Exception as e:
        pg = None
    counts.append({"table": table, "uc_gold_rows": uc, "lakebase_rows": pg, "match": uc == pg,
                   "sync_state": states.get(table, {}).get("detailed_state")})
print(json.dumps(counts, indent=2))

t0 = time.time()
cur.execute("""INSERT INTO ops.maintenance_actions (truck_id, score_date, decision, reason_code, comment, decided_by, source, is_test)
               VALUES ('T001', CURRENT_DATE, 'reschedule', 'WRITEBACK_TEST', 'automated round-trip test from job_apm_end_to_end',
                       %s, 'job_test', true) RETURNING action_id, decided_at""", (me,))
action_id, decided_at = cur.fetchone()
cur.execute("SELECT decision, reason_code FROM ops.maintenance_actions WHERE action_id = %s", (action_id,))
read_back = cur.fetchone()
writeback = {"inserted_action_id": action_id, "read_back": list(read_back), "round_trip_ms": round((time.time() - t0) * 1000, 1),
             "pass": read_back == ("reschedule", "WRITEBACK_TEST")}
print(writeback)

# COMMAND ----------
# MAGIC %md ## 5 · Land write-back tables in Delta for audit / analytics

# COMMAND ----------
import pandas as pd
landed = {}
for t in ["maintenance_actions", "scenarios", "alert_acknowledgements"]:
    cur.execute(f"SELECT * FROM ops.{t}")
    cols = [d.name for d in cur.description]
    df = pd.DataFrame(cur.fetchall(), columns=cols)
    for c in df.columns:
        if df[c].dtype == object:
            df[c] = df[c].map(lambda v: json.dumps(v) if isinstance(v, (dict, list)) else (None if v is None else str(v)))
    if len(df):
        spark.createDataFrame(df).write.mode("overwrite").option("overwriteSchema", "true").saveAsTable(f"{CAT}.ops.{t}_history")
    landed[t] = len(df)
conn.close()
print(landed)

record_evidence(spark, CAT, "sync_to_lakebase", {"project": PROJECT, "database": PGDB, "sync_actions": sync_actions,
                                                "row_counts": counts, "writeback_test": writeback, "grants": grants,
                                                "landed_to_delta": landed,
                                                "sync_status": {t: {k: v for k, v in s.items() if k in ("detailed_state", "message", "last_sync_time")} for t, s in states.items()}}, RUN_ID)
assert writeback["pass"], "write-back round trip failed"
