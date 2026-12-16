"""Feature engineering for the 72-hour haul-truck failure model.

Grain: one row per truck per hour (hourly aggregates of 5-minute telemetry).
Every feature is strictly backward-looking (windows end at the scored hour). The leakage tests in
tests/test_leakage.py perturb the future and assert that no feature at time t changes.

Features per sensor s (6 sensors x 9 = 54, plus 4 maintenance/operating context features):
  s_mean_1h, s_mean_6h, s_mean_24h, s_mean_7d   trailing rolling means (time-based windows)
  s_slope_24h, s_slope_72h   least-squares slope over the trailing window (units per hour)
  s_z_24h, s_z_6h      (rolling mean - baseline_mean) / baseline_std, baseline = trailing 14 d window
                       lagged 4 days so a developing fault does not contaminate its own baseline
  s_dev_24h_vs_7d      short-vs-long deviation (24 h mean minus 7-day mean)
Context: hours_since_pm, hours_since_corrective, loaded_frac_24h, payload_mean_24h
(obs_count_24h is kept for data-quality monitoring only - not a model input)
"""
from __future__ import annotations

import numpy as np
import pandas as pd

SENSORS = [
    "engine_coolant_temp_c",
    "hydraulic_pressure_bar",
    "transmission_oil_temp_c",
    "brake_temp_c",
    "vibration_rms",
    "fuel_rate_lph",
]
SHORT = {
    "engine_coolant_temp_c": "coolant",
    "hydraulic_pressure_bar": "hyd_press",
    "transmission_oil_temp_c": "trans_temp",
    "brake_temp_c": "brake_temp",
    "vibration_rms": "vibration",
    "fuel_rate_lph": "fuel_rate",
}
MAJOR_FAILURE_CODES = ["hydraulic_leak", "cooling_degradation", "transmission_wear", "brake_fade"]
HORIZON_H = 72
BASELINE_LAG_H = 96


def feature_columns() -> list[str]:
    cols = []
    for s in SENSORS:
        k = SHORT[s]
        cols += [f"{k}_mean_1h", f"{k}_mean_6h", f"{k}_mean_24h", f"{k}_mean_7d", f"{k}_slope_24h",
                 f"{k}_slope_72h", f"{k}_z_24h", f"{k}_z_6h", f"{k}_dev_24h_vs_7d"]
    # obs_count_24h is computed for data-quality monitoring but deliberately NOT a model feature:
    # telemetry availability is an artefact of maintenance downtime, not a physical precursor.
    cols += ["hours_since_pm", "hours_since_corrective", "loaded_frac_24h", "payload_mean_24h"]
    return cols


def hourly_aggregate(tel: pd.DataFrame) -> pd.DataFrame:
    """Pandas equivalent of the Spark hourly aggregation (used locally and in unit tests).
    `tel` must have truck_id, event_ts (UTC, tz-naive or aware), the SENSORS and payload_tons."""
    t = tel.copy()
    t["hour_ts"] = pd.to_datetime(t["event_ts"]).dt.floor("h")
    t["is_loaded"] = (t["payload_tons"] > 50).astype(float)
    agg = {s: "mean" for s in SENSORS}
    agg.update({"payload_tons": "mean", "is_loaded": "mean", "truck_id": "size"})
    out = t.groupby(["truck_id", "hour_ts"]).agg(agg).rename(columns={"truck_id": "obs_count"})
    out = out.reset_index().rename(columns={"is_loaded": "loaded_frac"})
    return out.sort_values(["truck_id", "hour_ts"]).reset_index(drop=True)


def _rolling_slope(t_h: pd.Series, x: pd.Series, window: str) -> pd.Series:
    """OLS slope of x on t over a trailing time window, via rolling sums (fast, backward-looking)."""
    df = pd.DataFrame({"t": t_h, "x": x, "tx": t_h * x, "tt": t_h * t_h, "one": 1.0}, index=x.index)
    r = df.rolling(window).sum()
    n = r["one"]
    cov = r["tx"] - r["t"] * r["x"] / n
    var = r["tt"] - r["t"] ** 2 / n
    slope = cov / var.replace(0, np.nan)
    return slope.where(n >= 6)


