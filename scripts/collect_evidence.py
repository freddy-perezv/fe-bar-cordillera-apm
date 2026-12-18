"""Export text-readable run evidence (evidence/01..15) from the workspace.

Sources: ops.run_evidence (written by every job task), gold/ml/ops tables, Jobs API, Model Serving, pipeline event
log. Every file is scrubbed (emails, internal hostnames, token-like strings) before it is written.

usage: DATABRICKS_CONFIG_PROFILE=fe-bar-personal python scripts/collect_evidence.py [--run-id <job_run_id>]
"""
from __future__ import annotations

import argparse
import base64
import csv
import io
import json
import re
import subprocess
import time
import urllib.parse
from pathlib import Path

from databricks.sdk import WorkspaceClient
from databricks.sdk.service.sql import StatementState

ROOT = Path(__file__).resolve().parents[1]
EV = ROOT / "evidence"
CAT = "fe_bar_cordillera"
w = WorkspaceClient()
ME = w.current_user.me().user_name
WH = next(x.id for x in w.warehouses.list() if x.name == "cordillera-apm-wh")


def scrub(text: str) -> str:
    text = text.replace(ME, "<owner>")
    text = re.sub(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}", "<redacted-email>", text)
    text = re.sub(r"ep-[a-z0-9-]+(-pooler)?\.database\.[a-z0-9.-]+", "<lakebase-host>", text)
    text = re.sub(r"https://[a-z0-9-]+\.[0-9.]+\.azure\.databricksapps\.com", "<app-url>", text)
    text = re.sub(r"abfss://[^\"'\s]+", "<storage-path>", text)
    text = re.sub(r"https?://adb-[0-9]+\.[0-9]+\.azuredatabricks\.net", "<workspace-host>", text)
    text = re.sub(r"\?o=[0-9]{10,}", "", text)
    text = re.sub(r"/home/spark-[0-9a-f-]+", "/home/spark-<id>", text)
    text = re.sub(r"\b(dapi|dose|dkea)[0-9a-f]{20,}\b", "<redacted-token>", text)
    text = re.sub(r"eyJ[A-Za-z0-9_-]{20,}\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+", "<redacted-jwt>", text)
    text = re.sub(r"/Workspace/Users/[^/\s\"']+", "/Workspace/Users/<owner>", text)
    text = re.sub(r"/Users/[^/\s\"']+@[^/\s\"']+", "/Users/<owner>", text)
    return text


def write(name: str, content: str):
    (EV / name).parent.mkdir(parents=True, exist_ok=True)
    (EV / name).write_text(scrub(content))
    print(f"wrote evidence/{name} ({len(content):,} chars)")


def sql(q: str) -> list[dict]:
    r = w.statement_execution.execute_statement(statement=q, warehouse_id=WH, wait_timeout="50s")
    while r.status.state in (StatementState.PENDING, StatementState.RUNNING):
        time.sleep(2)
        r = w.statement_execution.get_statement(r.statement_id)
    if r.status.state != StatementState.SUCCEEDED:
        raise RuntimeError(f"{r.status.state}: {r.status.error.message if r.status.error else ''} :: {q[:120]}")
    cols = [c.name for c in r.manifest.schema.columns]
    rows = [dict(zip(cols, row)) for row in (r.result.data_array or [])]
    chunk = r.result
    while chunk.next_chunk_index:
        chunk = w.statement_execution.get_statement_result_chunk_n(r.statement_id, chunk.next_chunk_index)
        rows += [dict(zip(cols, row)) for row in (chunk.data_array or [])]
    return rows


def timed_sql(q: str) -> tuple[float, int]:
    t0 = time.perf_counter()
    rows = sql(q)
    return (time.perf_counter() - t0) * 1000, len(rows)


def to_csv(rows: list[dict]) -> str:
    if not rows:
        return ""
    buf = io.StringIO()
    wr = csv.DictWriter(buf, fieldnames=list(rows[0].keys()))
    wr.writeheader()
    wr.writerows(rows)
    return buf.getvalue()


