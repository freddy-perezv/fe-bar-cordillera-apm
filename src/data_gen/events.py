"""Discrete-event simulation of maintenance history for each haul truck.

Produces, per truck:
  * major failures (4 modes) with a precursor window 24-96 h before failure (ground truth)
  * preventive maintenance (PM) executions with realistic compliance slippage
  * minor corrective and inspection work orders
  * nuisance excursions (sensor/operating anomalies that look like precursors but do not fail)

Hazard model (shared with the What-if simulator so the two stay consistent):
    h(t) = base_rate * frailty * pm_age_factor(days_since_pm, interval) / 24   [failures per hour]
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from .fleet import FAILURE_MODE_PROBS, FAILURE_MODES, MINOR_FAILURE_CODES, Truck


def pm_age_factor(days_since_pm: float, interval_days: float, overdue_slope: float) -> float:
    """Relative hazard as a function of time since last PM.

    Freshly serviced trucks run at ~60 % of base hazard, rising linearly to ~140 % at the due date;
    every day past due adds `overdue_slope` (e.g. 6 %) on top.
    """
    frac = min(days_since_pm / interval_days, 1.0)
    factor = 0.6 + 0.8 * frac
    overdue = max(0.0, days_since_pm - interval_days)
    return factor * (1.0 + overdue_slope * overdue)


@dataclass
class Failure:
    truck_id: str
    failure_mode: str
    failure_hour: float          # hours since simulation start
    precursor_onset_hour: float
    lead_hours: float
    repair_hours: float
    down_end_hour: float
    precursor_strength: float = 1.0   # 0 = sudden failure with no telemetry precursor


@dataclass
class Nuisance:
    truck_id: str
    mode_like: str
    start_hour: float
    end_hour: float
    amplitude: float


@dataclass
class WorkOrderEvent:
    truck_id: str
    wo_type: str                 # preventive | inspection | corrective
    priority: int
    failure_code: str | None
    opened_hour: float
    closed_hour: float | None
    due_hour: float | None
    downtime: bool               # does the job take the truck out of service?
    labor_hours: float
    parts_cost_usd: float
    planned: bool


@dataclass
class TruckHistory:
    truck: Truck
    failures: list[Failure] = field(default_factory=list)
    nuisances: list[Nuisance] = field(default_factory=list)
    work_orders: list[WorkOrderEvent] = field(default_factory=list)
    downtime: list[tuple[float, float]] = field(default_factory=list)  # [start, end) hours


def simulate_truck(truck: Truck, rng: np.random.Generator, cfg: dict, horizon_days: int,
                   extra_days: int = 4) -> TruckHistory:
    """Simulate one truck. `extra_days` runs beyond the observed window so that failures that will happen
    just after the data cut-off still leave a visible precursor in the last days of telemetry."""
    sim = cfg["simulation"]
    pmc = cfg["planned_maintenance"]
    costs = cfg["work_order_cost_usd"]
    repair_means = cfg["repair_hours_by_failure_mode"]
    base_rate = sim["base_failure_rate_per_truck_per_day"]
    slope = sim["pm_overdue_hazard_slope_per_day"]
    interval = pmc["pm_interval_days"]
    pm_dur = pmc["pm_duration_hours"]

    total_h = (horizon_days + extra_days) * 24
    hist = TruckHistory(truck=truck)

    # Stagger fleet PM schedule so the workshop is not flooded on day 1
    last_pm_end = -float(rng.uniform(0, interval * 24))
    next_due = last_pm_end + interval * 24
    pm_exec_at = _pm_execution_time(next_due, rng)
    down_until = 0.0
    h = 0.0
    while h < total_h:
        # --- preventive maintenance -------------------------------------------------------------
        if h >= pm_exec_at and h >= down_until:
            start, end = h, h + pm_dur * float(rng.uniform(0.85, 1.25))
            hist.work_orders.append(WorkOrderEvent(
                truck.truck_id, "preventive", 3, None, start, end, next_due, True,
                labor_hours=round((end - start) * 2.2, 1),
                parts_cost_usd=round(costs["preventive"] * float(rng.uniform(0.8, 1.2)), 2), planned=True))
            hist.downtime.append((start, end))
            down_until = end
            last_pm_end = end
            next_due = end + interval * 24
            pm_exec_at = _pm_execution_time(next_due, rng)
            h = end
            continue
        if h < down_until:
            h = down_until
            continue

        days_since_pm = (h - last_pm_end) / 24.0
        hazard_h = base_rate * truck.frailty * pm_age_factor(days_since_pm, interval, slope) / 24.0
        if rng.random() < hazard_h:
            mode = str(rng.choice(FAILURE_MODES, p=FAILURE_MODE_PROBS))
            lead = float(rng.uniform(24, 96))
            onset = h - lead
            if onset < down_until + 6 or onset < 24:  # precursor cannot overlap a previous repair
                h += 1.0
                continue
            repair = float(rng.lognormal(np.log(repair_means[mode]), 0.30))
            wait = float(rng.uniform(2.0, 14.0))      # crew / parts mobilisation, towing to workshop
            down_end = h + repair + wait
            # ~12 % of failures are sudden (e.g. hose burst, rock damage) and leave no precursor
            strength = 0.0 if rng.random() < 0.12 else float(rng.uniform(0.45, 1.2))
            hist.failures.append(Failure(truck.truck_id, mode, h, onset, lead, repair, down_end, strength))
            hist.work_orders.append(WorkOrderEvent(
                truck.truck_id, "corrective", 1, mode, h + float(rng.uniform(0.1, 0.5)), down_end, None, True,
                labor_hours=round(repair * float(rng.uniform(1.8, 2.6)), 1),
                parts_cost_usd=round(costs["corrective_major"] * float(rng.lognormal(0, 0.35)), 2), planned=False))
            hist.downtime.append((h, down_end))
            down_until = down_end
            h = down_end
            continue

        # --- minor corrective (not sensor-predictable) --------------------------------------------
        if rng.random() < 0.26 / 24.0:
            code = str(rng.choice(MINOR_FAILURE_CODES))
            # tyre changes take a shift; electrical/lube/HVAC/sensor faults are shorter
            dur = float(rng.uniform(5.0, 12.0)) if code == "tire_cut" else float(rng.uniform(1.0, 6.0))
            takes_down = rng.random() < 0.7
            hist.work_orders.append(WorkOrderEvent(
                truck.truck_id, "corrective", int(rng.choice([2, 3], p=[0.4, 0.6])), code, h, h + dur, None,
                takes_down, labor_hours=round(dur * 1.5, 1),
                parts_cost_usd=round(costs["corrective_minor"] * float(rng.lognormal(0, 0.5)), 2), planned=False))
            if takes_down:
                hist.downtime.append((h, h + dur))
                down_until = h + dur
                h = down_until
                continue

        # --- weekly inspection (no downtime, done during shift change) -----------------------------
        if rng.random() < 1.0 / (7 * 24):
            hist.work_orders.append(WorkOrderEvent(
                truck.truck_id, "inspection", 4, None, h, h + 0.75, h, False, labor_hours=0.75,
                parts_cost_usd=round(costs["inspection"] * float(rng.uniform(0.5, 1.5)), 2), planned=True))
        h += 1.0

    # --- nuisance excursions: look like precursors, no failure follows ---------------------------
    n_nuis = int(rng.poisson(2.2 * horizon_days / 180))
    for _ in range(n_nuis):
        start = float(rng.uniform(24, horizon_days * 24 - 24))
        dur = float(rng.uniform(4, 30))
        hist.nuisances.append(Nuisance(truck.truck_id, str(rng.choice(FAILURE_MODES)), start, start + dur,
                                       float(rng.uniform(0.25, 0.6))))

    # scheduled PM backlog visible at data cut-off
    hist.work_orders.append(WorkOrderEvent(
        truck.truck_id, "preventive", 3, None, horizon_days * 24 - float(rng.uniform(24, 240)), None, next_due,
        True, labor_hours=0.0, parts_cost_usd=0.0, planned=True))
    return hist


def _pm_execution_time(due_hour: float, rng: np.random.Generator) -> float:
    """PM compliance slippage: ~70 % on time, ~22 % 2-6 days late, ~8 % 7-12 days late."""
    u = rng.random()
    if u < 0.70:
        delay_days = rng.uniform(-1.5, 1.5)
    elif u < 0.92:
        delay_days = rng.uniform(2, 6)
    else:
        delay_days = rng.uniform(7, 12)
    return due_hour + delay_days * 24
