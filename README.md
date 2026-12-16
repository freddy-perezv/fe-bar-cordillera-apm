# Cordillera Minerals APM: haul-truck failure prediction to planned work, on Databricks

> **FE Bar Part 1 build.** Cordillera Minerals is a **fictional** open-pit copper miner. **All data is synthetic.** Every USD or impact figure is *simulated, to be validated in pilot with customer baseline*.

**The problem.** Cordillera runs 60 ultra-class haul trucks across 3 pits (Pit Norte, Pit Sur, Pit Este) and 2 primary crushers. Unplanned failures from hydraulic leaks, cooling degradation, transmission wear and brake fade erode physical availability and ore throughput. Planners react to breakdowns, and work-order priority lives in spreadsheets.

**What this repo delivers.** One governed, end-to-end Databricks product that:
- predicts major haul-truck failures **72 hours ahead**;
- ranks work by the **USD avoided** if a planner acts now;
- lets planners **record decisions back to operations**;
- answers maintenance questions with **cited manual passages**;
- lets executives query KPIs in plain language (English or Spanish).

The whole product deploys as **one Declarative Automation Bundle** and runs as **one Lakeflow Job**.

| Headline (latest run) | Value | Evidence |
|---|---|---|
| End-to-end Lakeflow Job | 15 tasks SUCCESS in 16.4 min (run `525500257941237`) | [`evidence/03`](evidence/03_job_run_summary.txt) |
| Failure model (LightGBM champion v3) | test PR-AUC 0.546 · recall@80% precision 0.47 · median lead time **39 h** · actionable recall (≥24 h) 0.64 · 0.13 false alarms per truck-week | [`evidence/07`](evidence/07_model_metrics.json) |
| Maintenance Copilot (MLflow GenAI eval, 36 Q) | groundedness 0.889 · relevance 0.944 · correctness 0.944 · citation accuracy 0.888 · 6/6 out-of-scope questions answered "not found in manuals" | [`evidence/09`](evidence/09_rag_eval_results.csv), [`09b`](evidence/09b_rag_error_analysis.md) |
| Genie Agent benchmark | 18 / 20 result-set matches (p50 ≈ 15 s); 2 misses analysed | [`evidence/10`](evidence/10_genie_benchmark.csv) |
| Lakebase | synced rows match UC 60 / 10,751 / 32,253; write-back round trip 6.9 ms | [`evidence/11`](evidence/11_lakebase_sync_check.txt) |
| Databricks App | smoke test 31 / 31; warm p95 < 2 s on 5 / 5 pages | [`evidence/12`](evidence/12_app_smoke_test.txt), [`14`](evidence/14_query_performance.txt) |
| Simulated value | **≈ USD 7.6 M/yr** if 50 % of alerts are actioned (≈ 10.6 M at 70 %) | [`deck`](deck/Cordillera_APM_Executive_Deck.pdf), [`src/ml/whatif.py`](src/ml/whatif.py) |
| Governance tax | ≈ 15.6 % of product compute (run-time proxy; the billing-based figure follows once `system.billing.usage` lands) | [`evidence/13`](evidence/13_governance_cost_report.csv) |

## Architecture

![Cordillera APM architecture](docs/architecture/cordillera_apm_architecture.png)

