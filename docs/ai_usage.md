# AI usage - Cordillera APM

This document records where AI was used in building and running the product, what humans decided, and what was and was not verified.

## 1. AI tools used

| Tool | Role | Where it touches the product |
|---|---|---|
| Claude Code (builder agent) with Databricks skills | Wrote and changed code, bundle config, tests, documentation and evidence scripts under human direction | Repository as a whole |
| Isaac (builder agent) | Build assistance in the same workflow | Repository as a whole |
| Claude Sonnet on Databricks Model Serving (`databricks-claude-sonnet-5-5`) | **Runtime** generation in the Maintenance Copilot, grounded on retrieved manual passages | App `/copilot`, RAG evaluation |
| Databricks-managed MLflow judges (RetrievalGroundedness, RelevanceToQuery, Correctness) | **Evaluation** of Copilot answers | `src/jobs/12_rag_eval.py` |
| Genie Agent (Databricks) | **Runtime** natural-language SQL over governed metric views | Ask Genie page and dashboard-adjacent use |
| Gradient-boosted and linear models (LightGBM, scikit-learn) | Not generative AI; the 72 h risk model | Training and serving |

The model that generates the synthetic data, manuals and SOPs is a deterministic generator in code (`src/data_gen/`); the manuals were written as synthetic documents for the demo.

## 2. Key prompts (summarised)

Prompt text is not reproduced here; the summaries describe intent. Exact prompt history was not captured in the repository.

| Area | Intent of the prompt |
|---|---|
| Data generator | Create a fictional copper-mine fleet (60 trucks, 3 pits, 4 shovels, 2 crushers) with failure modes, PM slippage and precursors, reproducible with a fixed seed |
| Pipeline | Medallion layers with named expectations, quarantine and a quality gate |
| ML | Leakage-safe chronological split with embargo; champion vs logistic-regression baseline; promotion rule |
| App | Planner queue, drivers, write-back, What-if, Copilot, Genie, governance pages |
| Copilot system prompt (`src/rag/prompt.md`) | Answer only from context, cite each claim, reply "not found in manuals" otherwise, safety first, units |
| Genie instructions | Vocabulary (EN/ES), ratio-of-sums rule, "today" means latest data date, risk band rules |
| Evaluation sets | 36 Copilot questions (30 answerable, 6 out of scope); 20 Genie benchmark questions with expected SQL |

## 3. Human review decisions

These are concrete changes that a person decided on after reviewing output or results.

| # | Decision | Why |
|---|---|---|
| 1 | Removed `obs_count_24h` from model features (kept for monitoring only) | Telemetry availability was an artefact of maintenance downtime, not a physical precursor; it would leak the operating state |
| 2 | Recalibrated downtime realism: fleet availability from 94.7 % to about 92 % | 94.7 % was too high for an ultra-class fleet with the configured failure rate |
| 3 | Added sudden failures (no precursor, ~12 %) to the simulator | Without them, recall was unrealistically 100 % and the model looked too good |
| 4 | Used actionable recall (alert >= 24 h ahead) instead of raw recall in the What-if simulator | Late alerts cannot be acted on; raw recall overstated the value |
| 5 | Did not promote the challenger that tied the champion | Promotion rule requires strictly better; tie kept v3 serving |
| 6 | Reported Genie as 18/20 with the two misses explained, not re-scored | Honest reporting of benchmark results; the failures are analysed in the evidence README rather than hidden by changing the benchmark |
| 7 | Kept Lakeflow Connect for CMMS as documented, not executed | No customer CMMS exists in this build; executing would be infrastructure without new evidence |
| 8 | Recorded 32 group grants as `principal_does_not_exist` instead of skipping them | Makes the gap visible to auditors |
| 9 | Kept the governance tax as a run-time proxy (15.6 %) until billing populates | Billing lags; a proxy is labelled as a proxy |
| 10 | Required that every USD figure is labelled simulated | Assumptions are not measurements |

## 4. What was verified

| Claim | Verification |
|---|---|
| Final job run succeeded (16.4 min, all tasks) | `evidence/03` job summary (run id recorded there) |
| Bundle validates and deploys | `evidence/01`, `02` |
| Expectation results and quarantine counts | `evidence/04`, `05` |
| Leakage suite passes | `evidence/07` (6 tests) and unit tests |
| Champion vs baseline metrics | `evidence/07` |
| Genie 18/20 | `evidence/10` (20 rows) |
| Copilot evaluation scores | `evidence/09`, `09b` |
| Lakebase sync counts and write-back round trip | `evidence/11` |
| App endpoints (31 checks) | `evidence/12` |
| Governance tax proxy 15.6 % | `evidence/13` (arithmetic checked: 898 + 152 over 6,731 s) |
| What-if reference values (USD 807,372 per month; 9,688,464 per year) | Re-computed from `src/ml/whatif.py` during documentation review |
| WCAG contrast ratios in brand doc | Re-computed with the WCAG 2.x formula during documentation review |

## 5. What was not verified

| Item | Status |
|---|---|
| Real customer data behaviour | Not tested; synthetic only |
| Live CMMS connector | Documented, not executed |
| Billing-based governance tax | Pending billing lag |
| Planner time per work order | Not measured |
| Per-pit availability and PM compliance values | Not in evidence files; not quoted as numbers |
| Confidence intervals on test metrics | Not computed (42 events) |
| Truck Detail p95 target | Failing (11.6 s p95 vs 2 s target) |
| Grant and tag coverage counts from job 10a | Written to run evidence; not exported to `evidence/` |
| Cost ranges in `architecture.md` §5.2 | Planning estimates, not billed figures |
| Some colour contrast values in `app/client/src/theme.ts` comments | Differ from the computed WCAG values; see `docs/brand/README.md` |
| Model and Genie outputs for live use after the demo | Not re-run in this documentation pass |

## 6. Rules the team follows

- AI-generated code and documents are reviewed by a human before they are committed.
- Runtime AI answers must cite sources or say "not found".
- No real customer, person, company or workspace is named anywhere in the repository or documentation.
- Evaluation numbers come from evidence files and job outputs, not from prose.
