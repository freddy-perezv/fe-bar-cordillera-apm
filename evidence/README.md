# Evidence index - Cordillera APM

Every file in `evidence/` mapped to the FE Bar rubric domain it supports and the claim it proves. Domains: **Product**, **Industry**, **Build** (includes AI mindset), **Customer Skills**. All data is synthetic; the customer is fictional.

Evidence is written by the job tasks (`ops.run_evidence`) and exported by `scripts/collect_evidence.py`, or by `scripts/app_smoke_test.py` and the Makefile targets. Emails, host names, tokens and app URLs are scrubbed.

## 1. Index

| File | Rubric domain | Claim it proves | Key figures |
|---|---|---|---|
| `01_bundle_validate.log` | Build | The bundle is valid under strict validation | `bundle validate --strict`: OK, exit 0 |
| `02_bundle_deploy.log` | Build | The bundle deploys as code (dashboard created, other resources unchanged) | 23 files uploaded; 1 created, 12 unchanged; exit 0 |
| `03_job_run_summary.txt` | Build, Product | End-to-end job runs all tasks successfully; governance child job runs | Run 525500257941237, 16.4 min, all tasks SUCCESS; governance child 3.5 min |
| `04_pipeline_expectations_summary.csv` | Build, Product | Named data-quality expectations run in the Spark Declarative Pipeline | 21 expectation rows; telemetry failures: coolant 1,233, hydraulic 2,254, payload 917, valid_truck_id 541; work orders all pass |
| `05_data_quality_profile.json` | Build, Product | Quality gate, quarantine, monitors, freshness/volume SLAs and monthly PSI | 9/9 gate checks pass; quarantine rate 0.172 %; freshness <= 0.2 h; PSI June 0.113 (partial month), later months stable |
| `06_lineage_gold_fleet_availability.json` | Build | Table-level lineage from bronze to the availability KPI | 9 lineage edges, source to gold |
| `07_model_metrics.json` | Build, Industry | Leakage tests pass; champion beats baseline; promotion rule and tie handling | Champion test PR-AUC 0.546 vs LR 0.524; recall@80%P 0.470 vs 0.365; actionable recall 0.643; median lead 38.9 h; FA 0.131/truck-week; leakage 6/6 |
| `08_model_batch_scoring_sample.csv` | Product, Industry | Planner-facing ranking with economics and drivers (sample rows) | Top-ranked trucks with band, failure mode, USD avoided (simulated) and three SHAP drivers |
| `09_rag_eval_results.csv` | Build, AI mindset | Copilot is evaluated per question with MLflow judges and custom scorers | 36 questions; per-question scores and citations |
| `09b_rag_error_analysis.md` | Build, AI mindset | Failure cases are analysed, not hidden | Aggregate: groundedness 0.889, relevance 0.944, correctness 0.944, citation 0.888, not-found 1.0, pass rate 0.833; out-of-scope declined 6/6; failures q15, q16 (correctness) and out-of-scope answers with partial context |
| `10_genie_benchmark.csv` | Build, Customer Skills | Genie answers executive, planner and engineer questions in English and Spanish, measured against expected SQL | 18 of 20 pass; b13 and b15 fail (see gaps) |
| `11_lakebase_sync_check.txt` | Build, Product | Operational store matches governed gold; write-back works; app role has least privilege | Rows 60 / 10,751 / 32,253 match; write-back round trip pass (6.9 ms); app grants applied |
| `12_app_smoke_test.txt` | Product, Build | Every app endpoint works end to end: KPIs, queue, truck detail, actions, What-if, scenarios, Copilot, risk scoring | 31/31 checks pass; What-if USD/yr 9,688,464 (simulated, default baseline) |
| `13_governance_cost_report.csv` | Build, Industry | Governance cost is measured two ways; the billing method is honest about lag | Run-time proxy 15.6 % (898 + 152 of 6,731 s); billing governance row pending; serving line 0.76 DBU |
| `14_query_performance.txt` | Build, Customer Skills | Page and query latency against a 2 s target | Control Tower, Work Orders, What-if, Governance PASS (p95 <= 1.6 s); Truck Detail p95 11.6 s FAIL; key SQL 0.7-1.3 s |
| `15_notebook_outputs/batch_score.ipynb` | Build, Product | Rendered export of the batch-scoring task (daily scores, economics, champion summary) | Contents not individually reviewed in this pass; figures quoted in docs come from the evidence files above |
| `15_notebook_outputs/genie_benchmark.ipynb` | Build | Rendered export of the Genie benchmark task | Not individually reviewed; results are in `10_genie_benchmark.csv` |
| `15_notebook_outputs/quality_gate.ipynb` | Build, Product | Rendered export of the quality gate task | Not individually reviewed; checks are in `05` |
| `15_notebook_outputs/rag_eval.ipynb` | Build, AI mindset | Rendered export of the Copilot evaluation task | Not individually reviewed; results are in `09`, `09b` |
| `15_notebook_outputs/refresh_metric_views.ipynb` | Build, Product | Rendered export of the metric-view task (which asserts metric view equals gold) | Not individually reviewed; the consistency assertion is in the job code |
| `15_notebook_outputs/register_and_promote.ipynb` | Build, Industry | Rendered export of the register/promote task | Decision values are in `07` (challenger tied champion, not promoted) |
| `15_notebook_outputs/sync_to_lakebase.ipynb` | Build, Product | Rendered export of the Lakebase sync task | Counts are in `11` |
| `15_notebook_outputs/train_failure_model.ipynb` | Build, Industry | Rendered export of the training task | Split and version values are in `07` |

