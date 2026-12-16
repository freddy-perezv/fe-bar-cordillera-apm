# KPI definitions - Cordillera APM

All KPIs are defined once and read from governed objects. Executive and planner KPIs read the **metric views** (`apm_fleet_availability`, `apm_downtime_cost`); the App, the AI/BI dashboard and the Genie Agent use the same measures. Model KPIs read the champion's evaluation tables.

Currency: USD. Cost figures are **simulated, to be validated in pilot with customer baseline** (they use the assumptions in `config/business_assumptions.yml`).

Shorthand used below: `FAV` = `fe_bar_cordillera.gold.fleet_availability_daily`; `DCS` = `fe_bar_cordillera.gold.downtime_cost_by_site`.

## 1. Business KPIs

| # | KPI | Business formula | Governed object | SQL (reference) |
|---|---|---|---|---|
| 1 | **Fleet physical availability** | (calendar hours - planned down hours - unplanned down hours) / calendar hours | Metric view `apm_fleet_availability`, measure `Physical Availability` = `SUM(available_hours)/SUM(calendar_hours)` | `SELECT MEASURE(\`Physical Availability\`) FROM fe_bar_cordillera.gold.apm_fleet_availability WHERE \`Date\` > (SELECT max(date) FROM fe_bar_cordillera.gold.fleet_availability_daily) - INTERVAL 30 DAYS` |
| 2 | **Unplanned downtime hours / month** | Sum of unplanned down hours in the calendar month (corrective maintenance, truck in maintenance) | `apm_downtime_cost`, `Unplanned Down Hours` = `SUM(unplanned_down_hours)` | `SELECT \`Month\`, \`Pit\`, MEASURE(\`Unplanned Down Hours\`) FROM fe_bar_cordillera.gold.apm_downtime_cost GROUP BY ALL` |
| 3 | **USD cost of unplanned downtime** | Unplanned down hours x USD 3,500 per hour (assumption) | `apm_downtime_cost`, `Unplanned Downtime Cost USD` = `SUM(unplanned_downtime_cost_usd)`, built as `unplanned_down_hours * cost_per_hour` | `SELECT \`Pit\`, MEASURE(\`Unplanned Downtime Cost USD\`) FROM fe_bar_cordillera.gold.apm_downtime_cost WHERE \`Month\` >= DATE '2026-11-01' GROUP BY ALL` |
| 4 | **Total unplanned cost** (extra) | Downtime cost + corrective parts and labour of unplanned WOs | `Total Unplanned Cost USD` | As above, measure `Total Unplanned Cost USD` |
| 5 | **MTBF** (mean time between major failures) | Operating hours / major unplanned failures (operating = telemetry outside the parked zone) | `apm_fleet_availability` `MTBF Hours` = `SUM(operating_hours)/NULLIF(SUM(major_failures),0)` | `SELECT \`Pit\`, MEASURE(\`MTBF Hours\`) FROM fe_bar_cordillera.gold.apm_fleet_availability GROUP BY ALL` |
| 6 | **MTTR** (mean time to repair) | Downtime hours per major failure, failure-weighted | `apm_downtime_cost` `MTTR Hours` = `SUM(mttr_hours*major_failures)/SUM(major_failures where mttr not null)` | `SELECT \`Pit\`, MEASURE(\`MTTR Hours\`) FROM fe_bar_cordillera.gold.apm_downtime_cost GROUP BY ALL` |
| 7 | **PM compliance** | PMs executed within due date +/- 72 h / PMs due (overdue and still open count as non-compliant) | Gold `pm_compliance_weekly` (no metric view yet) | `SELECT pit_id, SUM(pm_on_time)/SUM(pm_due) AS pm_compliance FROM fe_bar_cordillera.gold.pm_compliance_weekly GROUP BY pit_id` |
| 8 | **Simulated USD avoided** | Per truck-day: P(failure in 72 h) x capture rate (0.70) x (unplanned cost - planned cost) - inspection cost (USD 600) | Column `usd_avoided_if_actioned` in `gold.failure_risk_scores`; metric question b11 in Genie | `SELECT SUM(usd_avoided_if_actioned) FROM fe_bar_cordillera.gold.failure_risk_scores WHERE is_latest AND alert` |
| 9 | **Tons delivered / utilization** (supporting) | Tons dumped at crushers; operating hours / available hours | `Tons Delivered`, `Utilization of Availability` | `MEASURE(\`Utilization of Availability\`)` |

Notes:
- Physical availability is **not** utilization. Availability = "not in maintenance". Utilization = "operating while available" (`operating / available`).
- Always compute ratios as ratio of sums. Averaging daily percentages is wrong (Genie instructions say the same).
- The `Month` dimension is the first day of the UTC month.

## 2. Model KPIs (champion, held-out test window)

