import numpy as np
import pandas as pd

from src.ml.explain import describe_feature, event_economics, likely_failure_mode, usd_avoided
from src.ml.metrics import alert_episodes, event_metrics, psi, threshold_at_precision


def test_psi_zero_for_same_distribution_and_large_for_shift():
    rng = np.random.default_rng(0)
    a = rng.normal(0, 1, 5000)
    assert psi(a, rng.normal(0, 1, 5000)) < 0.02
    assert psi(a, rng.normal(1.5, 1, 5000)) > 0.25


def test_threshold_at_precision():
    y = np.array([0, 0, 0, 1, 1, 1, 0, 1])
    p = np.array([0.1, 0.2, 0.3, 0.6, 0.7, 0.8, 0.65, 0.9])
    thr, prec, rec = threshold_at_precision(y, p, 0.8)
    assert prec >= 0.8 and rec > 0


def test_event_metrics_lead_time_and_false_alarms():
    hours = pd.date_range("2026-07-01", periods=24 * 14, freq="h")
    scored = pd.DataFrame({"truck_id": "T001", "hour_ts": hours, "score": 0.0})
    fail_ts = hours[24 * 10]
    scored.loc[(scored.hour_ts >= fail_ts - pd.Timedelta(hours=30)) & (scored.hour_ts < fail_ts), "score"] = 0.9
    scored.loc[(scored.hour_ts >= hours[24 * 2]) & (scored.hour_ts < hours[24 * 2 + 5]), "score"] = 0.9  # false alarm
    fails = pd.DataFrame({"truck_id": ["T001"], "failure_ts": [fail_ts], "failure_mode": ["brake_fade"]})
    m = event_metrics(scored, fails, 0.5)
    assert m["events_detected"] == 1 and m["median_lead_time_hours"] == 30
    assert m["actionable_event_recall"] == 1.0
    assert m["false_alarm_episodes"] == 1 and len(alert_episodes(scored, 0.5)) == 2


def test_explanations_and_economics(cfg):
    assert describe_feature("hyd_press_z_24h")[0].startswith("Hydraulic pressure")
    assert likely_failure_mode(["hyd_press_z_24h", "coolant_mean_1h"], [0.8, 0.1]) == "hydraulic_leak"
    assert likely_failure_mode(["hours_since_pm"], [0.5]) is None
    e = event_economics(cfg, "transmission_wear")
    assert e["unplanned_cost_usd"] > e["planned_cost_usd"] > 0
    assert usd_avoided(0.9, cfg, "transmission_wear") > usd_avoided(0.1, cfg, "transmission_wear")
