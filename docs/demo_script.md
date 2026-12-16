# Demo script - Cordillera APM

Two segments: **5-minute executive demo** (VP Operations) and **5-minute technical deep-dive**. Synthetic data, fictional customer. Every USD figure is labelled *simulated, to be validated in pilot with customer baseline*. The app header and footer say the same.

Before the demo (5 min):
- Open the app at `/`, the dashboard, and `/governance` in tabs.
- Confirm the latest scoring day is loaded (queue shows 60 trucks).
- Warm the Genie space and the Copilot once (first call is slower).
- Know the fallback: `evidence/12` (smoke test) and `evidence/10` (Genie benchmark) are printable.

## A. Executive demo (5 min, VP Operations)

| Time | On screen (click path) | Say this | Show this |
|---|---|---|---|
| 0:00-0:30 | Control Tower `/` | "Cordillera runs 60 haul trucks across three pits. Every hour a truck is down for unplanned repair costs us money. This is a working product on our own data model, on synthetic data." | Header, 3 pits, fleet KPI tiles |
| 0:30-1:30 | Control Tower KPI row | "Physical availability is the share of calendar time trucks are not in maintenance. Unplanned downtime cost is hours times the cost per hour. Both come from one governed definition, the same one Genie and the dashboard use." | Physical availability, unplanned downtime cost (simulated) |
| 1:30-2:30 | Control Tower queue, top 3 rows | "Each morning the model ranks trucks by the chance of a major failure in the next 72 hours. The planner sees who to act on first and the expected cost avoided if they act now." | Top ranked trucks, band, USD avoided (simulated) |
| 2:30-3:15 | Click the top truck -> Truck Detail `/truck/:id` | "The model shows why: the top three signals, in plain language. A planner can decide with that, not a black box." | Top-3 drivers with direction |
| 3:15-4:00 | What-if `/what-if` | "What if we keep the OEM 21-day service and act on 70 % of correct alerts? The reference simulation gives about USD 807k a month, about USD 9.7 million a year. It is simulated; the pilot replaces every assumption with our baseline in week one." | Reference case; move the action slider |
| 4:00-4:40 | Governance & Data Health `/governance` | "Before any model trains, the data must pass named quality checks. Rejected rows are kept in quarantine. Planners see only their pit, and operator IDs are masked." | Quality gate checks, quarantine counts |
| 4:40-5:00 | Close | "Pilot proposal: six weeks, one pit first, success criteria agreed in week one, and a readout with our own numbers." | Pilot plan slide (`business_case.md` §8) |

Q&A fallback: go to the dashboard (`cordillera_apm_executive`) if the app is slow; the dashboard reads the same metric views.

## B. Technical deep-dive (5 min, reliability and data engineering)

| Time | On screen (click path) | Say this | Show this |
|---|---|---|---|
| 0:00-0:40 | Bundle and jobs | "One bundle deploys the warehouse, pipeline, jobs, model, Lakebase, AI Search, Genie, app and dashboard. Job `job_apm_end_to_end` ran end to end in 16.4 minutes, all tasks succeeded." | Job DAG; run summary (`evidence/03`) |
| 0:40-1:30 | Pipeline expectations | "Bronze is Auto Loader. Silver applies named expectations; telemetry range rules quarantine rows instead of dropping them silently. The quality gate reads the pipeline event log." | `evidence/04`, `05` (quarantine by rule) |
| 1:30-2:20 | Model page / champion vs baseline | "Chronological split with a 72-hour embargo. Six automated leakage tests plus a negative control gate training. Champion LightGBM: PR-AUC 0.546 vs 0.524 for logistic regression. Actionable recall 0.64 and median lead 38.9 hours. False alarms 0.13 per truck-week." | `evidence/07` table |
| 2:20-3:00 | Copilot `/copilot` | "Retrieval over the nine maintenance manuals with managed embeddings, answered by Claude on Model Serving, cited to section. Out-of-scope questions are declined. Evaluation: groundedness 0.89, correctness 0.94, six of six out-of-scope declined." | Ask "What should an operator do if brake temperature goes above 320 °C on a downhill?" then an out-of-scope question (crusher liner) |
| 3:00-3:40 | Ask Genie `/genie` | "The Genie Agent reads the same metric views. Eighteen of twenty benchmark questions match ground truth. The two misses are explained in the evidence." | Ask "Which pit had the highest unplanned downtime cost in November 2026?" |
| 3:40-4:20 | Lakebase write-back | "Planner decisions are written to Lakebase, the operational store, and land in Delta for audit. The round trip is tested in every run." | Record a decision on a truck, show it in history |
| 4:20-5:00 | Governance and cost | "Grants and tags are code. Thirty-two group grants are recorded as pending until account-level groups exist. Governance tax on run time is 15.6 %; the billing figure populates after lag. We report known gaps openly." | `evidence/13`; grant log status |

## C. Say this / show this (cheat sheet)

| Say this | Show this |
|---|---|
| "The USD figures are simulated and must be validated in the pilot." | Label on What-if and footer |
| "Physical availability is not utilization." | Metric definitions (`kpi_definitions.md`) |
| "The model is advisory. It does not replace inspections." | Alert wording "Schedule planned repair within 24 h" / "Inspect at next shift change" |
| "Sudden failures with no precursor are not predicted." | `model_card.md` §9 |
| "Historical risk scores are in-sample; only the test window is out-of-sample." | `model_card.md` §9 |
| "Copilot says not found when the manuals do not cover it." | Out-of-scope question on screen |
| "We are not claiming live CMMS integration; it is documented for the pilot." | `connectors/README.md` |

## D. Questions to expect during the demo

| Question | Short answer | Where |
|---|---|---|
| "Is this our data?" | No. Synthetic, fictional customer; pilot uses our historian and CMMS extracts. | `qa_bank.md` |
| "How much does it save?" | Simulated reference ~USD 807k per month; pilot will measure. | `business_case.md` §6 |
| "Why is one page slow?" | Truck Detail p95 is above target in the performance test (11.6 s); p50 is 0.6 s. Being fixed. | `evidence/14` |