## 2. Coverage by rubric domain

| Domain | Evidence files |
|---|---|
| Product | 03, 04, 05, 08, 11, 12, 15 (batch score, sync) |
| Industry | 07, 08, 13, 15 (register, train) - mining APM, availability, downtime, PM, failure modes |
| Build + AI mindset | 01, 02, 03, 04, 05, 06, 07, 09, 09b, 10, 11, 12, 13, 14, 15 |
| Customer skills | 10 (Genie, EN/ES), 14 (latency), 12 (Copilot answers), docs (`demo_script.md`, `qa_bank.md`) |

## 3. Honest gaps

| Gap | Why | Status / where documented |
|---|---|---|
| Lakeflow Connect CMMS ingestion | No customer CMMS in this fictional build; executing would add infrastructure without new evidence | **Documented, not executed** - `connectors/README.md`, `connectors/cmms_sqlserver.lakeflow_connect.yml` |
| Governance tax billing figure | `system.billing.usage` lags several hours; governance row is 0 | **Pending** - run-time proxy 15.6 % used; `evidence/13`; `docs/governance.md` §9 |
| 32 group grants | Four APM groups are not account-level groups | **Recorded as principal_does_not_exist** - `ops.governance_grant_log`; `docs/governance.md` §4 |
| Genie b13 (trucks down for unplanned maintenance) | Generated predicate `ILIKE '%down%'` also matches `down_planned`, over-counting. Actual returned count not logged | Fix: list enumerated `current_status` values in Genie instructions and add a governed measure. `evidence/10` |
| Genie b15 (weekly availability, last 8 weeks) | Window ambiguity: expected SQL uses 56 days back from the max date (9 weekly buckets); Genie returned 8 | Fix: define "last N weeks" as complete weeks in the instructions and benchmark. `evidence/10` |
| Truck Detail page latency | p95 11.6 s vs 2 s target (p50 0.6 s) - cold or heavy call path | **Failing** - `evidence/14`; fix before pilot |
| Model and What-if calibration | Simulator defaults (event recall 0.60, FA 0.12) differ from measured champion (0.643, 0.131) | Reconcile before readout - `docs/model_card.md` §10 |
| Confidence intervals | 42 test events | Not computed |
| Per-pit availability and PM compliance values | Not written to evidence files | Pull from gold tables in pilot; not quoted |
| Planner time per WO | Not measured | Baseline study planned - `docs/kpi_definitions.md` §3 |
| Silver row count reconciliation | Pipeline expectation log counts 2,866,528 rows for telemetry_clean; quality gate counts 2,861,589 in the table | Not reconciled in evidence; explain before pilot |
| Account-level tag and grant coverage counts | Job 10a coverage output is in run evidence only | Export in next collection |
| Live customer data behaviour | Synthetic only | Pilot back-test |
