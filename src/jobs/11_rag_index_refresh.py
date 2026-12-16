# Databricks notebook source
# MAGIC %md
# MAGIC # 11 · Maintenance knowledge base → AI Search (Delta Sync index)
# MAGIC Section-aware chunks of the 9 synthetic maintenance manuals/SOPs + one history record per closed major
# MAGIC corrective work order → `gold.maintenance_knowledge_chunks` (CDF on) → Delta Sync index with managed
# MAGIC embeddings (`databricks-gte-large-en`) on the dedicated AI Search endpoint.

# COMMAND ----------
# MAGIC %pip install -q "databricks-sdk>=0.81"
# MAGIC %restart_python

# COMMAND ----------
import os, sys, glob, json, time, shutil
ROOT = os.path.abspath(os.path.join(os.getcwd(), "..", ".."))
sys.path.insert(0, ROOT)
import pandas as pd
from databricks.sdk import WorkspaceClient
from src.jobs._common import param, record_evidence
from src.rag.chunking import chunk_markdown, work_order_document

CAT = param(dbutils, "catalog", "fe_bar_cordillera")
VS_ENDPOINT = param(dbutils, "vs_endpoint", "cordillera-apm-ai-search")
RUN_ID = param(dbutils, "job_run_id", "")
SRC = f"{CAT}.gold.maintenance_knowledge_chunks"
INDEX = f"{CAT}.gold.maintenance_knowledge_index"
DOCS_VOL = f"/Volumes/{CAT}/gold/knowledge_docs"
w = WorkspaceClient()

# COMMAND ----------
# publish manuals to the governed docs volume (the App links citations here) and chunk them
os.makedirs(f"{DOCS_VOL}/manuals", exist_ok=True)
chunks = []
for path in sorted(glob.glob(os.path.join(ROOT, "src", "data_gen", "manuals", "*.md"))):
    shutil.copy(path, f"{DOCS_VOL}/manuals/{os.path.basename(path)}")
    chunks += chunk_markdown(open(path).read(), os.path.basename(path))
wo = spark.sql(f"""SELECT wo_id, truck_id, pit_id, failure_code, cast(opened_ts AS string) opened_ts,
                          cast(closed_ts AS string) closed_ts, duration_hours, labor_hours, parts_cost_usd, crew_id, priority
                   FROM {CAT}.silver.work_orders_clean
                   WHERE wo_type = 'corrective' AND failure_class = 'major' AND status = 'closed'""").toPandas()
chunks += [work_order_document(r) for r in wo.to_dict("records")]
df = pd.DataFrame(chunks)
df["updated_at"] = pd.Timestamp.utcnow()
print(df.groupby("source_type").size(), df["content"].str.len().describe())

spark.sql(f"""CREATE TABLE IF NOT EXISTS {SRC} (
  chunk_id STRING NOT NULL COMMENT 'Stable chunk id (hash of file + section + part)',
  source_type STRING COMMENT 'manual or work_order', doc_id STRING COMMENT 'Document id (CM-XXX-NNN) or work order id',
  doc_file STRING COMMENT 'Source file name in the knowledge_docs volume', doc_title STRING,
  section STRING COMMENT 'Section heading (manual) or failure code (work order)', section_number STRING,
  content STRING COMMENT 'Chunk text that is embedded', updated_at TIMESTAMP)
COMMENT 'Maintenance Copilot knowledge base: chunked manuals/SOPs and historical work orders (synthetic). Source of the AI Search index.'
TBLPROPERTIES (delta.enableChangeDataFeed = true)""")
spark.createDataFrame(df).createOrReplaceTempView("new_chunks")
spark.sql(f"""MERGE INTO {SRC} t USING new_chunks s ON t.chunk_id = s.chunk_id
              WHEN MATCHED AND t.content <> s.content THEN UPDATE SET *
              WHEN NOT MATCHED THEN INSERT *
              WHEN NOT MATCHED BY SOURCE THEN DELETE""")

# COMMAND ----------
# MAGIC %md ## Endpoint + Delta Sync index (create once, sync every run)

# COMMAND ----------
for _ in range(60):
    st = w.vector_search_endpoints.get_endpoint(VS_ENDPOINT).endpoint_status.state.value
    if st == "ONLINE":
        break
    print("endpoint", st); time.sleep(30)

existing = [i.name for i in w.vector_search_indexes.list_indexes(endpoint_name=VS_ENDPOINT)]
if INDEX not in existing:
    from databricks.sdk.service.vectorsearch import (DeltaSyncVectorIndexSpecRequest, EmbeddingSourceColumn,
                                                     PipelineType, VectorIndexType)
    w.vector_search_indexes.create_index(
        name=INDEX, endpoint_name=VS_ENDPOINT, primary_key="chunk_id", index_type=VectorIndexType.DELTA_SYNC,
        delta_sync_index_spec=DeltaSyncVectorIndexSpecRequest(
            source_table=SRC, pipeline_type=PipelineType.TRIGGERED,
            columns_to_sync=["chunk_id", "source_type", "doc_id", "doc_file", "doc_title", "section", "section_number", "content"],
            embedding_source_columns=[EmbeddingSourceColumn(name="content", embedding_model_endpoint_name="databricks-gte-large-en")]))
    action = "created"
else:
    w.vector_search_indexes.sync_index(index_name=INDEX)
    action = "sync triggered"
print(action)

for _ in range(80):
    idx = w.vector_search_indexes.get_index(INDEX)
    s = idx.status
    print(s.ready, s.indexed_row_count, (s.message or "")[:100])
    if s.ready and (s.indexed_row_count or 0) >= len(df):
        break
    time.sleep(30)

probe = w.vector_search_indexes.query_index(index_name=INDEX, query_text="hydraulic pressure alarm limit",
                                            columns=["doc_id", "section"], num_results=3)
print(probe.result.data_array)
record_evidence(spark, CAT, "rag_index_refresh", {"chunks": int(len(df)), "by_type": df.groupby("source_type").size().to_dict(),
                                                 "index": INDEX, "endpoint": VS_ENDPOINT, "action": action,
                                                 "indexed_rows": s.indexed_row_count, "probe": probe.result.data_array}, RUN_ID)
