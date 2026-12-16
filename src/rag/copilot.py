"""Maintenance Copilot: AI Search (Delta Sync index) retrieval + grounded generation with citations.

The Databricks App implements the same contract in TypeScript (app/server/copilot.ts) with the same prompt
(src/rag/prompt.md is copied into the app at build time), so what MLflow evaluates is what planners use.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

import mlflow
from mlflow.entities import SpanType

PROMPT = (Path(__file__).parent / "prompt.md").read_text()
NOT_FOUND = "not found in manuals"
TAG_RE = re.compile(r"\[((?:CM-[A-Z]+-\d{3}(?:\s*§\s*[\d.]+)?)|(?:WO-\d+))\]")


def content_text(content) -> str:
    """Chat responses may return a plain string or a list of content blocks (e.g. reasoning + text)."""
    if isinstance(content, str):
        return content
    parts = []
    for b in content or []:
        if isinstance(b, dict):
            if b.get("type", "text") == "text" and b.get("text"):
                parts.append(b["text"])
        elif getattr(b, "text", None):
            parts.append(b.text)
    return "\n".join(parts)


class Copilot:
    def __init__(self, workspace_client, index_name: str, llm_endpoint: str, k: int = 10, min_score: float = 0.0):
        self.w = workspace_client
        self.index = index_name
        self.llm = llm_endpoint
        self.k = k
        self.min_score = min_score

    @mlflow.trace(span_type=SpanType.RETRIEVER, name="ai_search_retrieve")
    def retrieve(self, question: str) -> list[dict]:
        res = self.w.vector_search_indexes.query_index(
            index_name=self.index, query_text=question, num_results=self.k, query_type="HYBRID",
            columns=["chunk_id", "source_type", "doc_id", "doc_file", "doc_title", "section", "section_number", "content"])
        cols = [c.name for c in res.manifest.columns]
        docs = []
        for row in (res.result.data_array or []):
            d = dict(zip(cols, row))
            if float(d.get("score", 1.0)) < self.min_score:
                continue
            tag = d["doc_id"] if d["source_type"] == "work_order" else f"{d['doc_id']} §{d['section_number']}"
            docs.append({"page_content": d["content"], "metadata": {
                "doc_uri": d["doc_file"], "doc_id": d["doc_id"], "tag": tag, "section": d["section"],
                "title": d["doc_title"], "source_type": d["source_type"], "score": float(d.get("score", 0))}})
        return docs

    @mlflow.trace(span_type=SpanType.LLM, name="grounded_generation")
    def generate(self, question: str, docs: list[dict]) -> str:
        context = "\n\n".join(f"[{d['metadata']['tag']}]\n{d['page_content']}" for d in docs) or "(no passages)"
        from databricks.sdk.service.serving import ChatMessage, ChatMessageRole
        resp = self.w.serving_endpoints.query(
            name=self.llm, max_tokens=1500,
            messages=[ChatMessage(role=ChatMessageRole.SYSTEM, content=PROMPT),
                      ChatMessage(role=ChatMessageRole.USER, content=f"CONTEXT:\n{context}\n\nQUESTION: {question}")])
        return content_text(resp.choices[0].message.content)

    @mlflow.trace(span_type=SpanType.CHAIN, name="maintenance_copilot")
    def answer(self, question: str) -> dict:
        docs = self.retrieve(question)
        text = self.generate(question, docs)
        cited = sorted({m.group(1).replace(" ", "") for m in TAG_RE.finditer(text)})
        cited_doc_ids = {c.split("§")[0] for c in cited}
        cited_files = sorted({d["metadata"]["doc_uri"] for d in docs if d["metadata"]["doc_id"] in cited_doc_ids})
        return {"answer": text, "not_found": NOT_FOUND in text.lower(), "citations": cited,
                "cited_files": cited_files, "retrieved": [d["metadata"] for d in docs]}


def citation_accuracy(cited_files: list[str], expected_sources: list[str], not_found: bool, answerable: bool) -> dict:
    """1.0 when the answer cites at least one expected source and nothing outside the retrieved/expected set
    for answerable questions; for unanswerable questions 1.0 only if the Copilot said "not found in manuals"."""
    if not answerable:
        return {"value": 1.0 if not_found else 0.0,
                "rationale": "correctly declined" if not_found else "answered an out-of-scope question"}
    if not cited_files:
        return {"value": 0.0, "rationale": "no citation"}
    exp = set(expected_sources)
    hit = exp & set(cited_files)
    precision = len(hit) / len(set(cited_files))
    recall = len(hit) / max(len(exp), 1)
    return {"value": round(0.5 * precision + 0.5 * recall, 3),
            "rationale": f"cited {sorted(cited_files)}; expected {sorted(exp)}"}
