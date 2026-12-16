// What-if scenario simulator — line-for-line port of src/ml/whatif.py (pinned by tests/test_whatif.py and
// app/server/lib/whatif.test.ts using the same reference values). All outputs are
// "simulated, to be validated in pilot with customer baseline".

export const OEM_INTERVAL_DAYS = 21.0;
const OVERDUE_SLOPE = 0.06;
const HOURS_PER_MONTH = 730.0;

export interface Baseline {
  trucks: number;
  major_failures_per_month: number;
  hours_per_major_failure: number;
  minor_unplanned_hours_per_month: number;
  pm_duration_hours: number;
  pm_slip_days: number;
  baseline_interval_days: number;
  cost_per_hour_usd: number;
  major_wo_cost_usd: number;
  pm_wo_cost_usd: number;
  planned_cost_multiplier: number;
  planned_hours_multiplier: number;
  inspection_cost_usd: number;
  event_recall: number; // actionable (>= 24 h lead) recall of the champion model
  false_alarms_per_truck_week: number;
}

export interface Scenario {
  pm_interval_days: number;
  alert_action_rate: number;
  availability_target: number;
}

export const DEFAULT_BASELINE: Baseline = {
  trucks: 60,
  major_failures_per_month: 33.0,
  hours_per_major_failure: 26.0,
  minor_unplanned_hours_per_month: 1700.0,
  pm_duration_hours: 14.0,
  pm_slip_days: 1.6,
  baseline_interval_days: 21.0,
  cost_per_hour_usd: 3500.0,
  major_wo_cost_usd: 26000.0,
  pm_wo_cost_usd: 4200.0,
  planned_cost_multiplier: 0.45,
  planned_hours_multiplier: 0.5,
  inspection_cost_usd: 600.0,
  event_recall: 0.6,
  false_alarms_per_truck_week: 0.12,
};

export function relativeHazard(daysSincePm: number): number {
  const frac = Math.min(daysSincePm / OEM_INTERVAL_DAYS, 1.0);
  return (0.6 + 0.8 * frac) * (1.0 + OVERDUE_SLOPE * Math.max(0.0, daysSincePm - OEM_INTERVAL_DAYS));
}

export function meanCycleHazard(intervalDays: number, slipDays: number, steps = 400): number {
  const cycle = intervalDays + slipDays;
  let s = 0;
  for (let i = 0; i < steps; i++) s += relativeHazard((cycle * (i + 0.5)) / steps);
  return s / steps;
}

export interface SimResult {
  expected_major_failures_per_month: number;
  failures_avoided_per_month: number;
  pm_services_per_month: number;
  physical_availability: number;
  unplanned_down_hours_per_month: number;
  planned_down_hours_per_month: number;
  total_cost_per_month_usd: number;
  alerts_actioned_per_month: number;
}

export function simulate(b: Baseline, s: Scenario): SimResult {
  const rel = meanCycleHazard(s.pm_interval_days, b.pm_slip_days) / meanCycleHazard(b.baseline_interval_days, b.pm_slip_days);
  const failures = b.major_failures_per_month * rel;
  const avoided = failures * b.event_recall * s.alert_action_rate;
  const remaining = failures - avoided;
  const pmPerMonth = (b.trucks * (HOURS_PER_MONTH / 24.0)) / (s.pm_interval_days + b.pm_slip_days);
  const pmHours = pmPerMonth * b.pm_duration_hours;
  const unplannedHours = remaining * b.hours_per_major_failure + b.minor_unplanned_hours_per_month;
  const plannedRepairHours = avoided * b.hours_per_major_failure * b.planned_hours_multiplier;
  const calendar = b.trucks * HOURS_PER_MONTH;
  const availability = 1.0 - (pmHours + unplannedHours + plannedRepairHours) / calendar;
  const weeks = HOURS_PER_MONTH / (24 * 7);
  const alertsActioned = avoided + b.false_alarms_per_truck_week * b.trucks * weeks * s.alert_action_rate;
  const cost =
    (pmHours + unplannedHours + plannedRepairHours) * b.cost_per_hour_usd +
    remaining * b.major_wo_cost_usd +
    avoided * b.major_wo_cost_usd * b.planned_cost_multiplier +
    pmPerMonth * b.pm_wo_cost_usd +
    alertsActioned * b.inspection_cost_usd;
  return {
    expected_major_failures_per_month: failures,
    failures_avoided_per_month: avoided,
    pm_services_per_month: pmPerMonth,
    physical_availability: availability,
    unplanned_down_hours_per_month: unplannedHours,
    planned_down_hours_per_month: pmHours + plannedRepairHours,
    total_cost_per_month_usd: cost,
    alerts_actioned_per_month: alertsActioned,
  };
}

export interface Comparison {
  inputs: Scenario;
  baseline: SimResult;
  scenario: SimResult;
  delta_availability_pts: number;
  failures_avoided_vs_baseline_per_month: number;
  usd_impact_per_month: number;
  usd_impact_per_year: number;
  availability_gap_pts: number;
  meets_target: boolean;
  label: string;
}

export function compare(b: Baseline, s: Scenario): Comparison {
  const base = simulate(b, { pm_interval_days: b.baseline_interval_days, alert_action_rate: 0, availability_target: s.availability_target });
  const scen = simulate(b, s);
  const usdMonth = base.total_cost_per_month_usd - scen.total_cost_per_month_usd;
  return {
    inputs: s,
    baseline: base,
    scenario: scen,
    delta_availability_pts: (scen.physical_availability - base.physical_availability) * 100,
    failures_avoided_vs_baseline_per_month:
      base.expected_major_failures_per_month - scen.expected_major_failures_per_month + scen.failures_avoided_per_month,
    usd_impact_per_month: usdMonth,
    usd_impact_per_year: usdMonth * 12,
    availability_gap_pts: (s.availability_target - scen.physical_availability) * 100,
    meets_target: scen.physical_availability >= s.availability_target,
    label: 'simulated, to be validated in pilot with customer baseline',
  };
}