```mermaid
flowchart LR
  subgraph SRC[Synthetic sources]
    T[Truck telemetry<br/>5-min, 60 trucks x 180 d]
    C[CMMS work orders<br/>weekly CSV]
    G[Pit geometry<br/>GeoJSON]
    M[Manuals / SOPs<br/>9 docs]
  end
  SRC --> V[(UC Volume<br/>bronze.landing)]
  LC[Lakeflow Connect<br/>CMMS SQL Server<br/>documented, pilot] -.-> B
  V -->|Auto Loader| B
  subgraph SDP[Spark Declarative Pipeline pl_apm_medallion]
    B[(bronze.*_raw)] --> S[(silver.*<br/>expect_or_drop)]
    S --> Q[(silver.telemetry_quarantine)]
    S --> GD[(gold KPIs<br/>availability, cost, PM, health)]
  end
  GD --> QG{quality gate}
  QG -->|retrain?| ML[Features 58 · leakage tests<br/>LightGBM vs LogReg · MLflow]
  ML --> REG[(UC registry<br/>@champion)]
  REG --> EP[Serving endpoint<br/>apm-failure-risk]
  REG --> SC[(gold.failure_risk_scores<br/>+ SHAP drivers)]
  SC --> LB[(Lakebase cordillera_ops<br/>synced tables + write-back)]
  GD --> MV[Metric views<br/>apm_fleet_availability<br/>apm_downtime_cost]
  MV --> GE[Genie Agent]
  MV --> DB[AI/BI dashboard]
  M --> KB[(knowledge chunks)] --> AIS[AI Search index] --> CP[Maintenance Copilot<br/>Claude on Model Serving]
  LB --> APP[Databricks App<br/>Control Tower]
  EP --> APP
  GE --> APP
  CP --> APP
  APP -->|decisions, scenarios| LB
  subgraph GOV[Unity Catalog governance · job_apm_governance]
    UC[tags · grants · row filter · column mask · lineage · monitors · PSI · governance tax]
  end
```

Full component list, job DAG, naming conventions and cost estimate: [`docs/architecture.md`](docs/architecture.md).

## The product: Control Tower app (`cordillera-apm-control-tower`)

| Page | What it does | Backed by |
|---|---|---|
| **Fleet Control Tower** | KPI tiles, weekly availability trend, prescriptive ranking by USD avoided, pit map with trucks coloured by risk | metric views, `gold.failure_risk_scores`, `silver.pit_geometry` |
| **Truck Detail** | 7-day telemetry, top-3 SHAP drivers in plain language, open work orders, live score from the serving endpoint, one-click decision | Lakebase synced tables, `apm-failure-risk` |
| **Work Orders** | Risk-ranked queue with filters (pit, band, minimum USD) and approve/defer actions, plus the decision audit trail | Lakebase `ops.maintenance_actions` |
| **What-if Simulator** | Set the PM interval, the share of alerts actioned and the availability target to see failures avoided, availability and USD; scenarios can be saved | `src/ml/whatif.py` (TypeScript port is parity-tested), `ops.scenarios` |
| **Maintenance Copilot** | RAG over manuals and work-order history, with inline citations and an explicit "not found in manuals" state | AI Search + Claude |
| **Ask Genie** | Embedded Genie Agent with suggested executive and planner questions | Genie Agent on metric views |
| **Governance & Data Health** | Expectation pass rates, SLA checks, PSI drift, governance tax, lineage | `ops.*`, `ml.*` |

## Run it

Prerequisites:
- Databricks CLI ≥ 1.20 with an OAuth profile: `databricks auth login --host <workspace> --profile fe-bar-personal`
- Python 3.12 and Node 22
- `gitleaks`, used by the secret scan

```bash
make setup        # .venv + app dependencies
make test         # 36 Python tests (data gen, DQ, features, leakage + negative control, metrics, what-if, Genie matcher, brand contrast) + app typecheck/lint/vitest
make validate     # databricks bundle validate --strict  -> evidence/01
make deploy       # warehouse, pipeline, 2 jobs, model, Lakebase project+db, AI Search endpoint, Genie Agent, App, dashboard -> evidence/02
make run          # job_apm_end_to_end (generate -> pipeline -> gate -> train -> promote -> score -> sync/metric views/governance/AI Search -> RAG eval + Genie benchmark)
make app          # roll out the App from the synced source
make evidence     # scripts/collect_evidence.py + scripts/app_smoke_test.py + gitleaks  -> evidence/03..15
# or: make all
```

Isolation: everything lives in catalog `fe_bar_cordillera`, bundle `cordillera_apm` and dedicated resources: warehouse `cordillera-apm-wh`, pipeline `pl_apm_medallion`, jobs `job_apm_*`, endpoint `apm-failure-risk`, AI Search endpoint `cordillera-apm-ai-search`, Lakebase project `cordillera-ops`, app `cordillera-apm-control-tower` and the Genie Agent. Compute is serverless throughout; the SQL warehouse is 2X-Small with a 10-minute auto-stop.

