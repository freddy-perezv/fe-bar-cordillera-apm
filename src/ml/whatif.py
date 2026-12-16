"""What-if scenario simulator (Python reference implementation).

The Control Tower's simulator (app/server/lib/whatif.ts) is a line-for-line port of this module, and
tests/test_whatif.py pins its behaviour. All outputs are *simulated, to be validated in pilot with customer
baseline*.

Levers
  pm_interval_days      PM service interval (OEM reference: 21 days / ~500 engine hours)
  alert_action_rate     share of correct model alerts that planners convert into a planned repair
  availability_target   physical-availability goal; the simulator reports the gap

Hazard model (same as the synthetic data generator, src/data_gen/events.pm_age_factor):
  relative hazard g(d) = (0.6 + 0.8*min(d/21, 1)) * (1 + 0.06*max(0, d - 21)),  d = days since PM
Expected failures scale with the mean of g over one PM cycle (interval + average execution slippage).
"""
from __future__ import annotations

from dataclasses import asdict, dataclass

OEM_INTERVAL_DAYS = 21.0
OVERDUE_SLOPE = 0.06
HOURS_PER_MONTH = 730.0


def relative_hazard(days_since_pm: float) -> float:
    frac = min(days_since_pm / OEM_INTERVAL_DAYS, 1.0)
    return (0.6 + 0.8 * frac) * (1.0 + OVERDUE_SLOPE * max(0.0, days_since_pm - OEM_INTERVAL_DAYS))


def mean_cycle_hazard(interval_days: float, slip_days: float, steps: int = 400) -> float:
    cycle = interval_days + slip_days
    return sum(relative_hazard(cycle * (i + 0.5) / steps) for i in range(steps)) / steps


@dataclass
class Baseline:
    trucks: int = 60
    major_failures_per_month: float = 33.0
    hours_per_major_failure: float = 26.0      # downtime incl. waiting, per unplanned major failure
    minor_unplanned_hours_per_month: float = 1700.0
    pm_duration_hours: float = 14.0
    pm_slip_days: float = 1.6                  # average PM execution delay (from pm_compliance_weekly)
    baseline_interval_days: float = 21.0
    cost_per_hour_usd: float = 3500.0
    major_wo_cost_usd: float = 26000.0
    pm_wo_cost_usd: float = 4200.0
    planned_cost_multiplier: float = 0.45
    planned_hours_multiplier: float = 0.50
    inspection_cost_usd: float = 600.0
    event_recall: float = 0.60                 # share of failures alerted >= 24 h ahead (actionable recall, test set)
    false_alarms_per_truck_week: float = 0.12  # model, test set


@dataclass
class Scenario:
    pm_interval_days: float = 21.0
    alert_action_rate: float = 0.0
    availability_target: float = 0.93


def simulate(b: Baseline, s: Scenario) -> dict:
    rel = mean_cycle_hazard(s.pm_interval_days, b.pm_slip_days) / mean_cycle_hazard(b.baseline_interval_days, b.pm_slip_days)
    failures = b.major_failures_per_month * rel
    avoided = failures * b.event_recall * s.alert_action_rate   # event_recall = actionable (>= 24 h lead) recall
    remaining = failures - avoided
    pm_per_month = b.trucks * (HOURS_PER_MONTH / 24.0) / (s.pm_interval_days + b.pm_slip_days)

    pm_hours = pm_per_month * b.pm_duration_hours
    unplanned_hours = remaining * b.hours_per_major_failure + b.minor_unplanned_hours_per_month
    planned_repair_hours = avoided * b.hours_per_major_failure * b.planned_hours_multiplier
    calendar = b.trucks * HOURS_PER_MONTH
    availability = 1.0 - (pm_hours + unplanned_hours + planned_repair_hours) / calendar

    weeks = HOURS_PER_MONTH / (24 * 7)
    alerts_actioned = avoided + b.false_alarms_per_truck_week * b.trucks * weeks * s.alert_action_rate
    cost = ((pm_hours + unplanned_hours + planned_repair_hours) * b.cost_per_hour_usd
            + remaining * b.major_wo_cost_usd + avoided * b.major_wo_cost_usd * b.planned_cost_multiplier
            + pm_per_month * b.pm_wo_cost_usd + alerts_actioned * b.inspection_cost_usd)
    return {"expected_major_failures_per_month": failures, "failures_avoided_per_month": avoided,
            "pm_services_per_month": pm_per_month, "physical_availability": availability,
            "unplanned_down_hours_per_month": unplanned_hours, "planned_down_hours_per_month": pm_hours + planned_repair_hours,
            "total_cost_per_month_usd": cost, "alerts_actioned_per_month": alerts_actioned}


def compare(b: Baseline, s: Scenario) -> dict:
    """Scenario vs status quo (OEM interval, no model-driven action)."""
    base = simulate(b, Scenario(b.baseline_interval_days, 0.0, s.availability_target))
    scen = simulate(b, s)
    usd_month = base["total_cost_per_month_usd"] - scen["total_cost_per_month_usd"]
    return {
        "inputs": asdict(s), "baseline": base, "scenario": scen,
        "delta_availability_pts": (scen["physical_availability"] - base["physical_availability"]) * 100,
        "failures_avoided_vs_baseline_per_month": base["expected_major_failures_per_month"] - scen["expected_major_failures_per_month"] + scen["failures_avoided_per_month"],
        "usd_impact_per_month": usd_month, "usd_impact_per_year": usd_month * 12,
        "availability_gap_pts": (s.availability_target - scen["physical_availability"]) * 100,
        "meets_target": scen["physical_availability"] >= s.availability_target,
        "label": "simulated, to be validated in pilot with customer baseline",
    }
