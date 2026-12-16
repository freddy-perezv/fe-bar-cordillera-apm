# Model card - Cordillera truck failure risk (72 h)

Model: `fe_bar_cordillera.ml.truck_failure_risk`. Champion at evidence time: **LightGBM, version 3** (alias `@champion`). Serving endpoint `apm-failure-risk`. Training data: **synthetic** (Cordillera Minerals, fictional).

## 1. Intended use

| Item | Statement |
|---|---|
| Purpose | Rank haul trucks by the probability of a major unplanned failure within 72 hours, so planners can schedule planned repair, inspection or PM earlier. |
| Users | Maintenance planners and reliability engineers, via the Control Tower, Truck Detail and Genie. |
| Decision | Advisory. An alert triggers planner review and optionally a planned repair or inspection. |
| Out of scope | Automatic work orders; safety-critical shutdown decisions; operator performance assessment; sites other than the described fleet; use on real customer data before pilot back-test. |

## 2. Data

| Item | Value |
|---|---|
| Source | Synthetic telemetry (5-min historian, 60 trucks, 180 days from 2026-06-18), synthetic CMMS work orders, synthetic failure events (200 major). |
| Aggregation | Hourly per truck (`silver.telemetry_clean` -> hourly means). |
| Label | `label = 1` if a major failure occurs in (t, t+72 h]. Major failures = corrective WOs with codes hydraulic_leak, cooling_degradation, transmission_wear, brake_fade. |
| Rows | Train 147,526 (8,367 positives); validation 40,072 (2,491); test 45,310 (2,964). |
| Ground truth | `ml.ground_truth` (precursor onset) is evaluation/simulation only and is never a feature. |

## 3. Features (58)

- 6 sensors x 9 = 54: coolant temperature, hydraulic pressure, transmission oil temperature, brake temperature, vibration RMS, fuel rate. Per sensor: rolling mean 1 h / 6 h / 24 h / 7 d; slope 24 h / 72 h; z-score 24 h / 6 h against the truck's own lagged 14-day baseline; 24 h mean minus 7 d mean.
- 4 context: `hours_since_pm`, `hours_since_corrective`, `loaded_frac_24h`, `payload_mean_24h`.
- Excluded: `obs_count_24h` (telemetry availability is an artefact of downtime, not a precursor). `sim_frailty_factor` is a simulation parameter and is not in features.
- Every feature is backward-looking (windows end at the scored hour).

## 4. Split and embargo

| Partition | Window | Notes |
|---|---|---|
| Train | up to 2026-10-06 00:00 | 110 days |
| Embargo | 73 h | >= 72 h label horizon |
| Validation | 2026-10-09 to 2026-11-08 | 30 days |
| Embargo | 73 h | |
| Test | 2026-11-11 onward | to data cut-off 2026-12-14 23:00 |

Chronological split only; no random shuffling.

## 5. Leakage tests

Run as a hard gate before any model is logged (`src/ml/leakage.py`; unit tests in `tests/test_leakage.py`). All pass in `evidence/07`.

| # | Test | Result |
|---|---|---|
| 1 | chronological_order (train < val < test) | pass |
| 2 | embargo_ge_label_horizon (gaps 73 h and 73 h >= 72 h) | pass |
| 3 | no_row_overlap between partitions | pass |
| 4 | no_target_or_truth_columns_in_features (forbidden names: label, hours_to_failure, next_failure_mode, split, failure_ts, precursor_onset_ts, lead_hours, precursor_strength) | pass, offending [] |
| 5 | future_perturbation: scale and noise all sensor values and WOs after a cut-off (7,244 rows checked) | pass, changed columns [] |
| 6 | label_definition (positives have failure in (0, 72 h]) | pass |
| - | Negative control: a deliberately future-looking feature must be detected | Unit test (`test_negative_control_detects_future_looking_feature`) |

## 6. Metrics: champion vs baseline

Test window = held-out chronological test. Threshold chosen on validation at 80 % precision, applied unchanged to test. Values from `evidence/07`.

| Metric | LightGBM champion (registry v3; challenger v5 has identical test metrics) | Logistic regression baseline (v6) |
|---|---|---|
| Test PR-AUC | **0.546** (0.545603 recomputed at scoring; 0.545611 in the training log) | 0.524 |
| Validation PR-AUC | 0.465 | 0.430 |
| Recall at 80 % precision (test, oracle threshold) | **0.470** | 0.365 |
| Alert threshold (validation) | 0.374 | 0.954 |
| Precision at threshold (test) | 0.819 | 0.831 |
| Recall at threshold (test) | 0.450 | 0.312 |
| Event recall (any alert up to 96 h before failure) | 0.881 (37 / 42) | 0.881 (37 / 42) |
| Actionable event recall (alert >= 24 h ahead) | **0.643** (27 / 42) | 0.452 |
| Median lead time | **38.9 h** | 24.4 h |
| False alarm rate per truck-week | 0.131 (38 false episodes of 78) | 0.127 (37 of 76) |