## FE Bar rubric map

| Domain | What "Exceeds" looks like here | Where it is proven |
|---|---|---|
| **Product** | Personas, prioritized user stories, measurable KPIs; working control tower with prescriptive ranking, what-if simulator and operational write-back | [`docs/business_case.md`](docs/business_case.md), [`docs/kpi_definitions.md`](docs/kpi_definitions.md), `app/`, [`evidence/11`](evidence/11_lakebase_sync_check.txt), [`evidence/12`](evidence/12_app_smoke_test.txt) |
| **Industry** | Mining vocabulary (haul cycle, physical availability, MTBF/MTTR, PM compliance, pit/shovel/crusher); 4 realistic failure modes with 24–96 h precursors and 12 % sudden failures; Outcome Map value drivers | [`docs/kpi_definitions.md`](docs/kpi_definitions.md), [`src/data_gen/`](src/data_gen), [`src/data_gen/manuals/`](src/data_gen/manuals), deck slides 2–4 |
| **Build + AI Mindset** | Integrated run evidence, unit tests and CI, leakage control, champion/challenger with a promotion gate, SHAP, RAG with citations and MLflow eval, Genie benchmark, governance tax, honest gaps | [`evidence/`](evidence/README.md), [`tests/`](tests), [`.github/workflows/validate.yml`](.github/workflows/validate.yml), [`docs/model_card.md`](docs/model_card.md), [`docs/governance.md`](docs/governance.md) |
| **Customer Skills** | Separate narratives for the VP Ops and the Maintenance Superintendent, objection handling, 6-week pilot ask, 5-minute executive and 5-minute technical demo scripts, 40-question Q&A bank | [`deck/Cordillera_APM_Executive_Deck.pdf`](deck/Cordillera_APM_Executive_Deck.pdf) slides 10–12, [`docs/demo_script.md`](docs/demo_script.md), [`docs/qa_bank.md`](docs/qa_bank.md) |

Evidence index, mapping every file to the claim it proves: [`evidence/README.md`](evidence/README.md).

## Repo layout

```
databricks.yml, resources/      Declarative Automation Bundle (infra, pipelines, jobs, apps, genie, dashboards)
config/                         business_assumptions.yml - every number labelled as an assumption
src/data_gen/                   synthetic fleet, failure/maintenance simulation, telemetry, CMMS, geometry, manuals
src/pipelines/                  Spark Declarative Pipeline (bronze/silver/gold) + shared DQ rules
src/ml/                         features, leakage suite, training core, metrics, SHAP explanations, what-if, pyfunc
src/rag/  src/genie/            Copilot (retrieval, prompt, citations, eval set) · Genie space-as-code + benchmark
src/governance/                 governance-as-code (tags, grants, comments) + metric views
src/jobs/                       Lakeflow Job task notebooks (00-13)
app/                            Databricks App (AppKit: React + Node)
connectors/                     Lakeflow Connect CMMS config (documented, not executed)
docs/  deck/  evidence/         documentation · executive deck (PDF + builder) · text-readable run proof
tests/  .github/workflows/      unit + leakage tests · CI
```

## Honest gaps

- **RBAC groups.** `apm_engineers`, `apm_planners`, `apm_executives` and `apm_auditors` must be account-level groups; this workspace profile cannot create them. The grant matrix is code, and 32 group grants are logged as `principal_does_not_exist`. The App service-principal grants are applied.
- **Lakeflow Connect (CMMS).** Documented, not executed: there is no source database for a fictional customer ([`connectors/README.md`](connectors/README.md)).
- **Governance tax.** Currently the run-time proxy. The billing-based method runs automatically once `system.billing.usage` catches up.
- **Synthetic data.** Model quality on real telemetry is unknown until the pilot; about 12 % of failures are sudden by design and are undetectable.
- **Planner time per work order.** Not measured yet; the pilot defines the method ([`docs/kpi_definitions.md`](docs/kpi_definitions.md)).

## AI usage

Built with Claude Code (Isaac) using the Databricks agent skills; every step had human review. Prompts, decisions and what was verified are in [`docs/ai_usage.md`](docs/ai_usage.md).