Champion = LightGBM, registry `fe_bar_cordillera.ml.truck_failure_risk@champion` (version 3 at time of evidence). Threshold chosen on validation at 80 % precision, applied unchanged to test. Values from `evidence/07` and the `gold.model_performance_summary` table.

| # | KPI | Definition | Current value (synthetic test) | Computed in |
|---|---|---|---|---|
| 10 | **PR-AUC** | Average precision on hourly truck rows, label = major failure in (t, t+72 h] | 0.546 (test); validation 0.465 | `src/ml/metrics.py::pr_auc` |
| 11 | **Recall at 80 % precision** | Max recall over thresholds with precision >= 0.80 (oracle on test) | 0.470 | `threshold_at_precision` |
| 12 | **Median prediction lead time** | For each detected event: hours between first alert in the 96 h before failure and the failure; median over detected events | 38.9 h | `event_metrics` |
| 13 | **Actionable recall (>= 24 h)** | Failures with first alert >= 24 h ahead / failures evaluated | 0.643 (27 of 42 events) | `event_metrics` |
| 14 | **False alarm rate per truck-week** | Alert episodes (12 h merge gap) not followed by a failure within 72 h / truck-weeks scored | 0.131 (38 false episodes) | `event_metrics` |

Precision at the operating threshold on test is 0.82 and recall at threshold is 0.45 (`evidence/07`).

## 3. Pilot measurement KPIs

| # | KPI | Method | Status |
|---|---|---|---|
| 15 | **Planner time per work order** | **Baseline:** time-and-motion study, 30 WOs over 2 weeks, shadowing planners (start = alert or WO opened; end = WO scheduled in CMMS). **Pilot:** app audit timestamps: `ops.maintenance_actions.decided_at` minus the time the alert was first shown. Today the app does **not** log page-view or alert-first-shown timestamps, so the pilot measure needs an added event log. | **Not measured.** No baseline exists. |
| 16 | **Alert-to-decision latency** | `maintenance_actions.decided_at` - `failure_risk_scores.scored_hour_ts` | Computable from write-back once used by planners; currently only test rows (`evidence/11`). |
| 17 | **Decision acceptance rate** | Share of high-band alerts with decision `reschedule` or `approve` | Needs live decisions. |

## 4. Data health KPIs

| KPI | Definition | Current value (evidence) |
|---|---|---|
| Quarantine rate | Rows in `silver.telemetry_quarantine` / bronze rows | 0.172 % (`evidence/05`, gate threshold < 2 %) |
| Max expectation failure rate (telemetry) | Max over rules of failed / (passed + failed) | 0.079 % (`evidence/05`, gate threshold < 1 %) |
| Freshness | Hours since last write on each product table | < 0.2 h on the run (`evidence/05`, SLA 26 h) |
| Fleet completeness | Distinct trucks in silver telemetry | 60 (`evidence/05`) |

## 5. Glossary (mining vocabulary)

| Term (EN / ES) | Meaning in this product |
|---|---|
| **Haul cycle** | One load-haul-dump loop: shovel loading -> loaded haul road -> crusher dump -> empty haul road. Counted as `haul_cycles` (crusher dump events). Telemetry `zone` values: shovel_queue, shovel_loading, haul_road_loaded, crusher_dump, haul_road_empty, parked. |
| **Physical availability** / **disponibilidad física (DF)** | Share of calendar time a truck is *not in maintenance*. Measures reliability of the machine. |
| **Utilization of availability** / **utilización (UEBD)** | Operating hours / available hours. Measures how much of the available time is used. |
| **Rajo / tajo** | Open pit (here PIT_NORTE, PIT_SUR, PIT_ESTE). |
| **CAEX** | Camión de extracción: haul truck. The product's assets are CAEX-class ultra-class trucks. |
| **MTBF** | Mean time between failures (operating hours per major failure). |
| **MTTR** | Mean time to repair (downtime hours per failure). |
| **PM compliance** / **cumplimiento PM** | Share of preventive services done within the on-time window. |
| **Major failure / falla mayor** | Unplanned corrective WO with a major failure code (hydraulic leak, cooling degradation, transmission wear, brake fade). |
| **Minor failure** | Unplanned corrective WO with a minor code (tire cut, electrical fault, sensor fault, etc.). Not in the ML label. |
| **Planned vs unplanned** | Planned = scheduled PM or planned repair; unplanned = corrective work that stops the truck without notice. |
| **Alert / alerta** | Model risk score at or above the operating threshold (80 % precision). |
| **Shovel / pala** | Loading machine (4 in the fleet). |
| **Primary crusher / chancador primario** | Where haul trucks dump ore (2 in the fleet). |

## 6. Simulated value KPI

| KPI | Formula | Label |
|---|---|---|
| USD impact per month (What-if) | (status-quo total cost - scenario total cost) per month, from `src/ml/whatif.py` | simulated, to be validated in pilot with customer baseline |
| Failures avoided per month | Expected failures at OEM interval - expected failures at scenario + failures avoided | simulated |
