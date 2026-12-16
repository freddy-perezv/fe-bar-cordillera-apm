// Parity test: the TypeScript simulator must match the Python reference (src/ml/whatif.py).
// Reference values generated with `python -c "from src.ml.whatif import *; ..."` (see tests/test_whatif.py).
import { describe, expect, test } from 'vitest';
import { compare, DEFAULT_BASELINE } from './whatif';
import { extractCitations } from './copilot';

const REF = [
  { in: [21, 0, 0.93], usd_month: 0.0, avail: 0.91578696, avoided: 0.0 },
  { in: [21, 0.7, 0.93], usd_month: 807372.0, avail: 0.91990066, avoided: 13.86 },
  { in: [17, 0.5, 0.93], usd_month: -97410.6666, avail: 0.91444443, avoided: 11.661778 },
  { in: [28, 0.7, 0.95], usd_month: 1269765.8599, avail: 0.9231872, avoided: 10.37534 },
];

describe('what-if simulator parity with Python', () => {
  for (const r of REF) {
    test(`interval=${r.in[0]} action=${r.in[1]}`, () => {
      const c = compare(DEFAULT_BASELINE, { pm_interval_days: r.in[0], alert_action_rate: r.in[1], availability_target: r.in[2] });
      expect(c.usd_impact_per_month).toBeCloseTo(r.usd_month, 2);
      expect(c.scenario.physical_availability).toBeCloseTo(r.avail, 7);
      expect(c.failures_avoided_vs_baseline_per_month).toBeCloseTo(r.avoided, 5);
    });
  }
  test('status quo has zero impact', () => {
    const c = compare(DEFAULT_BASELINE, { pm_interval_days: 21, alert_action_rate: 0, availability_target: 0.93 });
    expect(c.usd_impact_per_month).toBe(0);
    expect(c.label).toContain('simulated');
  });
});

describe('copilot citations', () => {
  test('extracts manual and work-order tags', () => {
    expect(extractCitations('Limit is 170 bar [CM-COND-006 §2.1] and see [WO-2026000123].')).toEqual(['CM-COND-006§2.1', 'WO-2026000123']);
  });
});
