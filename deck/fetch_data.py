"""Pull every number shown in the executive deck from the governed gold tables / metric views (one source of truth).
usage: DATABRICKS_CONFIG_PROFILE=fe-bar-personal python deck/fetch_data.py  -> deck/data.json"""
import json, sys, time
from pathlib import Path
from databricks.sdk import WorkspaceClient
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src.ml.whatif import Baseline, Scenario, compare

w = WorkspaceClient(); WH = next(x.id for x in w.warehouses.list() if x.name == "cordillera-apm-wh"); C = "fe_bar_cordillera"
def q(s):
    r = w.statement_execution.execute_statement(statement=s, warehouse_id=WH, wait_timeout="50s")
    while r.status.state.value in ("PENDING", "RUNNING"):
        time.sleep(2); r = w.statement_execution.get_statement(r.statement_id)
    cols = [c.name for c in r.manifest.schema.columns]
    return [dict(zip(cols, row)) for row in (r.result.data_array or [])]
f = lambda v: None if v is None else float(v)
D = {}
D["fleet_30d"] = q(f"""SELECT MEASURE(`Physical Availability`) a, MEASURE(`Unplanned Down Hours`) u, MEASURE(`Major Failures`) mf,
  MEASURE(`MTBF Hours`) mtbf, MEASURE(`Tons Delivered`) t FROM {C}.gold.apm_fleet_availability
  WHERE `Date` > (SELECT max(date) FROM {C}.gold.fleet_availability_daily) - INTERVAL 30 DAYS""")[0]
D["full_period"] = q(f"""SELECT MEASURE(`Physical Availability`) a, MEASURE(`Unplanned Down Hours`) u, MEASURE(`Planned Down Hours`) p,
  MEASURE(`Major Failures`) mf, MEASURE(`MTBF Hours`) mtbf, MEASURE(`Trucks`) n FROM {C}.gold.apm_fleet_availability""")[0]
D["by_pit"] = q(f"SELECT `Pit` pit, MEASURE(`Physical Availability`) a, MEASURE(`MTBF Hours`) mtbf FROM {C}.gold.apm_fleet_availability GROUP BY ALL ORDER BY 1")
D["cost_month"] = q(f"""SELECT `Month` m, MEASURE(`Unplanned Downtime Cost USD`) dc, MEASURE(`Total Unplanned Cost USD`) tc, MEASURE(`MTTR Hours`) mttr,
  MEASURE(`Major Failures`) mf FROM {C}.gold.apm_downtime_cost GROUP BY ALL ORDER BY 1""")
D["pm"] = q(f"SELECT sum(pm_on_time)/sum(pm_due) c FROM {C}.gold.pm_compliance_weekly")[0]
D["pm_8w"] = q(f"SELECT sum(pm_on_time)/sum(pm_due) c FROM {C}.gold.pm_compliance_weekly WHERE week_start > (SELECT max(week_start) FROM {C}.gold.pm_compliance_weekly) - INTERVAL 56 DAYS")[0]
D["weekly"] = q(f"SELECT `Week` wk, `Pit` pit, MEASURE(`Physical Availability`) a FROM {C}.gold.apm_fleet_availability GROUP BY ALL ORDER BY 1,2")
D["model"] = q(f"SELECT * FROM {C}.gold.model_performance_summary")[0]
D["today"] = q(f"""SELECT count_if(alert) alerts, count_if(risk_band='medium') watch, sum(CASE WHEN alert THEN usd_avoided_if_actioned END) usd,
  max(score_date) d FROM {C}.gold.failure_risk_scores WHERE is_latest""")[0]
D["top5"] = q(f"SELECT priority_rank, truck_id, pit_id, risk_score, likely_failure_mode, usd_avoided_if_actioned FROM {C}.gold.failure_risk_scores WHERE is_latest ORDER BY priority_rank LIMIT 5")
D["importance"] = q(f"SELECT feature, mean_abs_shap FROM {C}.ml.global_feature_importance ORDER BY mean_abs_shap DESC LIMIT 8")
D["quarantine"] = q(f"SELECT (SELECT count(*) FROM {C}.silver.telemetry_quarantine) q, (SELECT count(*) FROM {C}.bronze.telemetry_raw) b, (SELECT count(*) FROM {C}.silver.telemetry_clean) s")[0]
D["gov_tax"] = q(f"SELECT category, share_of_total FROM {C}.ops.governance_cost_report")
D["psi"] = q(f"SELECT month, psi_risk_score, status FROM {C}.ml.risk_score_drift_monthly ORDER BY 1")
bl = q(f"SELECT * FROM (SELECT 1) CROSS JOIN ({open(Path(__file__).resolve().parents[1]/'app/config/queries/whatif_baseline.sql').read().split('-- Baseline calibration for the What-if simulator (full months only, simulated data)')[1]})")[0]
b = Baseline(**{k: f(v) for k, v in bl.items() if k in Baseline.__dataclass_fields__ and v is not None})
D["whatif_baseline"] = {k: getattr(b, k) for k in Baseline.__dataclass_fields__}
D["scenarios"] = {name: compare(b, Scenario(*s)) for name, s in {
    "status_quo": (21, 0.0, 0.93), "model_50": (21, 0.5, 0.93), "model_70": (21, 0.7, 0.93),
    "pm_17_model_70": (17, 0.7, 0.93), "pm_25_model_70": (25, 0.7, 0.93)}.items()}
Path(__file__).with_name("data.json").write_text(json.dumps(D, indent=1, default=str))
print(json.dumps({k: D[k] for k in ["fleet_30d", "full_period", "pm", "pm_8w", "today", "model"]}, indent=1, default=str))
print({k: (round(v["usd_impact_per_year"]), round(v["scenario"]["physical_availability"], 4), round(v["failures_avoided_vs_baseline_per_month"], 1)) for k, v in D["scenarios"].items()})
print(D["whatif_baseline"])
