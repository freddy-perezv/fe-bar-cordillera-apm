# Databricks notebook source
# MAGIC %md
# MAGIC # 13 · Genie Agent benchmark (20 questions, expected SQL, result match, latency)
# MAGIC Asks the **Cordillera APM Genie Agent** each benchmark question through the Conversation API, executes the
# MAGIC SQL Genie generated and the expected SQL, and compares result sets (order-insensitive, column-name-insensitive,
# MAGIC numeric tolerance 0.5 %). Output → `ml.genie_benchmark_results` and `evidence/10_genie_benchmark.csv`.

# COMMAND ----------
# MAGIC %pip install -q "databricks-sdk>=0.81"
# MAGIC %restart_python

# COMMAND ----------
import os, sys, json, time, math, yaml, datetime as dt
ROOT = os.path.abspath(os.path.join(os.getcwd(), "..", ".."))
sys.path.insert(0, ROOT)
import pandas as pd
from databricks.sdk import WorkspaceClient
from src.jobs._common import param, record_evidence

CAT = param(dbutils, "catalog", "fe_bar_cordillera")
RUN_ID = param(dbutils, "job_run_id", "")
TITLE = "Cordillera APM Genie Agent"
w = WorkspaceClient()
H = {"Accept": "application/json", "Content-Type": "application/json"}
bench = yaml.safe_load(open(os.path.join(ROOT, "src", "genie", "benchmark.yml")))["questions"]

spaces = w.api_client.do("GET", "/api/2.0/genie/spaces", headers=H).get("spaces", [])
space_id = next(s["space_id"] for s in spaces if s.get("title") == TITLE)
print("space", space_id)

# COMMAND ----------
def ask(question: str, timeout_s: int = 180):
    t0 = time.time()
    m = w.api_client.do("POST", f"/api/2.0/genie/spaces/{space_id}/start-conversation", body={"content": question}, headers=H)
    cid, mid = m["conversation_id"], m["message_id"]
    while time.time() - t0 < timeout_s:
        msg = w.api_client.do("GET", f"/api/2.0/genie/spaces/{space_id}/conversations/{cid}/messages/{mid}", headers=H)
        if msg.get("status") in ("COMPLETED", "FAILED", "CANCELLED", "QUERY_RESULT_EXPIRED"):
            break
        time.sleep(2)
    latency = int((time.time() - t0) * 1000)
    sql, text = None, None
    for a in msg.get("attachments", []) or []:
        if a.get("query"):
            sql = a["query"].get("query")
        if a.get("text"):
            text = a["text"].get("content")
    return {"status": msg.get("status"), "sql": sql, "text": text, "latency_ms": latency, "conversation_id": cid}

from src.genie.compare import results_match  # tested in tests/test_genie_compare.py

# COMMAND ----------
out = []
for b in bench:
    r = ask(b["question"])
    exp = spark.sql(b["sql"]).toPandas()
    match, why = False, r["status"]
    if r["sql"]:
        try:
            got = spark.sql(r["sql"]).toPandas()
            match, why = results_match(exp, got)
        except Exception as e:
            why = f"genie sql failed: {str(e)[:150]}"
    out.append({"id": b["id"], "persona": b["persona"], "question": b["question"], "expected_sql": b["sql"],
                "generated_sql": r["sql"], "result_match": match, "pass_fail": "PASS" if match else "FAIL",
                "detail": why, "latency_ms": r["latency_ms"], "genie_status": r["status"]})
    print(b["id"], "PASS" if match else "FAIL", r["latency_ms"], "ms", why[:80])
res = pd.DataFrame(out)
spark.createDataFrame(res.astype(str)).write.mode("overwrite").option("overwriteSchema", "true").saveAsTable(f"{CAT}.ml.genie_benchmark_results")
summary = {"space_id": space_id, "questions": len(res), "passed": int(res["result_match"].sum()),
           "accuracy": round(float(res["result_match"].mean()), 3), "p50_latency_ms": int(res["latency_ms"].median()),
           "p95_latency_ms": int(res["latency_ms"].quantile(0.95))}
print(summary)
record_evidence(spark, CAT, "genie_benchmark", {"summary": summary, "results": res.astype(str).to_dict("records")}, RUN_ID)
