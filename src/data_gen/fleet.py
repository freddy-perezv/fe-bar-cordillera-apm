"""Static fleet, site geometry and reference data for the fictional Cordillera Minerals mine.

Everything here is synthetic. Coordinates place the fictional mine in a generic high-Andes
location; they do not correspond to any real operation.
"""
from __future__ import annotations

import hashlib
import json
import math
from dataclasses import dataclass

PITS = {
    # pit_id: (display name, centre lat, centre lon, semi-axis lat deg, semi-axis lon deg, bench elevation m)
    "PIT_NORTE": ("Pit Norte", -24.2050, -69.0700, 0.0110, 0.0140, 3150),
    "PIT_SUR": ("Pit Sur", -24.2400, -69.0650, 0.0095, 0.0120, 3080),
    "PIT_ESTE": ("Pit Este", -24.2220, -69.0280, 0.0080, 0.0100, 3210),
}
CRUSHERS = {
    "CR01": ("Primary Crusher 1", -24.2180, -69.0480),
    "CR02": ("Primary Crusher 2", -24.2290, -69.0420),
}
SHOVELS = {
    # shovel_id: (pit_id, offset lat, offset lon)
    "SH01": ("PIT_NORTE", -0.003, -0.004),
    "SH02": ("PIT_NORTE", 0.003, 0.004),
    "SH03": ("PIT_SUR", 0.000, -0.003),
    "SH04": ("PIT_ESTE", 0.002, 0.002),
}
PIT_CRUSHER = {"PIT_NORTE": "CR01", "PIT_SUR": "CR02", "PIT_ESTE": "CR02"}

FAILURE_MODES = ["hydraulic_leak", "cooling_degradation", "transmission_wear", "brake_fade"]
FAILURE_MODE_PROBS = [0.30, 0.25, 0.20, 0.25]
MINOR_FAILURE_CODES = ["tire_cut", "electrical_fault", "auto_lube_fault", "cab_hvac", "sensor_fault"]

IMPERIAL_TRUCKS = {"T013", "T037", "T052"}  # legacy telemetry gateways report degF / psi


@dataclass(frozen=True)
class Truck:
    truck_id: str
    pit_id: str
    model_class: str
    commissioning_year: int
    frailty: float          # relative hazard multiplier (older trucks fail more)
    cycle_steps: int        # haul cycle length in 5-minute steps
    phase_offset: int


def pseudonymize(value: str, salt: str = "cordillera-synthetic") -> str:
    """Deterministic, non-reversible pseudonym (no real identities exist in this dataset)."""
    return hashlib.sha256(f"{salt}:{value}".encode()).hexdigest()[:10].upper()


def build_fleet(rng, trucks_per_pit: dict[str, int]) -> list[Truck]:
    trucks: list[Truck] = []
    n = 0
    for pit_id, count in trucks_per_pit.items():
        for _ in range(count):
            n += 1
            year = int(rng.choice([2014, 2016, 2018, 2020, 2022, 2024], p=[0.12, 0.18, 0.22, 0.2, 0.18, 0.1]))
            age = 2026 - year
            frailty = float(math.exp(rng.normal(0.0, 0.15)) * (0.75 + 0.05 * age))
            trucks.append(
                Truck(
                    truck_id=f"T{n:03d}",
                    pit_id=pit_id,
                    model_class="ultra_class_240t" if n % 5 else "ultra_class_220t",
                    commissioning_year=year,
                    frailty=round(frailty, 4),
                    cycle_steps=int(rng.integers(7, 10)),
                    phase_offset=int(rng.integers(0, 9)),
                )
            )
    return trucks


def _ellipse(lat, lon, a, b, n=24):
    pts = []
    for i in range(n + 1):
        ang = 2 * math.pi * i / n
        # slight irregularity so pits do not look like perfect ellipses
        r = 1 + 0.06 * math.sin(3 * ang) + 0.04 * math.cos(5 * ang)
        pts.append([round(lon + b * r * math.cos(ang), 6), round(lat + a * r * math.sin(ang), 6)])
    return pts


def pit_geometry_features() -> list[dict]:
    """GeoJSON features: pit outlines, crushers, shovels and haul roads (lon/lat order)."""
    feats = []
    for pit_id, (name, lat, lon, a, b, elev) in PITS.items():
        feats.append({
            "type": "Feature",
            "properties": {"feature_id": pit_id, "feature_type": "pit", "name": name, "pit_id": pit_id,
                           "bench_elevation_m": elev},
            "geometry": {"type": "Polygon", "coordinates": [_ellipse(lat, lon, a, b)]},
        })
    for cid, (name, lat, lon) in CRUSHERS.items():
        feats.append({
            "type": "Feature",
            "properties": {"feature_id": cid, "feature_type": "crusher", "name": name, "pit_id": None,
                           "bench_elevation_m": 3300},
            "geometry": {"type": "Point", "coordinates": [lon, lat]},
        })
    for sid, (pit_id, dlat, dlon) in SHOVELS.items():
        _, lat, lon, *_ = PITS[pit_id]
        feats.append({
            "type": "Feature",
            "properties": {"feature_id": sid, "feature_type": "shovel", "name": f"Electric Rope Shovel {sid}",
                           "pit_id": pit_id, "bench_elevation_m": PITS[pit_id][5] - 120},
            "geometry": {"type": "Point", "coordinates": [round(lon + dlon, 6), round(lat + dlat, 6)]},
        })
    for pit_id, cid in PIT_CRUSHER.items():
        _, plat, plon, *_ = PITS[pit_id]
        _, clat, clon = CRUSHERS[cid]
        mid = [round((plon + clon) / 2 + 0.002, 6), round((plat + clat) / 2 - 0.001, 6)]
        feats.append({
            "type": "Feature",
            "properties": {"feature_id": f"ROAD_{pit_id}_{cid}", "feature_type": "haul_road",
                           "name": f"Haul road {PITS[pit_id][0]} -> {CRUSHERS[cid][0]}", "pit_id": pit_id,
                           "bench_elevation_m": None},
            "geometry": {"type": "LineString", "coordinates": [[plon, plat], mid, [clon, clat]]},
        })
    return feats


def pit_geometry_geojson() -> str:
    return json.dumps({"type": "FeatureCollection", "features": pit_geometry_features()})