def evidence(key: str, run_id: str | None = None) -> dict:
    cond = f"AND job_run_id = '{run_id}'" if run_id else ""
    rows = sql(f"SELECT payload_json FROM {CAT}.ops.run_evidence WHERE evidence_key = '{key}' {cond} ORDER BY recorded_at DESC LIMIT 1")
    if not rows and run_id:
        return evidence(key)
    return json.loads(rows[0]["payload_json"]) if rows else {}


def job_id(name: str) -> int:
    return next(j.job_id for j in w.jobs.list() if j.settings.name == name)


def latest_tasks(run) -> dict:
    lat = {}
    for t in run.tasks or []:
        if t.task_key not in lat or (t.start_time or 0) >= (lat[t.task_key].start_time or 0):
            lat[t.task_key] = t
    return lat


def run_summary(run_id: int) -> str:
    run = w.jobs.get_run(run_id)
    tasks = latest_tasks(run)
    lines = [f"Lakeflow Job: {run.run_name}  (job_id {run.job_id})", f"run_id: {run.run_id}",
             f"state: {run.state.life_cycle_state.value} / {run.state.result_state.value if run.state.result_state else ''}",
             f"started: {time.strftime('%Y-%m-%d %H:%M:%S UTC', time.gmtime(run.start_time / 1000))}",
             f"duration: {((run.end_time or run.start_time) - run.start_time) / 60000:.1f} min",
             f"parameters: {', '.join(f'{p.name}={p.value}' for p in (run.job_parameters or []) if p.name in ('force_retrain', 'regenerate_data', 'catalog'))}",
             "", f"{'task':24} {'result':16} {'duration':>9}  {'attempts':>8}  depends_on"]
    for k, t in sorted(tasks.items(), key=lambda kv: kv[1].start_time or 0):
        dur = ((t.end_time or 0) - (t.start_time or 0)) / 60000 if t.end_time and t.start_time else 0
        res = (t.state.result_state.value if t.state.result_state else t.state.life_cycle_state.value)
        deps = ",".join(d.task_key + (f"[{d.outcome}]" if d.outcome else "") for d in (t.depends_on or []))
        lines.append(f"{k:24} {res:16} {dur:8.1f}m  {t.attempt_number + 1 if t.attempt_number is not None else 1:>8}  {deps}")
        if t.task_key == "retrain_needed":
            lines[-1] += f"   (condition outcome: {t.state.result_state.value if t.state.result_state else ''})"
    return "\n".join(lines)


# ------------------------------------------------------------------------------------------------------------------
def notebook_to_ipynb(html: str) -> dict | None:
    m = re.search(r"__DATABRICKS_NOTEBOOK_MODEL = '([^']+)'", html)
    if not m:
        return None
    model = json.loads(urllib.parse.unquote(base64.b64decode(m.group(1)).decode()))
    cells = []
    for c in sorted(model.get("commands", []), key=lambda x: x.get("position", 0)):
        src = c.get("command", "")
        if src.startswith("%md"):
            cells.append({"cell_type": "markdown", "metadata": {}, "source": src[3:].strip()})
            continue
        outputs = []
        res = c.get("results") or {}
        data = res.get("data")
        if res.get("type") == "table" and isinstance(data, list):
            schema = [s.get("name") for s in res.get("schema", [])]
            text = "\t".join(schema) + "\n" + "\n".join("\t".join(str(v) for v in row) for row in data[:30])
            outputs.append({"output_type": "stream", "name": "stdout", "text": text})
        elif isinstance(data, str) and data.strip():
            outputs.append({"output_type": "stream", "name": "stdout", "text": re.sub(r"<[^>]+>", "", data)[:20000]})
        elif isinstance(data, list):
            txt = "\n".join(str(d.get("data", d)) if isinstance(d, dict) else str(d) for d in data)
            if txt.strip():
                outputs.append({"output_type": "stream", "name": "stdout", "text": re.sub(r"<[^>]+>", "", txt)[:20000]})
        if c.get("errorSummary") or c.get("error"):
            outputs.append({"output_type": "stream", "name": "stderr", "text": str(c.get("errorSummary") or c.get("error"))[:4000]})
        cells.append({"cell_type": "code", "metadata": {}, "execution_count": None, "source": src, "outputs": outputs})
    return {"nbformat": 4, "nbformat_minor": 5, "cells": cells,
            "metadata": {"kernelspec": {"name": "python3", "display_name": "Python 3"},
                         "source": "exported from a job_apm_end_to_end task run (outputs as rendered by Databricks)"}}


