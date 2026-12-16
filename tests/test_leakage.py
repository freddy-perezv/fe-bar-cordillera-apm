"""Leakage suite: passes on the real features and FAILS on a deliberately leaky feature (negative control)."""
import pandas as pd

from src.ml import features as F
from src.ml.features import add_labels, build_features, failure_events, feature_columns, hourly_aggregate, time_split
from src.ml.leakage import future_perturbation_test, run_leakage_suite


def _prep(small_tables):
    tel, wo, _ = small_tables
    t = tel.dropna(subset=["truck_id"]).drop_duplicates(["truck_id", "event_ts"]).copy()
    t["event_ts"] = pd.to_datetime(t["event_ts"], utc=True).dt.tz_localize(None)
    return hourly_aggregate(t), wo.drop_duplicates("wo_id")


def test_leakage_suite_passes(small_tables):
    hourly, wo = _prep(small_tables)
    fails = failure_events(wo)
    lab = add_labels(build_features(hourly, wo), fails)
    sp = time_split(lab, lab["hour_ts"].min().normalize(), train_days=25, val_days=8)
    rep = run_leakage_suite(hourly, wo, fails, sp, feature_columns())
    assert rep["all_pass"], [t for t in rep["tests"] if not t["pass"]]


def test_negative_control_detects_future_looking_feature(small_tables, monkeypatch):
    hourly, wo = _prep(small_tables)
    original = F.build_features

    def leaky(h, w):
        out = original(h, w)
        # centred window = uses the next 12 hours -> must be caught
        out["coolant_mean_24h"] = (out.groupby("truck_id")["coolant_mean_1h"]
                                   .transform(lambda s: s.rolling(25, center=True, min_periods=1).mean()))
        return out

    monkeypatch.setattr("src.ml.leakage.build_features", leaky)
    res = future_perturbation_test(hourly, wo, sorted(hourly["truck_id"].unique())[:2])
    assert not res["pass"] and "coolant_mean_24h" in res["changed_columns"]


def test_forbidden_columns_detected():
    rep_cols = feature_columns() + ["label"]
    sp = {k: pd.DataFrame({"truck_id": ["T001"], "hour_ts": [pd.Timestamp("2026-07-0%d" % i)], "label": [0],
                           "hours_to_failure": [None]}) for i, k in zip([1, 5, 9], ["train", "val", "test"])}
    from src.ml.leakage import FORBIDDEN
    assert "label" in FORBIDDEN and set(rep_cols) & FORBIDDEN
