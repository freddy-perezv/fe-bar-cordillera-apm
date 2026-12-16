"""Helpers shared by the job notebooks (parameters, config, evidence log)."""
from __future__ import annotations

import datetime as _dt
import json
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]


def load_config() -> dict:
    with open(ROOT / "config" / "business_assumptions.yml") as fh:
        return yaml.safe_load(fh)


def param(dbutils, name: str, default: str | None = None) -> str:
    try:
        v = dbutils.widgets.get(name)
        return v if v not in (None, "") else default
    except Exception:  # widget not defined (interactive run)
        return default


def record_evidence(spark, catalog: str, key: str, payload: dict, run_id: str = "") -> None:
    """Append a JSON evidence record to <catalog>.ops.run_evidence. scripts/collect_evidence.py exports
    these to evidence/ as text files, so every committed number traces back to a job run."""
    spark.sql(f"""CREATE TABLE IF NOT EXISTS {catalog}.ops.run_evidence (
        recorded_at TIMESTAMP, evidence_key STRING, job_run_id STRING, payload_json STRING)
        COMMENT 'Machine-written run evidence (metrics, checks, samples) exported to the repo evidence/ folder'""")
    df = spark.createDataFrame(
        [(_dt.datetime.now(_dt.timezone.utc), key, str(run_id or ""), json.dumps(payload, default=str))],
        "recorded_at TIMESTAMP, evidence_key STRING, job_run_id STRING, payload_json STRING")
    df.write.mode("append").saveAsTable(f"{catalog}.ops.run_evidence")
