# Business case - Cordillera APM (Asset Performance Management)

> Fictional customer: **Cordillera Minerals** (open-pit copper, Andes). All data is synthetic.
> Every USD or impact figure in this document is **simulated, to be validated in pilot with customer baseline.**

## 1. Problem

| Fact | Value | Source |
|---|---|---|
| Haul-truck fleet | 60 ultra-class trucks across 3 pits (PIT_NORTE 24, PIT_SUR 20, PIT_ESTE 16) | `config/business_assumptions.yml` |
| Shovels / primary crushers | 4 / 2 | `config/business_assumptions.yml` |
| Major unplanned failures in 180 days | ~200 (hydraulic leak, cooling degradation, transmission wear, brake fade) | `evidence/04`, `evidence/05` (200 failure events) |
| Fleet physical availability | ~92 % (calibration target after realism tuning; per-pit gold values are not in the evidence files) | `evidence/07` (scenario baseline 0.9158), brief |
| Failure signal | Precursors 24-96 h before failure in telemetry, but ~12 % of failures are sudden and leave no precursor | `src/data_gen/events.py` |

Today, planners learn about most failures after the truck is down. A failure caught 1-3 days earlier can be repaired as a planned job (no secondary damage, parts staged, crew scheduled). The cost gap is the core of the case.

## 2. Personas

| Persona | Role in the product | Primary page(s) | Data scope |
|---|---|---|---|
| **VP Operations** (executive sponsor) | Decides on pilot funding; reads KPIs and USD impact | Control Tower, Governance & Data Health, AI/BI dashboard | Gold KPIs and metric views |
| **Maintenance Superintendent** (domain owner) | Owns the maintenance schedule and the pilot's operating rules | Control Tower, Work Orders, What-if | Gold + ops write-back |
| **Reliability Engineers** (domain owner) | Owns the model, thresholds, drivers and data quality | Truck Detail, Maintenance Copilot, Ask Genie, Governance | Silver incl. raw sensors, features, model outputs |
| **Maintenance Planners** (daily users) | Convert alerts into planned work orders | Control Tower queue, Truck Detail, Work Orders | Silver/gold rows filtered to their pit (row filter) |
| **Internal Auditors** (read-only) | Verify controls and quality evidence | Governance & Data Health | Gold, ops, quarantine evidence; no raw telemetry |

## 3. Prioritized user stories (MoSCoW)

| ID | Priority | Story | Acceptance criteria (testable) | App page |
|---|---|---|---|---|
| US-01 | **Must** | As a planner, I see the 60 trucks ranked by 72 h failure risk and expected USD avoided, so I know what to act on first. | Queue lists 60 trucks for the latest scoring day; ordered by `priority_rank`; band and driver shown. Evidence: smoke test `GET /api/ops/queue` = 60 trucks. | Control Tower (`/`) |
| US-02 | **Must** | As a planner, I see why a truck is at risk (top-3 drivers in plain language). | Each driver has a label, unit, signed SHAP and direction; top-3 per truck. Evidence: `GET /api/ops/truck/T010` returns 3 drivers. | Truck Detail (`/truck/:id`) |
| US-03 | **Must** | As a planner, I record a decision (approve / reschedule / defer) that is saved and auditable. | `POST /api/ops/actions` returns 201; decision appears in history; lands in `ops.maintenance_actions_history`. Evidence: `action_id=8` in smoke test; 9 write-back rows in `evidence/11`. | Control Tower / Truck Detail |
| US-04 | **Must** | As an executive, I see fleet availability, unplanned downtime cost and MTBF/MTTR, governed once. | KPI tiles read `apm_fleet_availability` / `apm_downtime_cost` metric views; Genie and dashboard return the same numbers. Evidence: `evidence/09`/`10` metric-view queries. | Control Tower; AI/BI dashboard |
| US-05 | **Must** | As a reliability engineer, I can trust the data: named quality rules, quarantine, freshness checks. | Quality gate blocks ML when a check fails; quarantine table holds rejected rows with rule names. Evidence: `evidence/04`, `evidence/05`. | Governance & Data Health (`/governance`) |
| US-06 | **Must** | As an auditor, I can see who can access what, and that the model did not learn from the future. | Governance tags and grants applied; leakage suite recorded (6 tests pass). Gap: 32 group grants pending account-level groups. | Governance & Data Health |
| US-07 | **Should** | As a superintendent, I simulate PM interval and alert-action rate and see the USD and availability effect. | What-if returns USD/month, USD/year, availability and failures avoided vs OEM baseline, labelled simulated. Evidence: `POST /api/whatif/compute` = HTTP 200. | What-if (`/what-if`) |
| US-08 | **Should** | As a planner, I ask the maintenance manuals a question and get a cited answer or a clear "not found". | Answerable questions cited to manual section; 6/6 out-of-scope questions declined. Evidence: `evidence/09`, `09b`. | Maintenance Copilot (`/copilot`) |
| US-09 | **Should** | As an engineer, I ask questions in plain English / Spanish about availability, cost, PM and risk. | Genie Agent answers 18 of 20 benchmark questions with matching results. Evidence: `evidence/10`. | Ask Genie (`/genie`) |
| US-10 | **Could** | As a reliability engineer, I see model drift (PSI) per month. | Monthly PSI on the risk score and 5 z-features; status stable/moderate/significant. Evidence: `05` PSI table. | Governance & Data Health |
| US-11 | **Won't (Part 1)** | Live CMMS ingestion from the customer's SQL Server. | Documented only (`connectors/README.md`); CMMS is simulated as CSV extracts. | - |
| US-12 | **Won't (Part 1)** | Automatic work-order creation in the CMMS. | Decisions are written to Lakebase/Delta, not to a CMMS. | - |

