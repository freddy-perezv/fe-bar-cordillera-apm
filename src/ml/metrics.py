"""Operational model metrics for predictive maintenance (beyond ROC/PR):

* pr_auc                         average precision on hourly rows
* recall_at_precision(0.80)      best recall with precision >= 80 %, and the threshold that achieves it
* event_recall / median lead     per failure event: first alert in the 96 h before failure -> lead hours
* false alarm rate               alert episodes (contiguous alert hours, 12 h merge gap) that are not
                                 followed by a failure within 72 h, per truck-week of scored data
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.metrics import average_precision_score, precision_recall_curve


def pr_auc(y, p) -> float:
    return float(average_precision_score(y, p))


def threshold_at_precision(y, p, target: float = 0.80) -> tuple[float, float, float]:
    """Return (threshold, precision, recall) with max recall subject to precision >= target."""
    prec, rec, thr = precision_recall_curve(y, p)
    prec, rec = prec[:-1], rec[:-1]
    ok = prec >= target
    if not ok.any():
        i = int(np.argmax(prec))
        return float(thr[i]), float(prec[i]), float(rec[i])
    i = int(np.argmax(np.where(ok, rec, -1)))
    return float(thr[i]), float(prec[i]), float(rec[i])


def precision_recall_at(y, p, threshold: float) -> tuple[float, float]:
    y = np.asarray(y)
    pred = np.asarray(p) >= threshold
    tp = float((pred & (y == 1)).sum())
    precision = tp / max(pred.sum(), 1)
    recall = tp / max((y == 1).sum(), 1)
    return precision, recall


def alert_episodes(scored: pd.DataFrame, threshold: float, merge_gap_h: int = 12) -> pd.DataFrame:
    """scored: truck_id, hour_ts, score. Returns one row per alert episode."""
    rows = []
    for truck_id, g in scored[scored["score"] >= threshold].sort_values("hour_ts").groupby("truck_id"):
        ts = g["hour_ts"].values
        start = prev = ts[0]
        peak = g["score"].values[0]
        for t, s in zip(ts[1:], g["score"].values[1:]):
            if (t - prev) / np.timedelta64(1, "h") > merge_gap_h:
                rows.append((truck_id, start, prev, peak))
                start, peak = t, s
            peak = max(peak, s)
            prev = t
        rows.append((truck_id, start, prev, peak))
    return pd.DataFrame(rows, columns=["truck_id", "episode_start", "episode_end", "peak_score"])


def event_metrics(scored: pd.DataFrame, failures: pd.DataFrame, threshold: float, horizon_h: int = 72,
                  lookback_h: int = 96, actionable_lead_h: float = 24.0) -> dict:
    """Event-level metrics over the scored period.
    failures: truck_id, failure_ts, failure_mode (only failures inside the scored period are evaluated)."""
    t0, t1 = scored["hour_ts"].min(), scored["hour_ts"].max()
    fails = failures[(failures["failure_ts"] > t0 + pd.Timedelta(hours=24)) & (failures["failure_ts"] <= t1)]
    leads, detected = [], 0
    per_event = []
    for _, f in fails.iterrows():
        w = scored[(scored["truck_id"] == f["truck_id"]) & (scored["hour_ts"] < f["failure_ts"]) &
                   (scored["hour_ts"] >= f["failure_ts"] - pd.Timedelta(hours=lookback_h))]
        hit = w[w["score"] >= threshold]
        lead = float((f["failure_ts"] - hit["hour_ts"].min()) / pd.Timedelta(hours=1)) if len(hit) else None
        if lead is not None:
            detected += 1
            leads.append(lead)
        per_event.append({"truck_id": f["truck_id"], "failure_mode": f["failure_mode"],
                          "failure_ts": str(f["failure_ts"]), "detected": lead is not None, "lead_hours": lead})

    eps = alert_episodes(scored, threshold)
    false_eps = 0
    for _, e in eps.iterrows():
        tf = failures[(failures["truck_id"] == e["truck_id"]) & (failures["failure_ts"] >= e["episode_start"]) &
                      (failures["failure_ts"] <= e["episode_end"] + pd.Timedelta(hours=horizon_h))]
        false_eps += int(len(tf) == 0)
    truck_weeks = scored.groupby("truck_id")["hour_ts"].agg(lambda s: (s.max() - s.min()) / pd.Timedelta(days=7)).sum()
    return {
        "events_evaluated": int(len(fails)),
        "events_detected": int(detected),
        "event_recall": float(detected / max(len(fails), 1)),
        # an alert is only actionable if it leaves time to schedule crew/parts (>= actionable_lead_h)
        "actionable_event_recall": float(sum(1 for l in leads if l >= actionable_lead_h) / max(len(fails), 1)),
        "median_lead_time_hours": float(np.median(leads)) if leads else None,
        "p25_lead_time_hours": float(np.percentile(leads, 25)) if leads else None,
        "alert_episodes": int(len(eps)),
        "false_alarm_episodes": int(false_eps),
        "truck_weeks": float(truck_weeks),
        "false_alarm_rate_per_truck_week": float(false_eps / max(truck_weeks, 1e-9)),
        "per_event": per_event,
    }


def psi(expected: np.ndarray, actual: np.ndarray, bins: int = 10) -> float:
    """Population Stability Index with quantile bins from the expected (baseline) distribution."""
    expected, actual = np.asarray(expected, float), np.asarray(actual, float)
    edges = np.unique(np.quantile(expected, np.linspace(0, 1, bins + 1)))
    edges[0], edges[-1] = -np.inf, np.inf
    e = np.histogram(expected, edges)[0] / max(len(expected), 1)
    a = np.histogram(actual, edges)[0] / max(len(actual), 1)
    e, a = np.clip(e, 1e-6, None), np.clip(a, 1e-6, None)
    return float(np.sum((a - e) * np.log(a / e)))
