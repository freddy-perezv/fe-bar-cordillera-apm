"""End-to-end smoke + performance test of the deployed Control Tower App.

Authenticates with the caller's Databricks OAuth credentials (never printed or stored), exercises every API the
pages use (analytics SQL, Lakebase reads, write-back, What-if, Copilot, real-time scoring, Genie), and measures
warm-cache latency. Writes evidence/12_app_smoke_test.txt and evidence/14_query_performance.txt.

usage: DATABRICKS_CONFIG_PROFILE=fe-bar-personal python scripts/app_smoke_test.py [--app cordillera-apm-control-tower]
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import statistics
import time
from pathlib import Path

import requests
from databricks.sdk import WorkspaceClient

ROOT = Path(__file__).resolve().parents[1]
QUERIES = ["kpi_fleet_30d", "kpi_cost_reliability", "kpi_pm_and_risk", "availability_trend", "risk_ranking",
           "pit_geometry", "truck_positions", "truck_telemetry", "truck_work_orders", "truck_features_latest",
           "dq_expectations", "data_health_checks", "psi_drift", "lineage_edges", "governance_cost",
           "model_summary", "whatif_baseline"]
def S(v):  # AppKit typed SQL parameter marker (what sql.string() sends from the browser)
    return {"__sql_type": "STRING", "value": v}


PARAMS = {"risk_ranking": {"pit": S("ALL")}, "truck_telemetry": {"truck_id": S("T028")},
          "truck_work_orders": {"truck_id": S("T028")}, "truck_features_latest": {"truck_id": S("T028")}}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--app", default="cordillera-apm-control-tower")
    ap.add_argument("--repeats", type=int, default=10)
    a = ap.parse_args()
    w = WorkspaceClient()
    url = w.apps.get(a.app).url.rstrip("/")
    s = requests.Session()
    s.headers.update(w.config.authenticate())          # OAuth bearer from the CLI profile (not logged)
    lines, perf, results = [], {}, []

    def call(method, path, body=None, stream=False, timeout=120):
        t0 = time.perf_counter()
        r = s.request(method, url + path, json=body, timeout=timeout, stream=stream)
        content = b"".join(r.iter_content(8192)) if stream else r.content
        ms = (time.perf_counter() - t0) * 1000
        return r.status_code, ms, content

    def check(name, method, path, body=None, stream=False, expect=200, show=None):
        code, ms, content = call(method, path, body, stream)
        ok = code == expect
        txt = content.decode(errors="replace")
        if stream and "event: error" in txt:
            ok = False
        snippet = show(txt) if (show and ok) else txt[:160].replace("\n", " ")
        results.append({"check": name, "method": method, "path": path, "status": code, "latency_ms": round(ms), "pass": ok})
        lines.append(f"{'PASS' if ok else 'FAIL'}  {method:4} {path:48} HTTP {code}  {ms:7.0f} ms  {snippet}")
        return txt

    lines.append(f"# App smoke test - {dt.datetime.now(dt.timezone.utc):%Y-%m-%d %H:%M UTC}")
    lines.append(f"# app: {a.app}  (URL withheld from evidence; auth: caller OAuth, token not logged)\n")
    check("health", "GET", "/health")
    check("spa_index", "GET", "/", show=lambda t: f"{len(t)} bytes html")
    for q in QUERIES:
        check(f"analytics:{q}", "POST", f"/api/analytics/query/{q}", {"parameters": PARAMS.get(q, {})}, stream=True,
              show=lambda t: f"{t.count('data:')} SSE events")
    q = check("lakebase:queue", "GET", "/api/ops/queue?pit=ALL&band=ALL&minUsd=0", show=lambda t: f"{len(json.loads(t))} trucks in queue")
    top = json.loads(q)[0]["truck_id"] if q.startswith("[") and json.loads(q) else "T028"
    check("lakebase:truck_lookup", "GET", f"/api/ops/truck/{top}", show=lambda t: f"truck {top}: {len(json.loads(t)['drivers'])} drivers")
    check("writeback:decision", "POST", "/api/ops/actions", {"truck_id": top, "decision": "approve", "reason_code": "RISK_CONFIRMED",
          "comment": "smoke test - automated", "risk_score": 0.5}, expect=201, show=lambda t: f"action_id={json.loads(t)['action_id']}")
    check("writeback:audit_trail", "GET", "/api/ops/actions?limit=5", show=lambda t: f"{len(json.loads(t))} recent decisions")
    check("writeback:ack", "POST", "/api/ops/ack", {"truck_id": top, "risk_band": "high", "note": "smoke test"}, expect=201,
          show=lambda t: f"ack_id={json.loads(t)['ack_id']}")
    check("whatif:compute", "POST", "/api/whatif/compute", {"pm_interval_days": 21, "alert_action_rate": 0.7, "availability_target": 0.93},
          show=lambda t: f"USD/yr {json.loads(t)['usd_impact_per_year']:,.0f} (simulated); avail {json.loads(t)['scenario']['physical_availability']:.4f}")
    check("whatif:save_scenario", "POST", "/api/ops/scenarios", {"name": "Smoke test: OEM interval + 70% alerts actioned",
          "pm_interval_days": 21, "alert_action_rate": 0.7, "availability_target": 0.93}, expect=201,
          show=lambda t: f"scenario_id={json.loads(t)['scenario_id']} saved to ops.scenarios")
    check("whatif:list_scenarios", "GET", "/api/ops/scenarios", show=lambda t: f"{len(json.loads(t))} saved scenarios")
    check("copilot:answerable", "POST", "/api/copilot/ask", {"question": "What are the warning and alarm limits for hydraulic pressure?"},
          show=lambda t: f"citations={json.loads(t)['citations']} not_found={json.loads(t)['not_found']}")
    check("copilot:out_of_scope", "POST", "/api/copilot/ask", {"question": "What is the procedure to replace a crusher liner?"},
          show=lambda t: f"not_found={json.loads(t)['not_found']}")
    feats = call("POST", "/api/analytics/query/truck_features_latest", {"parameters": {"truck_id": S(top)}}, stream=True)[2].decode()
    rec = None
    for ln in feats.splitlines():
        if ln.startswith("data:") and '"truck_id"' in ln:
            payload = json.loads(ln[5:])
            rows = payload.get("data") or payload.get("rows") or (payload if isinstance(payload, list) else [])
            rec = rows[0] if rows else None
    if rec:
        f = {k: (None if v is None else float(v)) for k, v in rec.items() if k not in ("truck_id", "hour_ts")}
        check("serving:realtime_score", "POST", "/api/risk/score", {"features": f},
              show=lambda t: f"risk_score={(json.loads(t)["result"].get("predictions") or [{}])[0].get("risk_score")} endpoint round-trip {json.loads(t)["latency_ms"]} ms")
    check("validation:bad_decision", "POST", "/api/ops/actions", {"truck_id": "XX", "decision": "maybe"}, expect=400,
          show=lambda t: "rejected as expected")

    # warm-cache latency (p50/p95) for the calls behind each page's first paint
    page_calls = {
        "Control Tower": [("POST", "/api/analytics/query/kpi_fleet_30d", {"parameters": {}}, True),
                          ("POST", "/api/analytics/query/risk_ranking", {"parameters": {"pit": S("ALL")}}, True),
                          ("POST", "/api/analytics/query/truck_positions", {"parameters": {}}, True)],
        "Truck Detail": [("GET", f"/api/ops/truck/{top}", None, False),
                         ("POST", "/api/analytics/query/truck_telemetry", {"parameters": {"truck_id": S(top)}}, True)],
        "Work Orders": [("GET", "/api/ops/queue?pit=ALL&band=ALL&minUsd=0", None, False), ("GET", "/api/ops/actions?limit=50", None, False)],
        "What-if": [("POST", "/api/analytics/query/whatif_baseline", {"parameters": {}}, True),
                    ("POST", "/api/whatif/compute", {"pm_interval_days": 24, "alert_action_rate": 0.6, "availability_target": 0.93}, False)],
        "Governance": [("POST", "/api/analytics/query/dq_expectations", {"parameters": {}}, True),
                       ("POST", "/api/analytics/query/psi_drift", {"parameters": {}}, True)],
    }
    plines = [f"# Query / page performance (warm cache, {a.repeats} repeats, calls in parallel per page = max of calls)\n",
              f"{'page':16} {'p50 ms':>8} {'p95 ms':>8} {'target':>8}  result"]
    from concurrent.futures import ThreadPoolExecutor
    for page, calls in page_calls.items():
        samples = []
        for _ in range(a.repeats):
            with ThreadPoolExecutor(len(calls)) as ex:
                ms = list(ex.map(lambda c: call(c[0], c[1], c[2], c[3])[1], calls))
            samples.append(max(ms))
        p50, p95 = statistics.median(samples), sorted(samples)[max(0, int(round(0.95 * len(samples))) - 1)]
        perf[page] = {"p50_ms": round(p50), "p95_ms": round(p95)}
        plines.append(f"{page:16} {p50:8.0f} {p95:8.0f} {2000:8}  {'PASS' if p95 < 2000 else 'FAIL'}")
    plines.append("\nAPI-level latency of the data calls behind first paint; static assets are served from the app container with caching.")

    passed = sum(r["pass"] for r in results)
    lines.append(f"\nSUMMARY: {passed}/{len(results)} checks passed")
    out = ROOT / "evidence"
    out.mkdir(exist_ok=True)
    (out / "12_app_smoke_test.txt").write_text("\n".join(lines) + "\n")
    (out / "14_query_performance.txt").write_text("\n".join(plines) + "\n")
    print("\n".join(lines)); print("\n".join(plines))


if __name__ == "__main__":
    main()
