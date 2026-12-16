# Governance - Cordillera APM

Catalog `fe_bar_cordillera` (Unity Catalog). Synthetic data for a fictional customer. Governance is code: `src/governance/governance.yml`, `src/governance/metric_views/*.sql`, `src/jobs/00_uc_bootstrap.py`, `src/jobs/10a_apply_governance.py`.

## 1. Catalog and schema layout

| Schema | Layer | Contents | Default sensitivity (tag) | Classification (tag) |
|---|---|---|---|---|
| `bronze` | Raw | Auto Loader tables, landing volume | medium | internal |
| `silver` | Clean | Telemetry, work orders, failure events, quarantine | medium | internal |
| `gold` | KPIs | Availability, cost, PM, snapshots, risk scores, metric views, knowledge index | low | internal |
| `ml` | Models | Features, risk scores, drift, eval tables, registered model `truck_failure_risk`, volume `ground_truth` | low | internal |
| `ops` | Operations | Planner assignments, row filter and mask functions, DQ results, grant log, cost report, write-back history | medium | confidential |

Catalog tags: `domain=apm`, `project=cordillera_apm`, `owner=reliability-engineering`, `cost_center=engineering`, `env=dev`, `data_classification=internal`.

Ground truth volume `ml.ground_truth` (simulated precursor onset) is **evaluation only, never a feature**.

## 2. Naming conventions

See `architecture.md` §4. Governance-relevant rules: tags are snake_case keys; sensitivity values are `high | medium | low`; `cost_center` must be a governed value (`engineering`).

## 3. Tags

| Scope | Tags | Source |
|---|---|---|
| Schema and tables | Common tags + layer tags (layer, data_classification, sensitivity) | `layer_tags`, applied by job 10a |
| Columns | `sensitivity`, `data_classification`, `pii_type` on `operator_id` (high / confidential / pseudonymized_operator_id) and `lat`, `lon` (medium / geo_coordinates) | `column_tags` |
| Metric views | Comments and synonyms (EN/ES) in YAML | `apm_*.sql` |

**Tag policy constraint.** The metastore enforces governed tag policies: `cost_center` must be in the allowed set (we use `engineering`), `sensitivity` must be `high | medium | low`, and `data_classification` must be `public | internal | confidential | restricted`. Product cost attribution therefore uses the free-form `project` tag because `cost_center` values are restricted.

Coverage is measured by job 10a (tables tagged/commented per schema). Those counts are in its run evidence; the grant and tag coverage figures are not part of `evidence/`, so treat them as unverified in this repo.

## 4. RBAC grant matrix

Groups must be **account-level** groups. Unity Catalog cannot grant to workspace-local groups.

| Group | Catalog | Gold | Silver | Ops | ML | Notes |
|---|---|---|---|---|---|---|
| `apm_engineers` | USE CATALOG | USE SCHEMA, SELECT | USE SCHEMA, SELECT (bronze too) | USE SCHEMA, SELECT | USE SCHEMA, SELECT, CREATE TABLE, CREATE MODEL, EXECUTE | Full read incl. raw; can register models |
| `apm_planners` | USE CATALOG | USE SCHEMA, SELECT | USE SCHEMA; SELECT on `telemetry_clean`, `work_orders_clean` | USE SCHEMA, SELECT | - | Row filter by assigned pit |
| `apm_executives` | USE CATALOG | USE SCHEMA, SELECT | - | - | - | Governed KPIs only |
| `apm_auditors` | USE CATALOG | USE SCHEMA, SELECT | USE SCHEMA; SELECT on `telemetry_quarantine` | USE SCHEMA, SELECT | - | No raw telemetry |
| App service principal | USE CATALOG | USE SCHEMA, SELECT | USE SCHEMA; SELECT on 5 silver tables | USE SCHEMA, SELECT | USE SCHEMA, SELECT; EXECUTE on 2 functions | Read-only on what the app shows |

Grant volume: 32 group grants (4 groups) and 15 app grants.

**Gap (documented).** The four groups do not exist at account level in the current workspace. Job 10a therefore records each of the 32 group grants as `principal_does_not_exist` in `ops.governance_grant_log` rather than skipping them silently. Grants apply once the groups are created at account level (pilot week 1). The app's service-principal grants are applied at runtime; the Lakebase service-principal grants were confirmed (`evidence/11`), the Unity Catalog app-grant log is not in `evidence/`.

## 5. Row filter and column mask

Functions are created in `src/jobs/00_uc_bootstrap.py` in schema `ops`:

| Function | Type | Behaviour | Applied to |
|---|---|---|---|
| `ops.pit_row_filter(p_pit_id)` | Row filter | Engineers, executives, auditors: all pits. Planners: only pits in `ops.planner_pit_assignments` for `current_user()`. Other principals: TRUE (see caveat) | `silver.telemetry_clean`, `silver.work_orders_clean` (`ON (pit_id)`) |
| `ops.mask_operator_id(operator_id)` | Column mask | Engineers and planners see the pseudonymised ID; others see `OP-******` | `silver.telemetry_clean.operator_id`, `silver.operators_shifts.operator_id` |