def build_features(hourly: pd.DataFrame, work_orders: pd.DataFrame) -> pd.DataFrame:
    """hourly: output of hourly_aggregate (or the Spark equivalent).
    work_orders: truck_id, wo_type, failure_code, opened_ts, closed_ts (silver.work_orders_clean)."""
    hourly = hourly.copy()
    hourly["hour_ts"] = pd.to_datetime(hourly["hour_ts"], utc=True).dt.tz_localize(None)
    wo = work_orders.copy()
    for c in ["opened_ts", "closed_ts"]:
        wo[c] = pd.to_datetime(wo[c], utc=True).dt.tz_localize(None)

    frames = []
    for truck_id, g in hourly.sort_values("hour_ts").groupby("truck_id", sort=True):
        g = g.set_index("hour_ts")
        t_h = pd.Series((g.index - pd.Timestamp("2026-01-01")).total_seconds() / 3600.0, index=g.index)
        f = pd.DataFrame(index=g.index)
        f["truck_id"] = truck_id
        for s in SENSORS:
            k = SHORT[s]
            x = g[s]
            f[f"{k}_mean_1h"] = x
            f[f"{k}_mean_6h"] = x.rolling("6h").mean()
            f[f"{k}_mean_24h"] = x.rolling("24h").mean()
            f[f"{k}_mean_7d"] = x.rolling("7D").mean()
            f[f"{k}_slope_24h"] = _rolling_slope(t_h, x, "24h")
            f[f"{k}_slope_72h"] = _rolling_slope(t_h, x, "72h")
            base_mean = x.rolling("14D", min_periods=48).mean().shift(BASELINE_LAG_H)
            base_std = x.rolling("14D", min_periods=48).std().shift(BASELINE_LAG_H)
            f[f"{k}_z_24h"] = (f[f"{k}_mean_24h"] - base_mean) / base_std.replace(0, np.nan)
            f[f"{k}_z_6h"] = (f[f"{k}_mean_6h"] - base_mean) / base_std.replace(0, np.nan)
            f[f"{k}_dev_24h_vs_7d"] = f[f"{k}_mean_24h"] - f[f"{k}_mean_7d"]
        f["loaded_frac_24h"] = g["loaded_frac"].rolling("24h").mean()
        f["payload_mean_24h"] = g["payload_tons"].rolling("24h").mean()
        f["obs_count_24h"] = g["obs_count"].rolling("24h").sum()

        # maintenance context: time since last completed PM / last corrective close, as of the scored hour
        w = wo[wo["truck_id"] == truck_id]
        pm_close = np.sort(w.loc[(w["wo_type"] == "preventive") & w["closed_ts"].notna(), "closed_ts"].values)
        cm_close = np.sort(w.loc[(w["wo_type"] == "corrective") & w["closed_ts"].notna(), "closed_ts"].values)
        idx = g.index.values
        f["hours_since_pm"] = _hours_since(idx, pm_close)
        f["hours_since_corrective"] = _hours_since(idx, cm_close)
        frames.append(f.reset_index())
    out = pd.concat(frames, ignore_index=True)
    return out[["truck_id", "hour_ts"] + feature_columns() + ["obs_count_24h"]]


def _hours_since(ts: np.ndarray, events: np.ndarray, cap: float = 24 * 60) -> np.ndarray:
    if len(events) == 0:
        return np.full(len(ts), cap)
    pos = np.searchsorted(events, ts, side="right") - 1
    prev = np.where(pos >= 0, events[np.clip(pos, 0, None)], np.datetime64("NaT", "ns"))
    hrs = (ts - prev) / np.timedelta64(1, "h")
    hrs = np.where(pos >= 0, hrs, cap)
    return np.minimum(hrs.astype(float), cap)


def failure_events(work_orders: pd.DataFrame) -> pd.DataFrame:
    """Major unplanned failures = corrective WOs with a major failure code (mirrors silver.failure_events)."""
    wo = work_orders.copy()
    wo["failure_code"] = wo["failure_code"].str.lower()
    fe = wo[(wo["wo_type"] == "corrective") & wo["failure_code"].isin(MAJOR_FAILURE_CODES)]
    fe = fe.assign(failure_ts=pd.to_datetime(fe["opened_ts"], utc=True).dt.tz_localize(None))
    return fe[["truck_id", "failure_code", "failure_ts"]].rename(columns={"failure_code": "failure_mode"})


def add_labels(features: pd.DataFrame, failures: pd.DataFrame, horizon_h: int = HORIZON_H) -> pd.DataFrame:
    """label = 1 if a major failure occurs in (t, t + horizon]. Also returns hours_to_failure for lead-time eval."""
    out = []
    for truck_id, g in features.groupby("truck_id", sort=False):
        ft = np.sort(failures.loc[failures["truck_id"] == truck_id, "failure_ts"].values)
        ts = g["hour_ts"].values
        pos = np.searchsorted(ft, ts, side="right")
        nxt = np.where(pos < len(ft), ft[np.clip(pos, 0, max(len(ft) - 1, 0))] if len(ft) else ts, np.datetime64("NaT", "ns"))
        htf = (nxt - ts) / np.timedelta64(1, "h")
        g = g.copy()
        g["hours_to_failure"] = np.where(pos < len(ft), htf, np.nan)
        g["next_failure_mode"] = None
        if len(ft):
            modes = failures.loc[failures["truck_id"] == truck_id].sort_values("failure_ts")["failure_mode"].values
            g.loc[pos < len(ft), "next_failure_mode"] = modes[pos[pos < len(ft)]]
        g["label"] = ((g["hours_to_failure"] > 0) & (g["hours_to_failure"] <= horizon_h)).astype(int)
        out.append(g)
    return pd.concat(out, ignore_index=True)


def time_split(df: pd.DataFrame, start: pd.Timestamp, train_days: int = 110, val_days: int = 30,
               embargo_h: int = HORIZON_H) -> dict[str, pd.DataFrame]:
    """Strict chronological split with an embargo gap >= label horizon between partitions, so no
    training label window overlaps validation/test features."""
    start = pd.Timestamp(start).tz_localize(None) if pd.Timestamp(start).tzinfo else pd.Timestamp(start)
    t_train_end = start + pd.Timedelta(days=train_days)
    t_val_start = t_train_end + pd.Timedelta(hours=embargo_h)
    t_val_end = t_val_start + pd.Timedelta(days=val_days)
    t_test_start = t_val_end + pd.Timedelta(hours=embargo_h)
    ts = df["hour_ts"]
    # train labels look ahead <= embargo_h, so they end before the first validation feature row
    return {
        "train": df[ts < t_train_end].copy(),
        "val": df[(ts >= t_val_start) & (ts < t_val_end)].copy(),
        "test": df[ts >= t_test_start].copy(),
        "_bounds": pd.DataFrame({"boundary": ["train_end", "val_start", "val_end", "test_start"],
                                 "ts": [t_train_end, t_val_start, t_val_end, t_test_start]}),
    }
