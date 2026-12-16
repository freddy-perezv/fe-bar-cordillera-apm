"""Feature engineering: windows are backward-looking and numerically correct."""
import numpy as np
import pandas as pd

from src.ml.features import (_rolling_slope, add_labels, build_features, feature_columns, hourly_aggregate,
                             time_split)


def _hourly(n=400, slope=0.5, truck="T001"):
    ts = pd.date_range("2026-07-01", periods=n, freq="h")
    base = {s: 100.0 for s in ["engine_coolant_temp_c", "hydraulic_pressure_bar", "transmission_oil_temp_c",
                               "brake_temp_c", "vibration_rms", "fuel_rate_lph"]}
    df = pd.DataFrame({"truck_id": truck, "hour_ts": ts, **base, "payload_tons": 200.0, "loaded_frac": 0.5, "obs_count": 12})
    df["engine_coolant_temp_c"] = 80 + slope * np.arange(n)
    return df


EMPTY_WO = pd.DataFrame(columns=["truck_id", "wo_type", "failure_code", "opened_ts", "closed_ts"])


def test_rolling_slope_recovers_linear_trend():
    df = _hourly()
    t = pd.Series(np.arange(len(df), dtype=float), index=df["hour_ts"])
    s = _rolling_slope(t, pd.Series(df["engine_coolant_temp_c"].values, index=df["hour_ts"]), "24h")
    assert np.allclose(s.dropna().values[30:], 0.5)


def test_feature_columns_exist_and_exclude_labels():
    feats = build_features(_hourly(), EMPTY_WO)
    cols = feature_columns()
    assert set(cols) <= set(feats.columns)
    assert not {"label", "hours_to_failure", "obs_count_24h"} & set(cols)
    assert len(cols) == 6 * 9 + 4


def test_means_use_only_past_values():
    feats = build_features(_hourly(), EMPTY_WO).set_index("hour_ts")
    t = feats.index[100]
    # trailing 24 h mean of a ramp 80 + 0.5*i at i=100 is the mean of i=77..100
    assert np.isclose(feats.loc[t, "coolant_mean_24h"], 80 + 0.5 * np.mean(np.arange(77, 101)))


def test_hourly_aggregate_matches_definition():
    tel = pd.DataFrame({"truck_id": ["T001"] * 4, "event_ts": pd.date_range("2026-07-01", periods=4, freq="15min"),
                        "engine_coolant_temp_c": [80, 82, 84, 86], "hydraulic_pressure_bar": 210.0,
                        "transmission_oil_temp_c": 80.0, "brake_temp_c": 150.0, "vibration_rms": 2.0,
                        "fuel_rate_lph": 200.0, "payload_tons": [0, 230, 230, 0]})
    h = hourly_aggregate(tel)
    assert len(h) == 1 and h["engine_coolant_temp_c"].iloc[0] == 83 and h["loaded_frac"].iloc[0] == 0.5


def test_labels_and_time_split():
    feats = build_features(_hourly(n=24 * 30), EMPTY_WO)
    fails = pd.DataFrame({"truck_id": ["T001"], "failure_mode": ["hydraulic_leak"],
                          "failure_ts": [pd.Timestamp("2026-07-20 12:00")]})
    lab = add_labels(feats, fails)
    pos = lab[lab["label"] == 1]
    assert len(pos) == 72 and pos["hours_to_failure"].between(0, 72, inclusive="right").all()
    sp = time_split(lab, pd.Timestamp("2026-07-01"), train_days=15, val_days=5)
    assert sp["train"]["hour_ts"].max() + pd.Timedelta(hours=72) <= sp["val"]["hour_ts"].min()
