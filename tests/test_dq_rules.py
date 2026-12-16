"""DQ rules: SQL expectations and their pandas mirror agree, and they catch the injected defects."""
import pandas as pd

from dq_rules import PSI_TO_BAR, TELEMETRY_RANGES, TELEMETRY_RULES, f_to_c


def normalize(tel: pd.DataFrame) -> pd.DataFrame:
    t = tel.copy()
    imp = t["temp_unit"] == "F"
    for c in ["engine_coolant_temp_c", "transmission_oil_temp_c", "brake_temp_c"]:
        t.loc[imp, c] = f_to_c(t.loc[imp, c])
    t.loc[t["pressure_unit"] == "psi", "hydraulic_pressure_bar"] *= PSI_TO_BAR
    return t


def failing(t: pd.DataFrame) -> pd.Series:
    bad = t["truck_id"].isna() | ~t["truck_id"].fillna("").str.match(r"^T\d{3}$")
    for col, (lo, hi) in TELEMETRY_RANGES.items():
        bad |= ~t[col].between(lo, hi)
    return bad


def test_every_range_has_a_sql_rule():
    sql = " ".join(TELEMETRY_RULES.values())
    for col, (lo, hi) in TELEMETRY_RANGES.items():
        assert f"{col} BETWEEN {lo} AND {hi}" in sql


def test_rules_catch_injected_defects(small_tables):
    tel, _, _ = small_tables
    t = normalize(tel)
    bad = failing(t)
    assert bad[t["hydraulic_pressure_bar"] < 0].all()
    assert bad[t["engine_coolant_temp_c"] > 200].all()
    assert bad[t["truck_id"].isna()].all()
    assert 0 < bad.mean() < 0.02                                # quarantine stays small (quality-gate threshold)


def test_unit_normalisation_brings_imperial_trucks_in_range(small_tables):
    tel, _, _ = small_tables
    t = normalize(tel)
    imp = t[t["temp_unit"] == "F"]
    if len(imp):
        assert imp["engine_coolant_temp_c"].median() < 120     # degF converted to degC
        assert imp["hydraulic_pressure_bar"].median() < 400    # psi converted to bar
