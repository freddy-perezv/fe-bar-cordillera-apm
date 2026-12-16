import sys
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "src" / "pipelines"))   # dq_rules is imported by the pipeline as a top-level module


@pytest.fixture(scope="session")
def cfg():
    from src.data_gen.generate import load_config
    return load_config()


@pytest.fixture(scope="session")
def small_landing(tmp_path_factory, cfg):
    """A small but complete synthetic dataset: 6 trucks x 45 days."""
    from src.data_gen.generate import generate
    out = tmp_path_factory.mktemp("landing")
    stats = generate(str(out), cfg=cfg, days=45, n_trucks=6, ground_truth_dir=str(out / "gt"))
    return out, stats


@pytest.fixture(scope="session")
def small_tables(small_landing):
    out, _ = small_landing
    tel = pd.concat([pd.read_parquet(p) for p in sorted((out / "telemetry").glob("*.parquet"))], ignore_index=True)
    wo = pd.concat([pd.read_csv(p) for p in sorted((out / "cmms").glob("*.csv"))], ignore_index=True)
    truth = pd.read_csv(out / "gt" / "failure_events_truth.csv")
    return tel, wo, truth
