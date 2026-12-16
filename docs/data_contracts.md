# Data contracts - Cordillera APM

Scope: the main tables of the product. Types are taken from the pipeline code (`src/pipelines/transformations/*.py`) and job notebooks. Types marked `(inferred)` come from pandas or Spark writes without an explicit schema and should be confirmed with `DESCRIBE TABLE`.

Freshness SLA for every product table: **26 h** (daily job, `src/jobs/10b_monitor_refresh.py`). Bronze-to-silver propagation: **<= 1 h** (quality gate). Owners are teams: **Data Platform** (bronze/silver pipeline) and **Reliability Engineering** (gold, ML, ops content). The bundle tag `owner=reliability-engineering` is the product owner.

Consumers: App = Control Tower (AppKit), Genie = Genie Agent, DASH = AI/BI dashboard, AUD = internal audit.

## 1. Bronze (raw, append-only, Auto Loader)

### bronze.telemetry_raw
| Item | Value |
|---|---|
| Grain | One historian sample per truck per 5 min, as sent by gateway |
| Primary key | none (append-only); logical key `truck_id, event_ts` |
| Source | Landing volume `telemetry/` (parquet, daily) |
| Columns | truck_id STRING; engine_coolant_temp_c DOUBLE; hydraulic_pressure_bar DOUBLE; transmission_oil_temp_c DOUBLE; brake_temp_c DOUBLE; vibration_rms DOUBLE (mm/s); payload_tons DOUBLE; speed_kph DOUBLE; fuel_rate_lph DOUBLE; pit_id STRING; zone STRING; lat DOUBLE; lon DOUBLE; shift_id STRING; operator_id STRING (pseudonymised); temp_unit STRING (C or F); pressure_unit STRING (bar or psi); event_ts STRING (ISO-8601 with offset); _rescued_data STRING; _ingest_ts TIMESTAMP; _source_file STRING |
| Quality | `has_rescued_data_empty` (warn; 2,878,001 passed, 0 failed in evidence) |
| Owner / consumers | Data Platform / silver only |

### bronze.cmms_work_orders_raw
| Item | Value |
|---|---|
| Grain | One CMMS work-order row per extract (dedup happens in silver) |
| Source | Landing `cmms/` CSV weekly extracts (simulated CMMS) |
| Columns | wo_id STRING; truck_id STRING; wo_type STRING (preventive, corrective, inspection); priority INT; status STRING; failure_code STRING; parts_cost_usd DOUBLE; labor_hours DOUBLE; opened_ts STRING; closed_ts STRING; due_ts STRING; causes_downtime BOOLEAN; planned BOOLEAN; crew_id STRING; _rescued_data STRING; _ingest_ts; _source_file |
| Owner / consumers | Data Platform / silver only |

### bronze.fleet_registry_raw, bronze.pit_geometry_raw, bronze.operators_shifts_raw
Auto Loader CSV/JSON as-is with `_ingest_ts`, `_source_file`. Consumers: silver only.

## 2. Silver (cleaned, conformed, expectation-checked)

### silver.telemetry_clean
| Item | Value |
|---|---|
| Grain | Truck x UTC event timestamp (after dedup on `truck_id, event_ts`) |
| Primary key | `truck_id, event_ts` |
| Columns | truck_id STRING (T001-T060); event_ts TIMESTAMP (UTC); event_date DATE; pit_id STRING; zone STRING (shovel_queue, shovel_loading, haul_road_loaded, crusher_dump, haul_road_empty, parked); engine_coolant_temp_c DOUBLE (degC); hydraulic_pressure_bar DOUBLE (bar); transmission_oil_temp_c DOUBLE (degC); brake_temp_c DOUBLE (degC); vibration_rms DOUBLE (mm/s); payload_tons DOUBLE (t); speed_kph DOUBLE (km/h); fuel_rate_lph DOUBLE (L/h); lat, lon DOUBLE; shift_id STRING; operator_id STRING (**masked**); source_unit_system STRING; _ingest_ts |
| Quality rules (`dq_rules.py`, drop) | valid_truck_id, valid_event_ts, coolant_in_range (-20..130 degC), hydraulic_in_range (20..400 bar), transmission_in_range (-20..160), brake_in_range (-20..600), vibration_in_range (0..50), payload_in_range (0..400 t), speed_in_range (0..80 km/h) |
| Row filter / mask | Row filter `ops.pit_row_filter` on `pit_id`; mask `ops.mask_operator_id` on `operator_id` |
| Evidence | 2,866,528 rows in pipeline expectation log; 2,861,589 in the gate's table count (see evidence README gaps) |
| Consumers | Gold (availability, PM, health), ML features, App truck positions and telemetry |

