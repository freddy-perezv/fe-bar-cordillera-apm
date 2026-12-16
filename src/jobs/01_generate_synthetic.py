# Databricks notebook source
# MAGIC %md
# MAGIC # 01 · Generate synthetic sources (fixed seed, reproducible)
# MAGIC Writes the fictional Cordillera Minerals sources into the landing UC Volume, exactly like the
# MAGIC site historian (daily parquet), the CMMS (weekly CSV) and GIS (GeoJSON lines) would.
# MAGIC Ground-truth failure onsets go to a **separate** volume used only for evaluation.
# MAGIC Idempotent: skips if the landing zone is already populated unless `regenerate_data=true`.

# COMMAND ----------
import os, sys, json
ROOT = os.path.abspath(os.path.join(os.getcwd(), "..", ".."))
sys.path.insert(0, ROOT)
from src.jobs._common import param, record_evidence
from src.data_gen.generate import generate, load_config

CAT = param(dbutils, "catalog", "fe_bar_cordillera")
LANDING = param(dbutils, "landing_path", f"/Volumes/{CAT}/bronze/landing")
REGEN = param(dbutils, "regenerate_data", "false").lower() == "true"
RUN_ID = param(dbutils, "job_run_id", "")
GT_DIR = f"/Volumes/{CAT}/ml/ground_truth"

# COMMAND ----------
existing = [f for f in (os.listdir(f"{LANDING}/telemetry") if os.path.isdir(f"{LANDING}/telemetry") else [])
            if f.endswith(".parquet")]
if existing and not REGEN:
    stats = {"skipped": True, "reason": "landing already populated", "telemetry_files": len(existing)}
else:
    cfg = load_config(os.path.join(ROOT, "config", "business_assumptions.yml"))
    stats = generate(LANDING, cfg=cfg, ground_truth_dir=GT_DIR)
print(json.dumps(stats, indent=2))

# COMMAND ----------
# Ground truth -> Delta (evaluation only; tagged so nobody uses it as a feature)
truth = (spark.read.option("header", True).option("inferSchema", True).csv(f"{GT_DIR}/failure_events_truth.csv"))
truth.write.mode("overwrite").option("overwriteSchema", "true").saveAsTable(f"{CAT}.ml.failure_events_truth")
spark.sql(f"""COMMENT ON TABLE {CAT}.ml.failure_events_truth IS
  'SIMULATION GROUND TRUTH: precursor onset and lead per injected failure. Evaluation only - never a model feature.'""")
display(truth.groupBy("failure_mode").count())

# COMMAND ----------
files = {d: len(os.listdir(f"{LANDING}/{d}")) for d in os.listdir(LANDING) if os.path.isdir(f"{LANDING}/{d}")}
record_evidence(spark, CAT, "generate_synthetic", {**stats, "landing_files": files,
                                                   "ground_truth_failures": truth.count()}, RUN_ID)
print(files)
