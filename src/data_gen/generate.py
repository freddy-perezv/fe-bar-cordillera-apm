"""Generate the full synthetic Cordillera Minerals dataset (fixed seed, reproducible).

Usage (local):      python -m src.data_gen.generate --out /tmp/cordillera_landing [--days 30 --trucks 6]
Usage (Databricks): called from src/jobs/01_generate_synthetic.py with out=/Volumes/fe_bar_cordillera/bronze/landing

Output layout (landing zone, consumed by Auto Loader):
  telemetry/telemetry_YYYYMMDD.parquet     one file per day, all trucks (historian daily export)
  cmms/work_orders_YYYYWW.csv              one file per ISO week (CMMS weekly extract)
  pit_geometry/pit_geometry.jsonl          one GeoJSON feature per line
  operators_shifts/operators_shifts.csv    pseudonymised roster
  manuals/*.md                             maintenance manuals / SOPs for RAG
  ../ground_truth/failure_events_truth.csv ground truth (precursor onset) - training/eval only
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
from pathlib import Path

import numpy as np
import pandas as pd
import yaml

from .events import simulate_truck
from .fleet import build_fleet, pit_geometry_features, pseudonymize
from .telemetry import inject_quality_issues, operator_pool, synthesize_truck, to_raw_format

ROOT = Path(__file__).resolve().parents[2]
CREWS = [f"CREW-{c}" for c in "ABCDEFGH"]


def load_config(path: str | os.PathLike | None = None) -> dict:
    path = Path(path) if path else ROOT / "config" / "business_assumptions.yml"
    with open(path) as fh:
        return yaml.safe_load(fh)


def simulate(cfg: dict, days: int | None = None, n_trucks: int | None = None):
    """Return (fleet, histories) - pure simulation, no I/O. Deterministic for a given seed."""
    sim = cfg["simulation"]
    days = days or sim["days"]
    rng = np.random.default_rng(sim["seed"])
    fleet = build_fleet(rng, cfg["fleet"]["trucks_per_pit"])
    if n_trucks:
        fleet = fleet[:n_trucks]
    histories = []
    for i, tr in enumerate(fleet):
        trng = np.random.default_rng(sim["seed"] * 1000 + i)
        histories.append(simulate_truck(tr, trng, cfg, days))
    return fleet, histories, days


def work_orders_frame(histories, start_ts: pd.Timestamp, days: int, seed: int) -> pd.DataFrame:
    rng = np.random.default_rng(seed + 7)
    cutoff = days * 24.0
    rows = []
    for hist in histories:
        for wo in hist.work_orders:
            if wo.opened_hour >= cutoff or wo.opened_hour < -24 * 30:
                continue
            closed = wo.closed_hour
            if closed is None:
                status = "scheduled"
            elif closed > cutoff:
                status, closed = "in_progress", None
            else:
                status = "closed"
            rows.append({
                "truck_id": wo.truck_id, "wo_type": wo.wo_type, "priority": wo.priority, "status": status,
                "failure_code": wo.failure_code, "parts_cost_usd": wo.parts_cost_usd,
                "labor_hours": wo.labor_hours,
                "opened_ts": start_ts + pd.Timedelta(hours=max(wo.opened_hour, 0.0)),
                "closed_ts": (start_ts + pd.Timedelta(hours=closed)) if closed is not None else pd.NaT,
                "due_ts": (start_ts + pd.Timedelta(hours=wo.due_hour)) if wo.due_hour is not None else pd.NaT,
                "causes_downtime": wo.downtime, "planned": wo.planned,
                "crew_id": str(rng.choice(CREWS)),
            })
    df = pd.DataFrame(rows).sort_values("opened_ts").reset_index(drop=True)
    df.insert(0, "wo_id", [f"WO-{2026}{i:06d}" for i in range(1, len(df) + 1)])
    # a few CMMS hygiene issues for silver to handle
    bad = rng.random(len(df)) < 0.003
    df.loc[bad, "failure_code"] = df.loc[bad, "failure_code"].str.upper()   # inconsistent code casing
    dup = df.sample(n=max(1, len(df) // 400), random_state=seed)            # double-exported WOs
    return pd.concat([df, dup], ignore_index=True)


def failure_truth_frame(histories, start_ts: pd.Timestamp, days: int) -> pd.DataFrame:
    rows = []
    for hist in histories:
        for f in hist.failures:
            rows.append({
                "truck_id": f.truck_id, "failure_mode": f.failure_mode,
                "failure_ts": start_ts + pd.Timedelta(hours=f.failure_hour),
                "precursor_onset_ts": start_ts + pd.Timedelta(hours=f.precursor_onset_hour),
                "lead_hours": round(f.lead_hours, 2), "repair_hours": round(f.repair_hours, 2),
                "precursor_strength": round(f.precursor_strength, 3),
                "observed_in_window": f.failure_hour < days * 24,
            })
    return pd.DataFrame(rows)


def operators_shifts_frame(fleet, start_ts: pd.Timestamp, days: int) -> pd.DataFrame:
    rows = []
    pools = {p: operator_pool(p) for p in {t.pit_id for t in fleet}}
    for d in range(days):
        date = (start_ts + pd.Timedelta(days=d)).strftime("%Y%m%d")
        for s_i, s in enumerate(["D", "N"]):
            for tr in fleet:
                pool = pools[tr.pit_id]
                op = pool[(d * 2 + s_i + int(tr.truck_id[1:])) % len(pool)]
                rows.append({"shift_id": f"S{date}-{s}", "shift_date": date, "shift": "day" if s == "D" else "night",
                             "pit_id": tr.pit_id, "truck_id": tr.truck_id, "operator_id": op,
                             "crew": f"PIT-CREW-{pseudonymize(tr.pit_id + s)[:4]}"})
    return pd.DataFrame(rows)


def fleet_frame(fleet) -> pd.DataFrame:
    return pd.DataFrame([t.__dict__ for t in fleet])


def generate(out_dir: str, cfg: dict | None = None, days: int | None = None, n_trucks: int | None = None,
             ground_truth_dir: str | None = None, write_telemetry: bool = True) -> dict:
    cfg = cfg or load_config()
    fleet, histories, days = simulate(cfg, days, n_trucks)
    start_ts = pd.Timestamp(cfg["simulation"]["start_date"], tz="UTC")
    seed = cfg["simulation"]["seed"]
    out = Path(out_dir)
    for sub in ["telemetry", "cmms", "pit_geometry", "operators_shifts", "manuals", "fleet"]:
        p = out / sub
        if p.exists():
            shutil.rmtree(p)
        p.mkdir(parents=True, exist_ok=True)

    stats = {"days": days, "trucks": len(fleet)}
    if write_telemetry:
        frames = []
        for i, hist in enumerate(histories):
            trng = np.random.default_rng(seed * 7919 + i)
            df = synthesize_truck(hist, trng, start_ts, days, operator_pool(hist.truck.pit_id))
            frames.append(inject_quality_issues(df, trng))
        tel = to_raw_format(pd.concat(frames, ignore_index=True))
        tel["_day"] = tel["event_ts"].str.slice(0, 10).str.replace("-", "")
        for day, part in tel.groupby("_day", sort=True):
            part.drop(columns=["_day"]).to_parquet(out / "telemetry" / f"telemetry_{day}.parquet", index=False)
        stats["telemetry_rows"] = int(len(tel))
        stats["telemetry_files"] = int(tel["_day"].nunique())

    wo = work_orders_frame(histories, start_ts, days, seed)
    wo["_wk"] = wo["opened_ts"].dt.strftime("%G%V")
    for wk, part in wo.groupby("_wk"):
        part.drop(columns=["_wk"]).to_csv(out / "cmms" / f"work_orders_{wk}.csv", index=False,
                                          date_format="%Y-%m-%dT%H:%M:%SZ")
    stats["work_orders"] = int(len(wo))

    with open(out / "pit_geometry" / "pit_geometry.jsonl", "w") as fh:
        for feat in pit_geometry_features():
            fh.write(json.dumps({**feat["properties"], "geometry_type": feat["geometry"]["type"],
                                 "geometry_json": json.dumps(feat["geometry"])}) + "\n")
    operators_shifts_frame(fleet, start_ts, days).to_csv(out / "operators_shifts" / "operators_shifts.csv",
                                                         index=False)
    fleet_frame(fleet).to_csv(out / "fleet" / "fleet.csv", index=False)
    for md in (Path(__file__).parent / "manuals").glob("*.md"):
        shutil.copy(md, out / "manuals" / md.name)

    truth = failure_truth_frame(histories, start_ts, days)
    gt_dir = Path(ground_truth_dir) if ground_truth_dir else out.parent / "ground_truth"
    gt_dir.mkdir(parents=True, exist_ok=True)
    truth.to_csv(gt_dir / "failure_events_truth.csv", index=False, date_format="%Y-%m-%dT%H:%M:%SZ")
    stats["failures_total"] = int(len(truth))
    stats["failures_observed"] = int(truth["observed_in_window"].sum()) if len(truth) else 0
    return stats


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--days", type=int)
    ap.add_argument("--trucks", type=int)
    ap.add_argument("--no-telemetry", action="store_true")
    a = ap.parse_args()
    print(json.dumps(generate(a.out, days=a.days, n_trucks=a.trucks, write_telemetry=not a.no_telemetry), indent=2))
