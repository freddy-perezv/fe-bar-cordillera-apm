# Runbook - Cordillera APM

Operational guide for the Cordillera APM product (synthetic data, fictional customer). Commands assume the OAuth CLI profile used by the Makefile (`fe-bar-personal`). Do not run deployment commands against a customer workspace without change approval.

## 1. Schedules

| Job / pipeline | Trigger | Status | Duration (evidence run) |
|---|---|---|---|
| `job_apm_end_to_end` | Cron `0 0 6 * * ?` America/Santiago | **PAUSED** (demo) | 16.4 min |
| `job_apm_governance` | Child job of e2e (`monitor_refresh` task) or run standalone | On demand | 3.5 min |
| `pl_apm_medallion` | Triggered from e2e (`run_medallion_pipeline`, not continuous) | Via job | 1.9 min |
| Synced tables to Lakebase | Each e2e run (`sync_to_lakebase`), SNAPSHOT policy | Via job | 1.6 min |
| AI Search index sync | Each e2e run (`rag_index_refresh`) | Via job | 0.5 min |
| Dashboard / Genie | Live; no schedule | - | - |

Resume the schedule when the pilot starts: set `pause_status: UNPAUSED` in `resources/jobs.yml`, then `databricks bundle deploy`.

## 2. SLAs

| Measure | SLA | Check (where) |
|---|---|---|
| Data freshness, 5 product tables | Last write <= 26 h | Job 10b -> `ops.data_health_checks` |
| Bronze to silver propagation | <= 1 h | Quality gate |
| Telemetry volume (last full day) | Within +/-20 % of trailing mean | Job 10b |
| Pipeline update recency | Last successful update <= 26 h | Quality gate |
| Quarantine rate | < 2 % of bronze rows | Quality gate |
| Max expectation failure rate (telemetry rule) | < 1 % | Quality gate |
| App page latency (p95, warm) | 2 s target | `evidence/14` (see gap) |
| Serving endpoint latency | Single-row score ~130 ms round-trip in smoke test (523 ms cold in `evidence/07`) | `evidence/07`, `12` |

## 3. Alerts

| Alert | Trigger | Recipient / channel | Response |
|---|---|---|---|
| Job failure | Any task fails in `job_apm_end_to_end` or `job_apm_governance` (`on_failure`) | `notification_email` variable | Section 4.1 |
| Pipeline update failure | `on-update-failure`, `on-update-fatal-failure`, `on-flow-failure` on `pl_apm_medallion` | Same email | Section 4.2 |
| Quality gate failure | Gate raises, ML stage blocked | Job failure email | Section 4.3 |
| PSI threshold | Monthly PSI >= 0.10 (moderate) or >= 0.25 (significant) | `ml.risk_score_drift_monthly` status; reviewed in Governance page | Section 4.6 |
| Freshness / volume SLA | Check value fails | `ops.data_health_checks` (pass = false); Governance page | Section 4.2 |
| Lakehouse monitor or anomaly detection | Monitor refresh error | `ops.run_evidence` (monitor_refresh payload) | Re-run job 10b |

## 4. On-call steps and recovery playbooks

### 4.1 Job failed
1. Open the run; find the first failed task (`databricks jobs get-run <run_id>`).
2. Read the task output (notebook) and `ops.run_evidence` for the key of that task.
3. Fix the cause (data, permissions, endpoint state). Then repair the run from the failed task in the Jobs UI, or run `databricks bundle run job_apm_end_to_end --params force_retrain=false`.
4. Record the run id and cause in the pilot log.

### 4.2 Pipeline or freshness SLA failed
1. Check the pipeline event log for the failing expectation (`event_log('<pipeline id>')`).
2. Quarantine rules: a spike in quarantined rows usually means sensor or gateway faults (unit switches, lost truck tags). Inspect `silver.telemetry_quarantine` by `failed_rules`.
3. If the source landing files are late, wait for landing; the next run catches up (Auto Loader).

### 4.3 Quality gate failed (ML blocked)
1. Read the failed check in the task output (`FAIL ...` lines) and `ops.data_health_checks`.
2. Typical causes: silver volume < 2 M rows, fewer than 60 trucks reporting, orphan work orders, quarantine rate >= 2 %.
3. Do not force training to bypass the gate. Fix the data, then re-run.