Reading: the LightGBM model earns its place on earlier warning (actionable recall and lead time). False alarm rates are similar. Test events are only 42, so confidence intervals are wide; none were computed.

Decision record: the challenger (v5) ties the current champion (v3) on test PR-AUC and recall@80 %P. The promotion rule requires strictly better (PR-AUC, then recall@80 %P), so **no promotion**. Endpoint unchanged on v3. The recomputed PR-AUC of the challenger (0.545603) differs from the training-log figure (0.545611) in the 5th decimal, due to recomputation at scoring time.

## 7. Operating threshold

| Item | Value |
|---|---|
| Threshold | 0.3737 (`alert_threshold` tag on champion) |
| Chosen on | Validation, to hit >= 80 % precision |
| Bands | high: score >= threshold; medium: >= half the threshold; low: otherwise |
| Action | High band -> recommended "Schedule planned repair within 24 h"; medium -> "Inspect at next shift change" (`src/jobs/06_batch_score.py`) |

## 8. Explainability

- Exact TreeSHAP contributions via LightGBM `pred_contrib` (log-odds). Top-3 drivers per truck per day stored in `gold.failure_risk_drivers` with plain-language text (`src/ml/explain.py`).
- Likely failure mode = mode implied by the strongest risk-raising sensor driver (hydraulic pressure -> hydraulic_leak; coolant -> cooling_degradation; transmission temperature or vibration -> transmission_wear; brake temperature -> brake_fade).
- Global importance (mean |SHAP| on test): vibration_mean_7d 0.103; hours_since_pm 0.098; brake_temp_mean_7d 0.066; hours_since_corrective 0.064; vibration_z_6h 0.057; hyd_press_mean_7d 0.053; vibration_dev_24h_vs_7d 0.052; coolant_dev_24h_vs_7d 0.045; coolant_mean_7d 0.044; trans_temp_mean_7d 0.044.
- Caveat: TreeSHAP shows what the model used, not causality. Drivers are explanations, not root causes.

## 9. Limitations

| Limitation | Detail |
|---|---|
| Synthetic data | Simulator sets failure rates, precursors and PM slippage. Real performance is unknown until back-test on customer data. |
| Sudden failures | ~12 % of failures have no precursor by design; the model cannot warn on them. Recall is capped accordingly. |
| Small test event count | 42 failure events in test; metrics are noisy. |
| In-sample historical scores | `gold.failure_risk_scores` scores every historical truck-hour with the current champion. Historical rows are in-sample for the training period; only the test window is out-of-sample. Do not present historical scores as forecasts. |
| False alarms | ~0.13 per truck-week; planners will see them. Actioning an alert costs an inspection (USD 600 assumption). |
| Calibration of What-if | Simulator defaults (event recall 0.60, false alarms 0.12) differ from the measured champion (0.64, 0.13). See §10. |
| Drift | June 2026 (partial month) showed moderate score drift (PSI 0.113). |
| Telemetry gaps | Downtime lowers telemetry; obs count is excluded to avoid learning downtime. |
| Language | Copilot and Genie are English and Spanish; model explanations are English. |

## 10. Known inconsistency to resolve before pilot readout

The What-if reference (`src/ml/whatif.py` `Baseline`, pinned by `tests/test_whatif.py`) uses event recall 0.60 and false alarms 0.12. The measured champion gives 0.643 and 0.131. The App's What-if page calibrates from `gold.model_performance_summary` (measured values), so on-screen USD can differ from the reference USD 807,372 per month. The smoke-test USD/yr 9,688,464 came from the default baseline. Action: align the reference or publish both.

## 11. Monitoring

| Signal | Rule | Owner / action |
|---|---|---|
| Monthly PSI on risk score | < 0.10 stable; 0.10-0.25 moderate (investigate); >= 0.25 significant (retrain review) | Reliability Engineering |
| Monthly PSI on 5 z-features | Same thresholds | Reliability Engineering |
| Quality gate | Any failed check blocks retraining | Data Platform |
| Champion vs challenger each run | Recomputed on current test window | Automatic |
| Alert precision and false-alarm rate in pilot | Tracked from `alert_acknowledgements` and decisions | Superintendent |

## 12. Retraining policy

- The e2e job retrains when the champion has no data cutoff or new silver data arrived after its cutoff (`quality_gate` decides `retrain`), or when `force_retrain=true`.
- Challenger = best validation PR-AUC among the new LightGBM and LR runs. Baseline = LR.
- Promotion requires the challenger to beat **both** the baseline and the current champion on the current test window (PR-AUC, then recall@80 %P). Ties are not promoted.
- Serving endpoint updates only on promotion.

## 13. Ethical, safety and governance notes

- Decision support only: alerts do not replace inspections, lock-out/tag-out, or the operator's judgement.
- Safety procedures from manuals stay authoritative; Copilot must cite passages and say "not found in manuals" when unsure.
- No individual operator performance is scored. Operator IDs are pseudonymised and masked.
- Synthetic data only; no real person, company or site is represented.
- Access controlled through Unity Catalog grants and row filters (see `governance.md`).
