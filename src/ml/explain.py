"""Turn model features and SHAP contributions into planner-readable explanations and economics."""
from __future__ import annotations

import numpy as np

SIGNAL_LABELS = {
    "coolant": ("Engine coolant temperature", "degC"),
    "hyd_press": ("Hydraulic pressure", "bar"),
    "trans_temp": ("Transmission oil temperature", "degC"),
    "brake_temp": ("Brake temperature", "degC"),
    "vibration": ("Vibration RMS", "mm/s"),
    "fuel_rate": ("Fuel rate", "L/h"),
}
STAT_LABELS = {
    "mean_1h": "last-hour mean",
    "mean_6h": "6 h mean",
    "mean_24h": "24 h mean",
    "mean_7d": "7-day mean",
    "slope_24h": "24 h trend (per hour)",
    "slope_72h": "72 h trend (per hour)",
    "z_24h": "24 h deviation vs this truck's baseline (z-score)",
    "z_6h": "6 h deviation vs this truck's baseline (z-score)",
    "dev_24h_vs_7d": "24 h mean minus 7-day mean",
}
CONTEXT_LABELS = {
    "hours_since_pm": ("Hours since last preventive maintenance", "h"),
    "hours_since_corrective": ("Hours since last corrective repair", "h"),
    "loaded_frac_24h": ("Share of last 24 h hauling loaded", ""),
    "payload_mean_24h": ("Average payload, last 24 h", "t"),
    "obs_count_24h": ("Telemetry samples, last 24 h", ""),
}
# which failure mode a driver points to (used to suggest the likely failure mode and manual section)
SIGNAL_TO_MODE = {
    "hyd_press": "hydraulic_leak",
    "coolant": "cooling_degradation",
    "trans_temp": "transmission_wear",
    "vibration": "transmission_wear",
    "brake_temp": "brake_fade",
    "fuel_rate": "hydraulic_leak",
}


def describe_feature(feature: str) -> tuple[str, str]:
    if feature in CONTEXT_LABELS:
        return CONTEXT_LABELS[feature]
    for sig, (label, unit) in SIGNAL_LABELS.items():
        if feature.startswith(sig + "_"):
            stat = feature[len(sig) + 1:]
            return f"{label}, {STAT_LABELS.get(stat, stat)}", ("" if stat.startswith("z_") else unit)
    return feature, ""


def explain(feature: str, value: float, shap_value: float) -> str:
    label, unit = describe_feature(feature)
    direction = "raises" if shap_value > 0 else "lowers"
    if value is None or (isinstance(value, float) and np.isnan(value)):
        v = "n/a"
    else:
        v = f"{value:.2f}{(' ' + unit) if unit else ''}"
    return f"{label} = {v} ({direction} risk)"


def likely_failure_mode(drivers: list[str], shap_values: list[float]) -> str | None:
    """Mode implied by the strongest risk-raising sensor driver, or None if no sensor driver raises risk."""
    for f, s in zip(drivers, shap_values):
        if s <= 0:
            continue
        sig = f.split("_mean")[0].split("_slope")[0].split("_z")[0].split("_dev")[0]
        if sig in SIGNAL_TO_MODE:
            return SIGNAL_TO_MODE[sig]
    return None


def event_economics(cfg: dict, mode: str | None) -> dict:
    """Cost of one failure if it happens unplanned vs if it is caught and repaired as a planned job.
    Every input is an assumption from config/business_assumptions.yml."""
    repair = cfg["repair_hours_by_failure_mode"]
    hours = repair.get(mode, float(np.mean(list(repair.values()))))
    cost_h = cfg["downtime"]["cost_per_hour_unplanned_usd"]
    major = cfg["work_order_cost_usd"]["corrective_major"]
    pm = cfg["planned_maintenance"]
    unplanned = hours * cost_h + major
    planned = pm["planned_hours_multiplier"] * hours * cost_h + pm["planned_cost_multiplier"] * major
    return {"repair_hours": hours, "unplanned_cost_usd": unplanned, "planned_cost_usd": planned,
            "savings_if_planned_usd": unplanned - planned}


def usd_avoided(risk: float, cfg: dict, mode: str | None) -> float:
    """Expected value of acting on the alert now = P(fail 72h) x capture rate x (unplanned - planned) - inspection cost."""
    e = event_economics(cfg, mode)
    mp = cfg["model_policy"]
    return float(risk * mp["capture_rate_of_true_alerts"] * e["savings_if_planned_usd"] - mp["inspection_cost_per_alert_usd"])
