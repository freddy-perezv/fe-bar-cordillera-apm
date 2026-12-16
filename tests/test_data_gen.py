"""Synthetic data generator: reproducibility, schema, realism and injected data-quality defects."""
import json

import numpy as np
import pandas as pd

from src.data_gen.events import pm_age_factor
from src.data_gen.fleet import FAILURE_MODES, IMPERIAL_TRUCKS, pit_geometry_features
from src.data_gen.generate import simulate

TELEMETRY_FIELDS = {"truck_id", "event_ts", "engine_coolant_temp_c", "hydraulic_pressure_bar", "transmission_oil_temp_c",
                    "brake_temp_c", "vibration_rms", "payload_tons", "speed_kph", "fuel_rate_lph", "pit_id", "zone",
                    "lat", "lon", "shift_id", "operator_id"}


def test_simulation_is_deterministic(cfg):
    _, h1, _ = simulate(cfg, days=30, n_trucks=5)
    _, h2, _ = simulate(cfg, days=30, n_trucks=5)
    f1 = [(f.truck_id, f.failure_mode, round(f.failure_hour, 6)) for h in h1 for f in h.failures]
    f2 = [(f.truck_id, f.failure_mode, round(f.failure_hour, 6)) for h in h2 for f in h.failures]
    assert f1 == f2 and len(f1) > 0


def test_full_fleet_shape(cfg):
    fleet, hist, days = simulate(cfg)
    assert len(fleet) == 60 and days == 180
    assert {t.pit_id for t in fleet} == {"PIT_NORTE", "PIT_SUR", "PIT_ESTE"}
    n_fail = sum(len(h.failures) for h in hist)
    assert 150 <= n_fail <= 300, n_fail                       # ~1 major failure / truck / month
    modes = {f.failure_mode for h in hist for f in h.failures}
    assert modes == set(FAILURE_MODES)


def test_precursor_window_24_to_96_hours(cfg):
    _, hist, _ = simulate(cfg, days=90, n_trucks=20)
    leads = [f.lead_hours for h in hist for f in h.failures]
    assert min(leads) >= 6 and max(leads) <= 96               # clipped only when a repair precedes it
    assert np.median(leads) > 40
    sudden = np.mean([f.precursor_strength == 0 for h in hist for f in h.failures])
    assert 0.0 < sudden < 0.3                                  # some failures are not predictable


def test_pm_overdue_increases_hazard():
    assert pm_age_factor(1, 21, 0.06) < pm_age_factor(20, 21, 0.06) < pm_age_factor(30, 21, 0.06)


def test_telemetry_schema_and_units(small_tables):
    tel, _, _ = small_tables
    assert TELEMETRY_FIELDS <= set(tel.columns)
    assert tel["event_ts"].str.endswith("-03:00").all()       # historian exports local time with offset
    imperial = tel[tel["truck_id"].isin(IMPERIAL_TRUCKS)]
    if len(imperial):
        assert (imperial["temp_unit"] == "F").all() and (imperial["pressure_unit"] == "psi").all()


def test_injected_quality_defects_present(small_tables):
    tel, _, _ = small_tables
    assert tel["truck_id"].isna().sum() > 0                    # lost asset tags
    assert (tel["hydraulic_pressure_bar"] == -999).sum() > 0   # sensor fault sentinel
    dup = tel.dropna(subset=["truck_id"]).duplicated(["truck_id", "event_ts"]).sum()
    assert dup > 0                                             # resend duplicates


def test_operator_ids_are_pseudonymised(small_tables):
    tel, _, _ = small_tables
    assert tel["operator_id"].str.match(r"^OP-[0-9A-F]{10}$").all()


def test_work_orders(small_tables):
    _, wo, truth = small_tables
    assert {"wo_id", "truck_id", "wo_type", "priority", "status", "failure_code", "parts_cost_usd", "labor_hours",
            "opened_ts", "closed_ts", "crew_id"} <= set(wo.columns)
    assert set(wo["wo_type"]) <= {"preventive", "corrective", "inspection"}
    majors = wo[wo["failure_code"].str.lower().isin(FAILURE_MODES)]
    observed = truth[truth["observed_in_window"]]
    assert len(majors.drop_duplicates("wo_id")) == len(observed)   # every observed failure has a corrective WO


def test_geometry_is_valid_geojson():
    feats = pit_geometry_features()
    kinds = {f["properties"]["feature_type"] for f in feats}
    assert kinds == {"pit", "crusher", "shovel", "haul_road"}
    for f in feats:
        json.dumps(f["geometry"])
        if f["geometry"]["type"] == "Polygon":
            ring = f["geometry"]["coordinates"][0]
            assert ring[0] == ring[-1]                          # closed ring