### silver.telemetry_quarantine
| Item | Value |
|---|---|
| Grain | Telemetry row that failed >= 1 rule |
| Columns | same as telemetry_normalized + `failed_rules` ARRAY<STRING>, `quarantined_at` TIMESTAMP |
| Evidence | Failed rows by rule: hydraulic 2,254; coolant 1,233; payload 917; valid_truck_id 541 (`evidence/05`) |
| Consumers | Auditors (SELECT), App governance page, DQ root-cause |

### silver.fleet_registry
| Item | Value |
|---|---|
| Grain / PK | One row per truck; `truck_id` |
| Columns | truck_id STRING; pit_id STRING; model_class STRING; commissioning_year INT; sim_frailty_factor DOUBLE (simulation only; not a feature) |
| Quality | `valid_truck_id` (drop) - 60 rows pass |

### silver.work_orders_clean
| Item | Value |
|---|---|
| Grain / PK | One row per work order; `wo_id` (latest extract wins) |
| Columns | wo_id; truck_id; pit_id (from registry); wo_type; priority INT; status STRING (scheduled, in_progress, closed); failure_code STRING (lowercase); failure_class STRING (major, minor, null); parts_cost_usd DOUBLE; labor_hours DOUBLE; opened_ts TIMESTAMP; closed_ts TIMESTAMP; due_ts TIMESTAMP; duration_hours DOUBLE; causes_downtime BOOLEAN; planned BOOLEAN; crew_id STRING; _ingest_ts |
| Quality - drop | valid_wo_id, valid_truck_id, valid_wo_type (preventive, corrective, inspection), non_negative_cost, valid_opened_ts |
| Quality - warn | closed_after_opened; closed_status_has_close_ts |
| Evidence | 4,817 rows, 0 dropped, all warnings 0 |
| Row filter | `ops.pit_row_filter` on pit_id |
| Consumers | Gold, ML labels/features, planners (SELECT), App Work Orders page |

### silver.failure_events  (ML LABEL SOURCE - not a feature)
| Item | Value |
|---|---|
| Grain / PK | One major unplanned failure; `failure_id` (= wo_id) |
| Columns | failure_id; truck_id; pit_id; failure_mode STRING; failure_ts TIMESTAMP; return_to_service_ts TIMESTAMP; downtime_hours DOUBLE; parts_cost_usd DOUBLE; labor_hours DOUBLE |
| Quality | `failure_has_timestamp` (**fail pipeline**). 200 rows in evidence. |
| Consumers | Gold (MTBF/MTTR), ML label and evaluation, App |

### silver.operators_shifts
Grain: shift x truck. Columns: shift_id, shift_date DATE, shift, pit_id, truck_id, operator_id (masked), crew. Quality: dedup on (shift_id, truck_id).

### silver.pit_geometry
Grain: one GeoJSON feature. Columns: feature_id, feature_type, name, pit_id, bench_elevation_m DOUBLE, geometry_type, geometry_json STRING. Consumers: App map.

## 3. Gold (business KPIs and model outputs)

### gold.fleet_availability_daily
| Item | Value |
|---|---|
| Grain / PK | Truck x UTC day |
| Columns | date DATE; truck_id; pit_id; calendar_hours DOUBLE (24); planned_down_hours DOUBLE; unplanned_down_hours DOUBLE; available_hours DOUBLE; physical_availability DOUBLE (0..1); operating_hours DOUBLE; tons_delivered DOUBLE (t); haul_cycles BIGINT; major_failures BIGINT |
| Quality | `availability_between_0_and_1` (warn). Evidence: 10,800 rows, 0 failed |
| Freshness | 26 h |
| Consumers | Metric view `apm_fleet_availability`, `apm_downtime_cost` inputs, Genie, dashboard |