## 4. Value drivers (Databricks Industry Outcome Map for Mining - Asset Performance Management & Maintenance)

The Outcome Map is referenced at theme level only; the exact outcome names in the current published map should be checked before external use.

| Value driver | Mechanism in this product | Measured in pilot by |
|---|---|---|
| Fewer unplanned failures | Alerts 24 h+ ahead let planners convert failures into planned repairs | Major failures / month; actionable recall |
| Higher physical availability | Less unplanned downtime; planned repairs are shorter (planned hours multiplier 0.50, assumption) | Physical availability (`kpi_definitions.md` §1) |
| Lower cost per failure | Planned repair cost multiplier 0.45 (assumption) | Unplanned repair cost USD |
| Less PM slippage | PM compliance tracked per pit and week | PM compliance |
| Planner productivity | Ranked queue and drivers replace manual sensor review | Planner time per WO (method in `kpi_definitions.md` §12; not yet measured) |
| Governed, reusable data | One KPI definition for App, dashboard and Genie | Metric-view consistency check (`evidence/` job 09) |

## 5. KPI baseline vs target

Baseline values are either measured on the synthetic dataset or are assumptions. Targets are **proposals for the pilot**, not commitments.

| KPI | Baseline (source) | Pilot target (proposal) | Status |
|---|---|---|---|
| Fleet physical availability | ~92 % (calibration) | +1 to +2 pts | Simulated in What-if: 91.6 % -> 92.0 % at OEM interval + 70 % action (`evidence/12`, What-if reference) |
| Unplanned downtime cost | Assumed USD 3,500 per unplanned truck-hour (assumption) | Measured with customer baseline in week 1 | Assumption |
| Major failures / month | ~33 (simulator baseline) | -10 to -20 % | Simulator: 33 -> 19 at 70 % action (see §6) |
| Actionable recall (alert >= 24 h ahead) | 0.64 on held-out test (`evidence/07`) | >= 0.60 in pilot | Measured (synthetic) |
| False alarms per truck-week | 0.13 (`evidence/07`) | <= 0.15 (planners' tolerance to be agreed) | Measured (synthetic) |
| Median prediction lead time | 38.9 h (`evidence/07`) | >= 24 h | Measured (synthetic) |
| PM compliance | Computed weekly per pit (`pm_compliance_weekly`); value not in evidence | Improve by 5 pts | Pending pilot baseline |
| Planner time per work order | Not measured | Baseline study in week 1 | **Not measured** |

## 6. Simulated value

Source of truth: `src/ml/whatif.py` (reference table pinned by `tests/test_whatif.py`; the TypeScript port in `app/server/lib/whatif.ts` is tested against the same values).

Reference case = **OEM 21-day PM interval, 70 % of correct alerts actioned, 93 % availability target** vs status quo (no model-driven action):

| Case (PM interval d / action rate / target) | USD impact per month | USD per year | Physical availability | Failures avoided / month |
|---|---|---|---|---|
| 21 / 0.0 / 0.93 (status quo) | 0 | 0 | 91.6 % | 0 |
| **21 / 0.7 / 0.93 (reference)** | **807,372** | **9,688,464** | 92.0 % | 13.9 |
| 17 / 0.5 / 0.93 | -97,411 | -1,168,928 | 91.4 % | 11.7 |
| 28 / 0.7 / 0.95 | 1,269,766 | 15,237,190 | 92.3 % | 10.4 |

Read carefully:
- The reference figure (USD ~807k/month, ~9.7M/year) is **simulated** and depends on assumed cost per hour (USD 3,500), work-order costs and labour rate, all in `config/business_assumptions.yml`.
- A shorter PM interval (17 d) costs more than it saves at 50 % action. The model does not make more PMs free.
- Cross-check: `smoke test` `POST /api/whatif/compute` returned USD/yr 9,688,464, which matches this reference (it used the default baseline).
- Calibration caveat: the simulator defaults use event recall 0.60 and 0.12 false alarms per truck-week. The measured champion values are 0.64 and 0.13. The live What-if page calibrates from `whatif_baseline` (measured values), so the on-screen number can differ from 807k. This must be reconciled before the pilot readout (see `model_card.md` §10).
- Validate in the pilot: replace every assumption with the customer's cost, labour and failure data in week 1.

## 7. Risks

| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| Synthetic results do not transfer to real telemetry | High | High | Week-1 back-test on customer historian; pilot success criteria on customer data only |
| Alert fatigue (false alarms annoy planners) | Medium | High | Operating threshold at 80 % precision; 0.13 false alarms/truck-week shown to planners; inspection not replacement |
| Sudden failures (~12 % in simulation) are not predicted | Certain | Medium | Set expectation: model targets precursor failures; PM and inspections remain |
| USD figures challenged | High | Medium | Label as simulated; use customer cost inputs; show sensitivity (What-if) |
| CMMS integration slips | Medium | Medium | Auto Loader CSV path works today; Lakeflow Connect is a bronze-source swap |
| Data access / PII concerns | Low | High | Operator IDs pseudonymised and masked; row filters by pit; least-privilege groups |
| Single-owner dependencies (model, app) | Medium | Medium | Runbook, bundle-as-code, champion/challenger rollback |

## 8. 6-week pilot plan and success criteria

| Week | Activities | Output |
|---|---|---|
| 1 | Replace assumptions with customer costs; connect historian export and CMMS extract; time-and-motion baseline for planner work (method in `kpi_definitions.md` §12); create account-level groups | Baseline pack; assumptions v2 |
| 2 | Back-test champion on customer history (no alerts shown); reconcile What-if baseline | Back-test report, PR-AUC and lead-time vs synthetic |
| 3 | Shadow mode: planners see the queue, decisions logged but not acted on by the model | Shadow-mode log; false-alarm review with superintendent |
| 4 | Live use at one pit (PIT_NORTE); alerts actioned | Decisions in `ops.maintenance_actions` |
| 5 | Extend to all pits if criteria met; Copilot and Genie user testing | Usability feedback; benchmark re-run |
| 6 | Readout to VP Operations | Pilot report; go/no-go |

Success criteria (proposed, to agree with the sponsor in week 1):

| Criterion | Threshold |
|---|---|
| Actionable recall on customer back-test (>= 24 h lead) | >= 0.60 |
| False alarms per truck-week, observed in shadow mode | <= 0.15 |
| Planners acting on >= 70 % of high-band alerts that are judged valid | >= 70 % |
| Planner time per WO (measured against week-1 baseline) | -15 % |
| Measured unplanned downtime hours at the pilot pit vs baseline | Reduction agreed in week 1 |
| Governance checks (leakage, quality gate, grants) pass on customer data | 100 % |