Caveats to fix before a customer pilot:
1. **Fail-open default.** The row filter returns TRUE for principals that are in none of the groups. A principal with no group membership sees all pits. Recommended: fail closed (return FALSE) once groups exist.
2. **Bronze raw is tagged, not masked.** `bronze.telemetry_raw.operator_id` carries a sensitivity tag but no mask. Protection relies on grants: only engineers have bronze SELECT.
3. Operator IDs are already pseudonymised upstream (`pseudonymize()` in `src/data_gen/fleet.py`); there are no real names in the data.

## 6. Data quality and monitoring

| Control | Mechanism | Evidence |
|---|---|---|
| Named expectations | `dq_rules.py` (drop / warn / fail) in the pipeline | `evidence/04`: 21 expectation rows; non-zero failures only on telemetry rules (coolant, hydraulic, payload, valid_truck_id) |
| Quarantine | `silver.telemetry_quarantine` with `failed_rules` | `evidence/05`: 2,254 hydraulic, 1,233 coolant, 917 payload, 541 truck-id failures |
| Quality gate | Job task `quality_gate` blocks ML on failed SLA checks | `evidence/05` all 9 checks pass |
| Lakehouse monitors | Data quality monitor refresh on `silver.telemetry_clean` (time series, daily), `gold.fleet_availability_daily` (snapshot), `gold.failure_risk_scores` (weekly) | `evidence/05` refresh queued |
| Anomaly detection | Schema-level anomaly detection on silver and gold | `evidence/05`: enabled |
| Freshness / volume SLAs | 26 h freshness on 5 tables; daily volume within +/-20 % of trailing mean | `evidence/05`: all pass |
| Drift (PSI) | Monthly PSI of the risk score and 5 z-features vs first full month. <0.10 stable, 0.10-0.25 moderate, >=0.25 significant | `ml.risk_score_drift_monthly`; June (partial month) moderate 0.113 |
| Model leakage | Six tests + negative control, hard gate in training | `evidence/07` |

## 7. Lineage

Lineage export (job 10c) writes the table-level chain. Evidence `06_lineage_gold_fleet_availability.json` shows, for `gold.fleet_availability_daily`: silver fleet registry, work orders, failure events and telemetry feed it; silver telemetry from bronze telemetry_raw; work orders from bronze CMMS raw; failure events from silver work orders. Column-level lineage is not exported.

## 8. Credentials and access

| Item | Current design |
|---|---|
| Authentication | OAuth only. The CLI uses an OAuth profile; the app and jobs run under service principals. No personal access tokens in code. |
| App identity | Databricks App with its own service principal; every resource is bound with least privilege (`resources/apps.yml`: vector index SELECT, warehouse CAN_USE, Genie CAN_RUN, Lakebase CAN_CONNECT_AND_CREATE, two serving endpoints CAN_QUERY) |
| Lakebase | Connected with short-lived OAuth credentials generated by the job (no passwords); app role granted USAGE/SELECT/INSERT/UPDATE on the ops tables only |
| CMMS source credentials | Stored in a Databricks secret scope `cordillera-apm`; UC connection `cmms_sqlserver` reads them via `secret()`. Never inlined (`connectors/create_cmms_connection.sql`) |
| Storage | Catalog managed location is an Azure storage location. The repo does not define the access connector; it is a deployment-side setting to verify with the platform team |
| Secrets in repo | `gitleaks` in the Makefile `secret-scan` target; evidence scrubbed for emails, host names, tokens and app URLs (`scripts/collect_evidence.py`) |

## 9. Governance tax

Definition: the share of product compute spent on governance, quality and monitoring, i.e. the quality gate, governance job, DQ monitoring and the quarantine flow, as a percentage of all product compute.

Two methods (job 10d):

| Method | Formula | Status |
|---|---|---|
| **1. Billing (authoritative)** | DBUs from `system.billing.usage` (7 days, this workspace), attributed by job id (`job_apm_governance`, `job_apm_end_to_end` for tasks), DQ monitoring SKU for this catalog, vs all product DBUs (pipeline, warehouse, serving, AI Search, tagged usage) | **Pending.** `system.billing.usage` lags several hours. The evidence extract contains only the serving-and-search line (0.76 DBU, USD 0.06 list). The governance row is 0. The quality-gate task inside the e2e job cannot be separated in billing. |
| **2. Run-time proxy (immediate)** | (governance task seconds + quarantine flow seconds) / (all product task seconds + pipeline flow seconds), last 10 completed runs | **Result: 15.6 %** (`evidence/13`): governance tasks 898 s (13.3 %), quarantine flow 152 s (2.3 %), product tasks 3,726 s, pipeline flows 1,955 s; total 6,731 s |

Note on the figure: the run-time proxy in `evidence/13` is 15.6 %. A value of 14.1 % appears in the project brief but cannot be reproduced from the committed evidence; the committed figure is 15.6 %. Use 15.6 % and label it as a run-time proxy until the billing method populates.

Interpretation: a run-time proxy measures seconds, not dollars. The governance share of serverless DBUs can differ from its share of seconds.

## 10. Known gaps (governance)

| Gap | Impact | Plan |
|---|---|---|
| Account-level groups missing | 32 grants not applied | Create groups in account console; re-run job 10a |
| Row filter fail-open | Unassigned principals see all pits | Change default to FALSE after groups exist |
| Bronze raw not masked | Depends on grants | Add mask on bronze operator_id |
| Billing governance tax pending | Cost of governance shown as proxy only | Re-run job 10d after billing lag clears |
| Column-level lineage not exported | Lineage at table level | Add column lineage export in pilot |