### gold.downtime_cost_by_site
| Item | Value |
|---|---|
| Grain / PK | Pit x UTC month |
| Columns | month DATE; pit_id; trucks BIGINT; calendar_hours; planned_down_hours; unplanned_down_hours; physical_availability; operating_hours; tons_delivered; major_failures; mtbf_hours DOUBLE; mttr_hours DOUBLE; unplanned_downtime_cost_usd DOUBLE (simulated); parts_cost_usd; labor_cost_usd; unplanned_repair_cost_usd; total_unplanned_cost_usd; assumed_cost_per_hour_usd (= 3500) |
| Consumers | Metric view `apm_downtime_cost`, Genie b02/b09/b20 |

### gold.pm_compliance_weekly
| Item | Value |
|---|---|
| Grain / PK | ISO week of due date x pit |
| Columns | week_start DATE; pit_id; pm_due BIGINT; pm_on_time BIGINT; pm_not_on_time; pm_overdue_open; pm_compliance DOUBLE; avg_delay_days DOUBLE |
| Rule | On time = executed within due +/- 72 h |

### gold.truck_health_snapshot
| Item | Value |
|---|---|
| Grain / PK | One row per truck (`truck_id`), as of latest telemetry |
| Columns | truck_id; pit_id; model_class; commissioning_year; snapshot_date DATE; last_seen_ts; current_status STRING (down_unplanned, down_planned, not_reporting, operating); coolant_24h_c, coolant_delta_c; hyd_press_24h_bar, hyd_press_delta_bar; trans_temp_24h_c, trans_temp_delta_c; brake_temp_24h_c, brake_temp_delta_c; vibration_24h_rms, vibration_delta_rms; fuel_rate_24h_lph; loaded_payload_24h_t; last_pm_ts; next_pm_due_ts; hours_since_pm DOUBLE; pm_overdue_days DOUBLE; open_work_orders BIGINT; highest_open_priority INT; availability_30d DOUBLE; operating_hours_30d; major_failures_180d BIGINT; mtbf_hours DOUBLE |
| Quality | `one_row_per_truck` (**fail pipeline**). Evidence: 60 rows |
| Note | Use `current_status` enumerated values exactly (see Genie benchmark b13 in `evidence/10`) |

### gold.failure_risk_scores
| Item | Value |
|---|---|
| Grain / PK | Truck x score_date (end-of-day state) |
| Columns | truck_id; score_date DATE; pit_id; scored_hour_ts TIMESTAMP; risk_score DOUBLE (P(major failure within 72 h)); max_risk_score_day DOUBLE; risk_band STRING (high, medium, low); alert BOOLEAN; alert_threshold DOUBLE; likely_failure_mode STRING; expected_unplanned_cost_usd DOUBLE (simulated); usd_avoided_if_actioned DOUBLE (simulated); recommended_action STRING; priority_rank INT (latest day only); is_latest BOOLEAN; actual_failure_within_72h INT (null for last 72 h); model_version STRING |
| Consumers | App queue, Genie b03/b04/b10/b11, synced to Lakebase, PSI monitor |

### gold.failure_risk_drivers
| Item | Value |
|---|---|
| Grain / PK | Truck x score_date x driver_rank (1-3) |
| Columns | truck_id; score_date; driver_rank INT; pit_id; feature STRING; feature_label STRING; unit STRING; feature_value DOUBLE; shap_value DOUBLE (log-odds); direction STRING (raises_risk / lowers_risk); explanation STRING; risk_score DOUBLE; is_latest BOOLEAN; model_version STRING |

### gold.model_performance_summary
One row: champion test metrics (`test_pr_auc`, `test_recall_at_80_precision`, `event_recall`, `actionable_event_recall_24h`, `median_lead_time_hours`, `false_alarm_rate_per_truck_week`, `test_events_evaluated`, `mlflow_run_id`). Consumers: App What-if calibration (`whatif_baseline`), dashboard page 2.

### gold.maintenance_knowledge_chunks and gold.maintenance_knowledge_index
| Item | Value |
|---|---|
| Chunks grain | One section chunk of a manual, or one closed major WO |
| Columns | chunk_id STRING (PK); source_type (manual, work_order); doc_id; doc_file; doc_title; section; section_number; content STRING; updated_at TIMESTAMP |
| Index | AI Search Delta Sync; `primary_key=chunk_id`; embeddings `databricks-gte-large-en`; triggered sync |

### gold.knowledge_docs (UC Volume)
Published copies of the 9 manuals for citation links.

## 4. ML

