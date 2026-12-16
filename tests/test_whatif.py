"""Python reference of the What-if simulator; the same values pin app/server/lib/whatif.test.ts (parity)."""
import pytest

from src.ml.whatif import Baseline, Scenario, compare

REF = [((21, 0, 0.93), 0.0, 0.91578696, 0.0),
       ((21, 0.7, 0.93), 807372.0, 0.91990066, 13.86),
       ((17, 0.5, 0.93), -97410.6666, 0.91444443, 11.661778),
       ((28, 0.7, 0.95), 1269765.8599, 0.9231872, 10.37534)]


@pytest.mark.parametrize("inp,usd,avail,avoided", REF)
def test_reference_values(inp, usd, avail, avoided):
    r = compare(Baseline(), Scenario(*inp))
    assert r["usd_impact_per_month"] == pytest.approx(usd, abs=0.01)
    assert r["scenario"]["physical_availability"] == pytest.approx(avail, abs=1e-7)
    assert r["failures_avoided_vs_baseline_per_month"] == pytest.approx(avoided, abs=1e-5)


def test_more_action_avoids_more_failures():
    lo = compare(Baseline(), Scenario(21, 0.3, 0.93))
    hi = compare(Baseline(), Scenario(21, 0.9, 0.93))
    assert hi["failures_avoided_vs_baseline_per_month"] > lo["failures_avoided_vs_baseline_per_month"]
    assert hi["label"].startswith("simulated")


def test_longer_pm_interval_raises_failures():
    a = compare(Baseline(), Scenario(21, 0, 0.93))["scenario"]["expected_major_failures_per_month"]
    b = compare(Baseline(), Scenario(35, 0, 0.93))["scenario"]["expected_major_failures_per_month"]
    assert b > a