def export_notebooks(run_id: int):
    keep = {"quality_gate", "train_failure_model", "register_and_promote", "batch_score", "sync_to_lakebase",
            "rag_eval", "genie_benchmark", "refresh_metric_views"}
    tasks = latest_tasks(w.jobs.get_run(run_id))
    for k, t in tasks.items():
        if k not in keep or not t.run_id:
            continue
        try:
            ex = w.jobs.export_run(t.run_id)
            nb = notebook_to_ipynb(ex.views[0].content) if ex.views else None
            if nb:
                write(f"15_notebook_outputs/{k}.ipynb", json.dumps(nb, indent=1, default=str))
        except Exception as e:
            print("export failed", k, str(e)[:120])


# ------------------------------------------------------------------------------------------------------------------
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--run-id", type=int)
    a = ap.parse_args()
    EV.mkdir(exist_ok=True)
    e2e = job_id("job_apm_end_to_end")
    run_id = a.run_id or next(r.run_id for r in w.jobs.list_runs(job_id=e2e, completed_only=True, limit=1))
    rid = str(run_id)

    # 01 / 02 bundle
    for name, cmd in [("01_bundle_validate.log", ["databricks", "bundle", "validate", "--strict"]),
                      ("02_bundle_deploy.log", ["databricks", "bundle", "deploy"])]:
        p = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True)
        out = "\n".join(l for l in (p.stdout + p.stderr).splitlines() if not l.startswith("Uploading"))
        write(name, f"$ {' '.join(cmd)}\n{out}\nexit code: {p.returncode}\n")

    # 03 job run summary (+ child governance job)
    gov_runs = list(w.jobs.list_runs(job_id=job_id("job_apm_governance"), completed_only=True, limit=1))
    txt = run_summary(run_id)
    if gov_runs:
        txt += "\n\n--- child job (monitor_refresh -> job_apm_governance) ---\n" + run_summary(gov_runs[0].run_id)
    write("03_job_run_summary.txt", txt + "\n")

    # 04 expectations
    write("04_pipeline_expectations_summary.csv", to_csv(sql(
        f"SELECT dataset, expectation, passed_records, failed_records, failure_rate, measured_at FROM {CAT}.ops.dq_expectation_results ORDER BY dataset, expectation")))

    # 05 data quality profile
    mon = evidence("monitor_refresh")
    qg = evidence("quality_gate", rid)
    quarantine = sql(f"""SELECT rule, count(*) AS rows FROM (SELECT explode(failed_rules) AS rule FROM {CAT}.silver.telemetry_quarantine)
                         GROUP BY rule ORDER BY rows DESC""")
    profile_tables = sql(f"SELECT table_name FROM {CAT}.information_schema.tables WHERE table_schema = 'ops' AND table_name LIKE '%profile_metrics'")
    prof = {}
    for t in profile_tables:
        try:
            prof[t["table_name"]] = sql(f"""SELECT column_name, count, num_nulls, avg, min, max, percent_null
                FROM {CAT}.ops.{t['table_name']} WHERE column_name IN ('engine_coolant_temp_c','hydraulic_pressure_bar','risk_score','physical_availability',':table')
                ORDER BY window.start DESC LIMIT 12""")
        except Exception as e:
            prof[t["table_name"]] = f"not available: {str(e)[:120]}"
    write("05_data_quality_profile.json", json.dumps({
        "quality_gate_checks": qg.get("checks"), "quarantine_by_rule": quarantine, "lakehouse_monitors": mon.get("lakehouse_monitors"),
        "anomaly_detection": mon.get("anomaly_detection"), "sla_checks": mon.get("sla_checks"),
        "psi_monthly_risk_score": mon.get("psi_monthly"), "monitor_profile_metrics_sample": prof}, indent=2, default=str))

    # 06 lineage
    write("06_lineage_gold_fleet_availability.json", json.dumps(evidence("lineage_export"), indent=2, default=str))

    # 07 model metrics (+ live serving sample)
    tr, rp = evidence("train_failure_model", rid), evidence("register_and_promote", rid)
    summ = sql(f"SELECT * FROM {CAT}.gold.model_performance_summary")
    feats = sql(f"""SELECT * EXCEPT (label, hours_to_failure, next_failure_mode, split, obs_count_24h, truck_id, hour_ts)
                    FROM {CAT}.ml.truck_features_hourly WHERE truck_id = (SELECT truck_id FROM {CAT}.gold.failure_risk_scores
                    WHERE is_latest ORDER BY risk_score DESC LIMIT 1) ORDER BY hour_ts DESC LIMIT 1""")
    serving = {}
    try:
        rec = {k: (None if v is None else float(v)) for k, v in feats[0].items()}
        t0 = time.perf_counter()
        resp = w.serving_endpoints.query(name="apm-failure-risk", dataframe_records=[rec])
        serving = {"endpoint": "apm-failure-risk", "latency_ms": round((time.perf_counter() - t0) * 1000),
                   "request": {"dataframe_records": [{k: rec[k] for k in list(rec)[:8]}], "note": f"{len(rec)} features sent; first 8 shown"},
                   "response": resp.as_dict().get("predictions")}
        ep = w.serving_endpoints.get("apm-failure-risk")
        serving["served_entities"] = [{"entity": s.entity_name, "version": s.entity_version, "scale_to_zero": s.scale_to_zero_enabled}
                                      for s in ep.config.served_entities]
        serving["state"] = str(ep.state.ready)
    except Exception as e:
        serving = {"error": str(e)[:300]}
    write("07_model_metrics.json", json.dumps({"training_run": tr, "champion_challenger_decision": rp,
                                               "champion_summary_current_test_window": summ, "serving_sample": serving}, indent=2, default=str))

    # 08 batch scoring sample with SHAP drivers
    write("08_model_batch_scoring_sample.csv", to_csv(sql(f"""
        SELECT s.priority_rank, s.truck_id, s.pit_id, s.score_date, round(s.risk_score, 4) AS risk_score, s.risk_band,
               s.likely_failure_mode, s.usd_avoided_if_actioned, s.recommended_action, s.model_version,
               max(CASE WHEN d.driver_rank = 1 THEN d.explanation END) AS driver_1,
               max(CASE WHEN d.driver_rank = 1 THEN round(d.shap_value, 3) END) AS driver_1_shap,
               max(CASE WHEN d.driver_rank = 2 THEN d.explanation END) AS driver_2,
               max(CASE WHEN d.driver_rank = 2 THEN round(d.shap_value, 3) END) AS driver_2_shap,
               max(CASE WHEN d.driver_rank = 3 THEN d.explanation END) AS driver_3,
               max(CASE WHEN d.driver_rank = 3 THEN round(d.shap_value, 3) END) AS driver_3_shap
        FROM {CAT}.gold.failure_risk_scores s JOIN {CAT}.gold.failure_risk_drivers d
          ON s.truck_id = d.truck_id AND s.score_date = d.score_date
        WHERE s.is_latest GROUP BY ALL ORDER BY s.priority_rank LIMIT 50""")))

    # 09 RAG eval
    rag = sql(f"""SELECT id, category, answerable, question, expected_sources, cited_files, citations, not_found,
                  retrieval_groundedness, relevance_to_query, correctness, citation_accuracy, not_found_behavior, pass,
                  substr(answer, 1, 600) AS answer_excerpt, substr(correctness_rationale, 1, 300) AS correctness_rationale
                  FROM {CAT}.ml.rag_eval_results ORDER BY id""")
    write("09_rag_eval_results.csv", to_csv(rag))
    re_ev = evidence("rag_eval", rid)
    lines = ["# Maintenance Copilot — MLflow GenAI evaluation summary and error analysis", "",
             f"MLflow run: {re_ev.get('mlflow_run_id')}", "", "## Aggregate scores", "",
             "| metric | value |", "|---|---|"]
    lines += [f"| {k} | {v} |" for k, v in (re_ev.get("summary") or {}).items()]
    lines += ["", "## Failed questions (any scorer < 0.5)", ""]
    for f in re_ev.get("failures", []):
        lines.append(f"- **{f.get('id')}** ({f.get('category')}): {f.get('question')}")
        for k in ("retrieval_groundedness", "relevance_to_query", "correctness", "citation_accuracy"):
            if f.get(f"{k}_rationale"):
                lines.append(f"  - {k} = {f.get(k)} — {str(f.get(f'{k}_rationale'))[:240]}")
    write("09b_rag_error_analysis.md", "\n".join(lines) + "\n")

    # 10 Genie benchmark
    write("10_genie_benchmark.csv", to_csv(sql(f"""SELECT id, persona, question, generated_sql, expected_sql, result_match, pass_fail,
                                                   latency_ms, detail FROM {CAT}.ml.genie_benchmark_results ORDER BY id""")))

    # 11 Lakebase
    lb = evidence("sync_to_lakebase", rid)
    lines = ["# Lakebase sync check (database cordillera_ops, schema ops)", "",
             f"{'table':26} {'UC gold rows':>13} {'Lakebase rows':>14}  match  sync state"]
    for c in lb.get("row_counts", []):
        lines.append(f"{c['table']:26} {c['uc_gold_rows']:>13} {str(c['lakebase_rows']):>14}  {str(c['match']):5}  {c['sync_state']}")
    lines += ["", "Write-back round-trip test (ops.maintenance_actions):", json.dumps(lb.get("writeback_test"), indent=2),
              "", "App service-principal grants:", json.dumps(lb.get("grants"), indent=2),
              "", "Write-back tables landed to Delta (ops.*_history):", json.dumps(lb.get("landed_to_delta"), indent=2)]
    write("11_lakebase_sync_check.txt", "\n".join(lines) + "\n")

    # 13 governance cost
    write("13_governance_cost_report.csv", to_csv(sql(f"SELECT category, dbus, usd_list, share_of_total, method FROM {CAT}.ops.governance_cost_report")))

    # 14 key SQL timings (appended to the app perf file if present)
    qs = {
        "metric view: availability by pit": f"SELECT `Pit`, MEASURE(`Physical Availability`) FROM {CAT}.gold.apm_fleet_availability GROUP BY ALL",
        "metric view: monthly downtime cost": f"SELECT `Month`, `Pit`, MEASURE(`Unplanned Downtime Cost USD`) FROM {CAT}.gold.apm_downtime_cost GROUP BY ALL",
        "prescriptive ranking (latest day)": f"SELECT * FROM {CAT}.gold.failure_risk_scores WHERE is_latest ORDER BY priority_rank LIMIT 20",
        "truck telemetry 7 d (silver, clustered)": f"SELECT * FROM {CAT}.silver.telemetry_clean WHERE truck_id = 'T028' AND event_date >= DATE'2026-12-08'",
        "fleet availability daily full scan": f"SELECT pit_id, avg(physical_availability) FROM {CAT}.gold.fleet_availability_daily GROUP BY pit_id",
    }
    lines = ["", "# Key SQL timings on the serverless 2X-Small warehouse (Statement Execution API, warm, best of 3)", "",
             f"{'query':45} {'ms':>8} {'rows':>7}"]
    for name, q in qs.items():
        best = min(timed_sql(q) for _ in range(3))
        lines.append(f"{name:45} {best[0]:8.0f} {best[1]:7}")
    perf = EV / "14_query_performance.txt"
    prev = perf.read_text().split("\n# Key SQL timings")[0] if perf.exists() else ""
    write("14_query_performance.txt", prev.rstrip() + "\n" + "\n".join(lines) + "\n")

    # 15 notebooks
    export_notebooks(run_id)
    print("done; run", run_id)


if __name__ == "__main__":
    main()