### ml.truck_features_hourly
| Item | Value |
|---|---|
| Grain / PK | Truck x hour (`truck_id, hour_ts`) |
| Columns | 58 feature columns (54 sensor features: 6 sensors x 9 stats; 4 context: hours_since_pm, hours_since_corrective, loaded_frac_24h, payload_mean_24h) - full list `src/ml/features.py::feature_columns()`; `obs_count_24h` (monitoring only, not a feature); `label` INT; `hours_to_failure` DOUBLE; `next_failure_mode` STRING; `split` STRING (train, val, test, embargo) |
| Quality | Leakage suite (6 tests); feature time windows backward-looking |

### ml.risk_scores_hourly
Grain: truck x hour. Champion output: `risk_score`, `risk_band`, `likely_failure_mode`, top-3 `driver_N`, `driver_N_shap`, `driver_N_value`, `model_kind`, `model_version`.

### ml.risk_score_drift_monthly
Grain: month. Columns: month, baseline_month, n, psi_risk_score DOUBLE, mean_risk_score, psi_<feature> DOUBLE (5 features), status STRING (stable < 0.10, moderate 0.10-0.25, significant >= 0.25).

### ml.global_feature_importance, ml.genie_benchmark_results, ml.rag_eval_results
Model and evaluation tables; result tables for `evidence/07`, `10`, `09`.

## 5. Ops (operational and governance evidence)

| Table | Grain / PK | Key columns | Owner / writer |
|---|---|---|---|
| ops.planner_pit_assignments | principal x pit | principal, pit_id, assigned_at | Data Platform (bootstrap) |
| ops.data_health_checks | check x run | check, value (STRING), rule, pass, checked_at | Quality gate + monitor job |
| ops.dq_expectation_results | dataset x expectation | passed_records, failed_records, failure_rate, measured_at, gate_run_id | Quality gate |
| ops.governance_grant_log | principal x securable x privilege | status (granted / principal_does_not_exist / error) | apply_governance |
| ops.governance_cost_report | category | dbus, usd_list, share_of_total, method | governance_cost |
| ops.run_evidence | evidence_key x run | payload_json | Every job task |
| ops.maintenance_actions (Lakebase, `_history` in Delta) | action_id BIGSERIAL PK | truck_id, score_date, decision (approve, reschedule, defer), reason_code, comment, scheduled_for, risk_score, usd_avoided_estimate, model_version, decided_by, decided_at, source, is_test | App (write-back) |
| ops.scenarios (Lakebase) | scenario_id PK | name, pm_interval_days, availability_target, alert_threshold, inputs/results JSONB, expected_failures_avoided, usd_impact, created_by | App |
| ops.alert_acknowledgements (Lakebase) | ack_id PK | truck_id, score_date, risk_band, note, acknowledged_by, acknowledged_at, is_test | App |
| ops.truck_health_snapshot / failure_risk_scores / failure_risk_drivers (Lakebase synced) | same as gold | - | Synced tables, SNAPSHOT policy |

## 6. Source-to-bronze mapping for CMMS (future Lakeflow Connect)

Documented only (`connectors/cmms_sqlserver.lakeflow_connect.yml`, `connectors/README.md`). Source table and column names below are **proposed**; the customer CMMS schema is unknown in this build. Silver keeps the same contract; only the bronze source changes.

| Source (SQL Server `cmms_prod.dbo`) | Destination bronze table | Mapping to silver contract |
|---|---|---|
| `work_orders` | `bronze.cmms_work_orders_cdc` | `wo_id` -> wo_id; `asset_id` -> truck_id (asset-to-truck map, proposed); `wo_type`; `priority`; `status`; `failure_code`; `parts_cost_usd`; `labor_hours`; `opened_ts`; `closed_ts`; `due_ts`; `causes_downtime`; `planned`; `crew_id` |
| `work_order_tasks` | `bronze.cmms_work_order_tasks_cdc` | Task-level labour (optional for labor_hours roll-up) |
| `failure_codes` | `bronze.cmms_failure_codes_cdc` | Lookup to normalise `failure_code` (lowercase) |
| `assets` | `bronze.cmms_assets_cdc` | Source for `fleet_registry` (truck_id, pit_id, model_class, commissioning_year) |

CDC: SCD type 1 at bronze (silver keeps current WO state; history via Delta time travel). Change Tracking must be enabled on the four source tables.
