"""Vectorised haul-truck telemetry synthesis (5-minute intervals).

Physics-inspired, not physics-accurate: each signal = baseline + haul-cycle effect + ambient effect +
failure-mode precursor ramp + nuisance excursion + noise. Precursor signatures:

  hydraulic_leak       hydraulic pressure drops (up to -38 bar) and gets noisier; fuel rate creeps up
  cooling_degradation  engine coolant temperature rises (up to +17 C, stronger when loaded)
  transmission_wear    transmission oil temperature rises (+14 C) and vibration RMS increases
  brake_fade           brake temperature rises on loaded downhill/empty return (+85 C), vibration up
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from .events import TruckHistory
from .fleet import CRUSHERS, IMPERIAL_TRUCKS, PIT_CRUSHER, PITS, SHOVELS, pseudonymize

STEP_MIN = 5
STEPS_PER_DAY = 24 * 60 // STEP_MIN
LOCAL_UTC_OFFSET_H = -3  # site local time (Chile summer time) used for shifts and raw timestamps



def _cycle_phases(cycle_steps: int) -> np.ndarray:
    base = ["queue", "loading", "haul_loaded", "haul_loaded", "dump", "haul_empty", "haul_empty"]
    if cycle_steps >= 8:
        base.insert(3, "haul_loaded")
    if cycle_steps >= 9:
        base.insert(0, "queue")
    return np.array(base)


def _ramp(hours: np.ndarray, onset: float, end: float, power: float = 1.6) -> np.ndarray:
    x = np.clip((hours - onset) / max(end - onset, 1e-6), 0.0, 1.0)
    x[(hours < onset) | (hours >= end)] = 0.0
    return x ** power


def _bump(hours: np.ndarray, start: float, end: float) -> np.ndarray:
    x = np.zeros_like(hours)
    m = (hours >= start) & (hours < end)
    if m.any():
        x[m] = np.sin(np.pi * (hours[m] - start) / (end - start))
    return x


def synthesize_truck(hist: TruckHistory, rng: np.random.Generator, start_ts: pd.Timestamp, days: int,
                     operator_pool: list[str]) -> pd.DataFrame:
    tr = hist.truck
    n = days * STEPS_PER_DAY
    step = np.arange(n)
    hours = step * STEP_MIN / 60.0
    local_hour = (hours + LOCAL_UTC_OFFSET_H) % 24

    # ---- availability mask: no telemetry while the truck is in the workshop ----
    up = np.ones(n, dtype=bool)
    for s, e in hist.downtime:
        up &= ~((hours >= s) & (hours < e))

    # ---- haul cycle ----
    cyc = _cycle_phases(tr.cycle_steps)
    phase = cyc[(step + tr.phase_offset) % len(cyc)].astype(object)
    shift_change = ((local_hour >= 7.5) & (local_hour < 8.5)) | ((local_hour >= 19.5) & (local_hour < 20.5))
    blast = (local_hour >= 13.0) & (local_hour < 13.5)  # daily blasting window, pit cleared
    random_delay = rng.random(n) < 0.04
    parked = shift_change | blast | random_delay
    phase[parked] = "parked"

    loaded = (phase == "haul_loaded") | (phase == "dump")
    empty_downhill = phase == "haul_empty"

    # ---- ambient (high-altitude desert: cold nights, warm days) ----
    ambient = 9 + 9 * np.sin(2 * np.pi * (local_hour - 9) / 24) + rng.normal(0, 1.0, n)

    # ---- precursor severities ----
    sev = {m: np.zeros(n) for m in ["hydraulic_leak", "cooling_degradation", "transmission_wear", "brake_fade"]}
    for f in hist.failures:
        if f.precursor_strength > 0:
            sev[f.failure_mode] = np.maximum(
                sev[f.failure_mode], f.precursor_strength * _ramp(hours, f.precursor_onset_hour, f.failure_hour))
    for nz in hist.nuisances:
        sev[nz.mode_like] = np.maximum(sev[nz.mode_like], nz.amplitude * _bump(hours, nz.start_hour, nz.end_hour))

    # per-truck baseline offsets + slow drift (sensor ageing)
    off = rng.normal(0, 1, 6)
    drift = np.cumsum(rng.normal(0, 0.002, n))

    payload = np.where(loaded, rng.normal(232, 9, n), 0.0)
    payload = np.where(phase == "loading", rng.uniform(60, 200, n), payload)
    payload = np.clip(payload, 0, 290)

    speed = np.select(
        [phase == "haul_loaded", phase == "haul_empty", phase == "dump", phase == "loading", phase == "queue"],
        [rng.normal(15, 2.5, n), rng.normal(36, 4, n), rng.normal(3, 1, n), rng.normal(0.5, 0.4, n),
         rng.normal(1.5, 1, n)],
        default=0.0)
    speed = speed - 6 * sev["brake_fade"] * empty_downhill  # operators slow down when brakes fade
    speed = np.clip(speed, 0, 60)

    coolant = (84 + 1.5 * off[0] + 6 * loaded + 0.25 * (ambient - 9) + drift
               + 17 * sev["cooling_degradation"] * (0.7 + 0.5 * loaded)
               + 2.5 * sev["transmission_wear"]
               + rng.normal(0, 2.0, n))
    hyd = (212 + 3 * off[1] + 28 * (phase == "dump") + 6 * loaded
           - 38 * sev["hydraulic_leak"]
           + rng.normal(0, 6.0, n) * (1 + 1.0 * sev["hydraulic_leak"]))
    trans = (79 + 1.5 * off[2] + 7 * loaded + 0.15 * (ambient - 9)
             + 14 * sev["transmission_wear"] + 3 * sev["cooling_degradation"]
             + rng.normal(0, 2.5, n))
    brake = (140 + 8 * off[3] + 65 * empty_downhill + 15 * loaded
             + 85 * sev["brake_fade"] * (0.4 + 0.9 * empty_downhill)
             + rng.normal(0, 14, n))
    vib = (2.1 + 0.1 * off[4] + 0.6 * loaded + 0.25 * (speed / 40)
           + 1.1 * sev["transmission_wear"] + 0.4 * sev["brake_fade"]
           + np.abs(rng.normal(0, 0.25, n)))
    fuel = np.select([phase == "haul_loaded", phase == "haul_empty", phase == "parked"],
                     [rng.normal(285, 18, n), rng.normal(150, 12, n), rng.normal(38, 5, n)],
                     default=rng.normal(95, 10, n))
    fuel = fuel * (1 + 0.06 * sev["hydraulic_leak"] + 0.04 * sev["cooling_degradation"])

    # ---- location: interpolate pit centre <-> crusher by phase ----
    pit = PITS[tr.pit_id]
    cr = CRUSHERS[PIT_CRUSHER[tr.pit_id]]
    sh_ids = [s for s, v in SHOVELS.items() if v[0] == tr.pit_id]
    sh = SHOVELS[sh_ids[tr.phase_offset % len(sh_ids)]]
    frac = np.select([phase == "loading", phase == "queue", phase == "haul_loaded", phase == "dump",
                      phase == "haul_empty"],
                     [0.0, 0.05, rng.uniform(0.15, 0.85, n), 1.0, rng.uniform(0.15, 0.85, n)], default=0.3)
    lat0, lon0 = pit[1] + sh[1], pit[2] + sh[2]
    lat = lat0 + frac * (cr[1] - lat0) + rng.normal(0, 0.0004, n)
    lon = lon0 + frac * (cr[2] - lon0) + rng.normal(0, 0.0004, n)
    zone = np.select([phase == "loading", phase == "queue", phase == "haul_loaded", phase == "dump",
                      phase == "haul_empty", phase == "parked"],
                     ["shovel_loading", "shovel_queue", "haul_road_loaded", "crusher_dump",
                      "haul_road_empty", "parked"], default="other")

    # ---- shift + operator (pseudonymised) ----
    local_ts = start_ts + pd.to_timedelta(hours + LOCAL_UTC_OFFSET_H, unit="h")
    is_day = (local_hour >= 8) & (local_hour < 20)
    # night shift that starts at 20:00 belongs to that calendar date
    shift_date = (local_ts - pd.to_timedelta(np.where(local_hour < 8, 1, 0), unit="D")).strftime("%Y%m%d")
    shift_code = np.where(is_day, "D", "N")
    shift_id = np.char.add(np.char.add("S", shift_date.to_numpy().astype(str)), np.char.add("-", shift_code))
    day_idx = (hours // 24).astype(int)
    op_idx = (day_idx * 2 + (~is_day).astype(int) + int(tr.truck_id[1:])) % len(operator_pool)
    operator = np.array(operator_pool, dtype=object)[op_idx]

    df = pd.DataFrame({
        "truck_id": tr.truck_id,
        "event_ts_utc": start_ts + pd.to_timedelta(hours, unit="h"),
        "engine_coolant_temp_c": coolant.round(2),
        "hydraulic_pressure_bar": hyd.round(2),
        "transmission_oil_temp_c": trans.round(2),
        "brake_temp_c": brake.round(2),
        "vibration_rms": vib.round(3),
        "payload_tons": payload.round(1),
        "speed_kph": speed.round(1),
        "fuel_rate_lph": fuel.round(1),
        "pit_id": tr.pit_id,
        "zone": zone,
        "lat": lat.round(6),
        "lon": lon.round(6),
        "shift_id": shift_id,
        "operator_id": operator,
    })
    df = df[up].reset_index(drop=True)

    # legacy gateways report imperial units -> exercises unit normalisation in silver
    if tr.truck_id in IMPERIAL_TRUCKS:
        for c in ["engine_coolant_temp_c", "transmission_oil_temp_c", "brake_temp_c"]:
            df[c] = (df[c] * 9 / 5 + 32).round(2)
        df["hydraulic_pressure_bar"] = (df["hydraulic_pressure_bar"] * 14.5038).round(1)
        df["temp_unit"], df["pressure_unit"] = "F", "psi"
    else:
        df["temp_unit"], df["pressure_unit"] = "C", "bar"
    return df


def inject_quality_issues(df: pd.DataFrame, rng: np.random.Generator) -> pd.DataFrame:
    """Realistic historian/gateway defects so silver expectations and quarantine have work to do."""
    n = len(df)
    out = df.copy()
    glitch = rng.random(n) < 0.0008
    out.loc[glitch, "hydraulic_pressure_bar"] = -999.0          # sensor fault sentinel
    hot = rng.random(n) < 0.0004
    out.loc[hot, "engine_coolant_temp_c"] = 412.0                # out-of-range spike
    neg = rng.random(n) < 0.0003
    out.loc[neg, "payload_tons"] = -15.0                          # strain gauge calibration error
    nulls = rng.random(n) < 0.0002
    out.loc[nulls, "truck_id"] = None                             # gateway lost asset tag
    dups = out.sample(frac=0.004, random_state=int(rng.integers(0, 1_000_000)))  # resend duplicates
    return pd.concat([out, dups], ignore_index=True)


def to_raw_format(df: pd.DataFrame) -> pd.DataFrame:
    """Render timestamps the way the site historian exports them: ISO-8601 local time with offset."""
    out = df.copy()
    local = out["event_ts_utc"] + pd.Timedelta(hours=LOCAL_UTC_OFFSET_H)
    out["event_ts"] = local.dt.strftime("%Y-%m-%dT%H:%M:%S") + "-03:00"
    return out.drop(columns=["event_ts_utc"])


def operator_pool(pit_id: str, size: int = 48) -> list[str]:
    return [f"OP-{pseudonymize(f'{pit_id}-{i}')}" for i in range(size)]