### 4.4 Full refresh of the pipeline (caveat)
- The job runs the pipeline with `full_refresh: false`. Do not full-refresh casually.
- Caveat with Auto Loader: a full refresh of a streaming bronze table re-ingests from the landing volume and resets Auto Loader state. Silver and gold are rebuilt from that output; the run is long, changes row counts during the rebuild, and may trigger downstream steps (metric views, synced tables, scores).
- Preferred order: (1) confirm landing files are intact and not deleted; (2) refresh only the affected silver/gold datasets; (3) re-run `job_apm_end_to_end` with `force_retrain=false`; (4) run `sync_to_lakebase` and confirm row counts (`evidence/11` format).
- If a bronze full refresh is unavoidable, pause the schedule, record the run and plan the synced-table resync (4.5).

### 4.5 Synced table resync (Lakebase)
1. Confirm the UC gold table has the expected row count (`SELECT count(*) FROM fe_bar_cordillera.gold.<table>`).
2. Re-run task `sync_to_lakebase`: repair the run from that task in the Jobs UI, or run the job again. The task starts a synced-table update (`start_update`), waits for ONLINE, and checks row counts.
3. Verify counts match (60 / 10,751 / 32,253 at evidence time) and the write-back round trip passes.

### 4.6 Serving endpoint rollback (`apm-failure-risk`)
The endpoint serves a model **version**, and the `@champion` alias points to the same version.
1. Identify the previous good version: `MlflowClient().get_model_version_by_alias(MODEL, ...)` history, or the `champion` tag `promoted_by_job_run`.
2. Point the alias back: `client.set_registered_model_alias("fe_bar_cordillera.ml.truck_failure_risk", "champion", "<previous_version>")`.
3. Update the endpoint to that version with the SDK (`WorkspaceClient().serving_endpoints.update_config`, served entity `entity_version=<previous_version>`), the same call the register job makes.
4. Confirm `GET` endpoint state READY and a sample score. Note: batch scores in `gold.failure_risk_scores` must be recomputed (`batch_score` task) after a rollback.
5. Record the rollback in the decision log.

### 4.7 App redeploy
1. `databricks bundle deploy` (updates app config, resources and grants).
2. `databricks bundle run control_tower` (rolls out the app from the synced source; same as `make app`).
3. Smoke test: `python scripts/app_smoke_test.py` (31 checks at evidence time).

### 4.8 Lakebase permission issues
| Symptom | Check | Fix |
|---|---|---|
| App gets permission denied on ops tables | `SELECT` / `INSERT` grants on `ops.*` for the app service principal | Re-run `sync_to_lakebase` grants step (it grants USAGE on schema, SELECT on snapshot tables, SELECT/INSERT/UPDATE on write-back tables and sequences) |
| Grant step says app SP role not present | `pg_roles` has no row for the SP id | The role appears when the app's postgres resource is bound (deploy the app first), then re-run the grant step |
| Connection fails | Endpoint state; OAuth credential generation | Re-run the job (credentials are generated per run; no password to rotate) |
| Synced table stuck | `detailed_state`, pipeline id | Section 4.5 |

### 4.9 Model or Copilot outage
- Copilot shows "Copilot unavailable" when the LLM endpoint fails (HTTP 502). Check the `databricks-claude-sonnet-5-5` endpoint state; other pages keep working.
- AI Search: check the endpoint is ONLINE and run `rag_index_refresh`.
- Genie: check the Genie space exists with the title "Cordillera APM Genie Agent" and the warehouse is running.

## 5. Cost controls

| Control | Setting | Where |
|---|---|---|
| Warehouse auto-stop | 10 min, 2X-Small, min=max=1 | `resources/infra.yml` |
| Serving scale-to-zero | Enabled | Job 05 |
| Lakebase | Autoscaling project; scale-to-zero is project default (confirm) | `resources/infra.yml` |
| Schedule | Paused for demo; unpause only in pilot | `resources/jobs.yml` |
| AI Search endpoint | Largest fixed cost; delete the index/endpoint at pilot end if not used | Job 11 / bundle |
| Governance tax | Monitor run-time proxy (15.6 % at evidence time) and billing once populated | Job 10d |
| Notifications | Failure emails only; no per-run success emails | Bundle |

## 6. Routine checks (weekly during pilot)

- Review `ops.data_health_checks` for failed rows.
- Review the monthly PSI status.
- Check the governance grant log for `principal_does_not_exist` entries and close them once groups exist.
- Check `system.billing.usage` for the product tags and record the governance share.
- Review write-back history (`ops.maintenance_actions_history`) for decisions and test rows (`is_test = true` rows should not appear in pilot reporting).
