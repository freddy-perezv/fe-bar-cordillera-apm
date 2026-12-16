# Databricks notebook source
# MAGIC %md
# MAGIC # 12 · Maintenance Copilot evaluation (MLflow GenAI Evaluation)
# MAGIC 36 questions (30 answerable across all 9 manuals + 6 deliberately out-of-scope).
# MAGIC Scorers: **groundedness** (RetrievalGroundedness), **relevance** (RelevanceToQuery), **correctness**
# MAGIC (Correctness vs expected answer), **citation_accuracy** and **not_found_behavior** (custom, deterministic).

# COMMAND ----------
# MAGIC %pip install -q "mlflow[databricks]>=3.4" "databricks-sdk>=0.81"
# MAGIC %restart_python

# COMMAND ----------
import os, sys, json
ROOT = os.path.abspath(os.path.join(os.getcwd(), "..", ".."))
sys.path.insert(0, ROOT)
import mlflow, pandas as pd
from mlflow.entities import Feedback
from mlflow.genai.scorers import Correctness, RelevanceToQuery, RetrievalGroundedness, scorer
from databricks.sdk import WorkspaceClient
from src.jobs._common import param, record_evidence
from src.rag.copilot import Copilot, citation_accuracy as cit_acc

CAT = param(dbutils, "catalog", "fe_bar_cordillera")
LLM = param(dbutils, "llm_endpoint", "databricks-claude-sonnet-5-5")
RUN_ID = param(dbutils, "job_run_id", "")
INDEX = f"{CAT}.gold.maintenance_knowledge_index"
USER = spark.sql("SELECT current_user()").first()[0]
mlflow.set_experiment(f"/Users/{USER}/cordillera_apm_maintenance_copilot")
cop = Copilot(WorkspaceClient(), INDEX, LLM)

rows = [json.loads(l) for l in open(os.path.join(ROOT, "src", "rag", "eval_set.jsonl")) if l.strip()]
data = [{"inputs": {"question": r["question"]},
         "expectations": {"expected_response": r["expected_answer"], "expected_sources": r["expected_sources"],
                          "answerable": r["answerable"], "id": r["id"], "category": r["category"]}} for r in rows]
print(len(data), "questions")

# COMMAND ----------
@scorer
def citation_accuracy(outputs, expectations) -> Feedback:
    r = cit_acc(outputs.get("cited_files", []), expectations["expected_sources"], outputs.get("not_found", False),
                expectations["answerable"])
    return Feedback(value=r["value"], rationale=r["rationale"])

@scorer
def not_found_behavior(outputs, expectations) -> Feedback:
    nf, ans = outputs.get("not_found", False), expectations["answerable"]
    ok = (nf and not ans) or (not nf and ans)
    why = {(True, False): "correctly said not found", (False, True): "answered (expected)",
           (True, True): "said not found but the manuals cover it (false refusal)",
           (False, False): "answered an out-of-scope question (hallucination risk)"}[(nf, ans)]
    return Feedback(value=ok, rationale=why)

def predict_fn(question: str) -> dict:
    return cop.answer(question)

with mlflow.start_run(run_name="copilot_eval") as run:
    mlflow.log_params({"llm_endpoint": LLM, "index": INDEX, "k": cop.k, "n_questions": len(data)})
    res = mlflow.genai.evaluate(data=data, predict_fn=predict_fn,
                                scorers=[RetrievalGroundedness(), RelevanceToQuery(), Correctness(),
                                         citation_accuracy, not_found_behavior])
print(res.metrics)

# COMMAND ----------
# MAGIC %md ## Per-question results + error analysis

# COMMAND ----------
traces = mlflow.search_traces(run_id=res.run_id)

def val(x):
    if isinstance(x, str):
        return {"yes": 1.0, "no": 0.0}.get(x.lower(), x)
    if isinstance(x, bool):
        return float(x)
    return x

out = []
for _, t in traces.iterrows():
    req = t["request"] if isinstance(t["request"], dict) else json.loads(t["request"])
    resp = t["response"] if isinstance(t["response"], dict) else json.loads(t["response"] or "{}")
    q = req.get("question") or req.get("inputs", {}).get("question")
    exp = next(d["expectations"] for d in data if d["inputs"]["question"] == q)
    rec = {"id": exp["id"], "category": exp["category"], "question": q, "answerable": exp["answerable"],
           "expected_answer": exp["expected_response"], "expected_sources": ";".join(exp["expected_sources"]),
           "answer": (resp.get("answer") or "")[:1500], "not_found": resp.get("not_found"),
           "citations": ";".join(resp.get("citations", [])), "cited_files": ";".join(resp.get("cited_files", []))}
    for a in (t.get("assessments") or []):
        name = getattr(a, "name", None) or a.get("assessment_name") or a.get("name")
        fb = getattr(a, "feedback", None) or a.get("feedback") or {}
        v = getattr(fb, "value", None) if not isinstance(fb, dict) else fb.get("value")
        r = getattr(a, "rationale", None) or (a.get("rationale") if isinstance(a, dict) else None)
        if name in ("expected_response", "expected_sources", "answerable", "id", "category"):
            continue
        rec[f"{name}"] = val(v)
        rec[f"{name}_rationale"] = (r or "")[:400]
    out.append(rec)
ev = pd.DataFrame(out).sort_values("id")
score_cols = [c for c in ["retrieval_groundedness", "relevance_to_query", "correctness", "citation_accuracy", "not_found_behavior"] if c in ev]
for c in score_cols:
    ev[c] = pd.to_numeric(ev[c], errors="coerce")
ev["pass"] = (ev[score_cols].fillna(0) >= 0.5).all(axis=1)
spark.createDataFrame(ev.astype({c: "string" for c in ev.columns if ev[c].dtype == object})) \
     .write.mode("overwrite").option("overwriteSchema", "true").saveAsTable(f"{CAT}.ml.rag_eval_results")
summary = {c: round(float(ev[c].mean()), 3) for c in score_cols}
summary.update({"pass_rate": round(float(ev["pass"].mean()), 3), "n": len(ev),
                "answerable_pass_rate": round(float(ev.loc[ev.answerable, "pass"].mean()), 3),
                "out_of_scope_correctly_declined": int((ev.loc[~ev.answerable, "not_found"] == True).sum())})
fails = ev[~ev["pass"]][["id", "category", "question"] + score_cols + [f"{c}_rationale" for c in score_cols if f"{c}_rationale" in ev]]
print(json.dumps(summary, indent=2))
display(fails)
record_evidence(spark, CAT, "rag_eval", {"mlflow_run_id": res.run_id, "summary": summary, "mlflow_metrics": res.metrics,
                                        "failures": fails.astype(str).to_dict("records")}, RUN_ID)
