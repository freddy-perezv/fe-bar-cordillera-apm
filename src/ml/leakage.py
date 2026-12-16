"""Automated leakage test-suite. Runs inside the training task (hard gate) and in tests/test_leakage.py."""
from __future__ import annotations

import numpy as np
import pandas as pd

from .features import SENSORS, build_features

FORBIDDEN = {"label", "hours_to_failure", "next_failure_mode", "split", "failure_ts", "precursor_onset_ts",
             "lead_hours", "precursor_strength"}


def future_perturbation_test(hourly: pd.DataFrame, wo: pd.DataFrame, trucks: list[str], seed: int = 0) -> dict:
    """Change everything that happens after a cut-off T (sensor values and work orders) and check that no
    feature value at or before T changes. Any difference means a feature looks into the future."""
    rng = np.random.default_rng(seed)
    h = hourly[hourly["truck_id"].isin(trucks)].copy()
    h["hour_ts"] = pd.to_datetime(h["hour_ts"], utc=True).dt.tz_localize(None)
    w = wo[wo["truck_id"].isin(trucks)].copy()
    T = h["hour_ts"].quantile(0.6).floor("h")
    base = build_features(h, w)
    h2 = h.copy()
    fut = h2["hour_ts"] > T
    for s in SENSORS:
        h2.loc[fut, s] = h2.loc[fut, s] * 1.5 + rng.normal(0, 5, fut.sum())
    w2 = w[pd.to_datetime(w["opened_ts"], utc=True).dt.tz_localize(None) <= T].copy()
    pert = build_features(h2, w2)
    a = base[base["hour_ts"] <= T].sort_values(["truck_id", "hour_ts"]).reset_index(drop=True)
    b = pert[pert["hour_ts"] <= T].sort_values(["truck_id", "hour_ts"]).reset_index(drop=True)
    cols = [c for c in a.columns if c not in ("truck_id", "hour_ts")]
    # WOs that close after T but opened before T legitimately differ only if closed_ts <= row time
    diff = ~np.isclose(a[cols].to_numpy(float), b[cols].to_numpy(float), equal_nan=True, rtol=1e-9, atol=1e-9)
    bad_cols = sorted({cols[j] for j in np.where(diff.any(axis=0))[0]})
    return {"test": "future_perturbation", "cutoff": str(T), "rows_checked": int(len(a)),
            "changed_columns": bad_cols, "pass": len(bad_cols) == 0 and len(a) == len(b)}


def run_leakage_suite(hourly, wo, fails, split: dict, feature_cols: list[str], horizon_h: int = 72) -> dict:
    tests = []
    tr, va, te = split["train"], split["val"], split["test"]
    gap1 = (va["hour_ts"].min() - tr["hour_ts"].max()) / pd.Timedelta(hours=1)
    gap2 = (te["hour_ts"].min() - va["hour_ts"].max()) / pd.Timedelta(hours=1)
    tests.append({"test": "chronological_order", "pass": bool(tr["hour_ts"].max() < va["hour_ts"].min() < te["hour_ts"].min()),
                  "train_max": str(tr["hour_ts"].max()), "val_min": str(va["hour_ts"].min()), "test_min": str(te["hour_ts"].min())})
    tests.append({"test": "embargo_ge_label_horizon", "gap_train_val_h": float(gap1), "gap_val_test_h": float(gap2),
                  "required_h": horizon_h, "pass": bool(gap1 >= horizon_h and gap2 >= horizon_h)})
    keys = [set(zip(d["truck_id"], d["hour_ts"])) for d in (tr, va, te)]
    tests.append({"test": "no_row_overlap", "pass": not (keys[0] & keys[1] or keys[0] & keys[2] or keys[1] & keys[2])})
    leaked = sorted(set(feature_cols) & FORBIDDEN) + [c for c in feature_cols if "truth" in c or "label" in c]
    tests.append({"test": "no_target_or_truth_columns_in_features", "offending": leaked, "pass": len(leaked) == 0})
    trucks = sorted(hourly["truck_id"].unique())[:3]
    tests.append(future_perturbation_test(hourly, wo, trucks))
    # label sanity: a positive label must have a failure within (0, horizon]
    pos = pd.concat([tr, va, te])
    pos = pos[pos["label"] == 1]
    tests.append({"test": "label_definition", "pass": bool(((pos["hours_to_failure"] > 0) & (pos["hours_to_failure"] <= horizon_h)).all())})
    return {"tests": tests, "all_pass": all(t["pass"] for t in tests)}
