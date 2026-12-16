import pandas as pd

from src.genie.compare import results_match


def test_match_ignores_order_names_and_extra_columns():
    exp = pd.DataFrame({"pit_id": ["PIT_NORTE", "PIT_SUR"], "availability": [0.9312, 0.9120]})
    got = pd.DataFrame({"pit": ["PIT_SUR", "PIT_NORTE"], "avail_pct": [91.2, 93.12], "trucks": [20, 24]})
    assert results_match(exp, got)[0]


def test_mismatch_detected():
    exp = pd.DataFrame({"truck_id": ["T001", "T002"], "risk": [0.6, 0.5]})
    assert not results_match(exp, pd.DataFrame({"truck_id": ["T001", "T003"], "risk": [0.6, 0.5]}))[0]
    assert not results_match(exp, pd.DataFrame({"truck_id": ["T001"], "risk": [0.6]}))[0]
    assert not results_match(exp, pd.DataFrame({"truck_id": ["T001", "T002"], "risk": [0.6, 0.45]}))[0]
