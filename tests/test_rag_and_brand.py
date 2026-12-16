import json
from pathlib import Path

from src.rag.chunking import chunk_markdown, work_order_document

ROOT = Path(__file__).resolve().parents[1]
MANUALS = sorted((ROOT / "src" / "data_gen" / "manuals").glob("*.md"))


def test_manuals_present_and_chunked_with_sections():
    assert 8 <= len(MANUALS) <= 10
    for m in MANUALS:
        chunks = chunk_markdown(m.read_text(), m.name)
        assert chunks and all(c["doc_id"].startswith("CM-") for c in chunks)
        assert all(len(c["content"]) < 2500 for c in chunks)


def test_eval_set_is_consistent():
    rows = [json.loads(l) for l in (ROOT / "src" / "rag" / "eval_set.jsonl").read_text().splitlines() if l.strip()]
    names = {m.name for m in MANUALS}
    assert len(rows) >= 30
    for r in rows:
        if r["answerable"]:
            assert r["expected_sources"] and set(r["expected_sources"]) <= names
        else:
            assert r["expected_answer"] == "not found in manuals" and not r["expected_sources"]


def test_work_order_document():
    d = work_order_document({"wo_id": "WO-1", "truck_id": "T001", "pit_id": "PIT_SUR", "failure_code": "brake_fade",
                             "opened_ts": "x", "closed_ts": "y", "duration_hours": 12.0, "labor_hours": 20.0,
                             "parts_cost_usd": 1000.0, "crew_id": "CREW-A", "priority": 1})
    assert "brake_fade" in d["content"] and d["source_type"] == "work_order"


def _lum(hex_):
    rgb = [int(hex_[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    lin = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in rgb]
    return 0.2126 * lin[0] + 0.7152 * lin[1] + 0.0722 * lin[2]


def contrast(a, b):
    la, lb = sorted([_lum(a), _lum(b)], reverse=True)
    return (la + 0.05) / (lb + 0.05)


def test_brand_text_contrast_wcag_aa():
    for fg, bg in [("#0F2A3D", "#FFFFFF"), ("#0F2A3D", "#E8F1F5"), ("#5B6770", "#FFFFFF"), ("#5B6770", "#E8F1F5"),
                   ("#8C5523", "#FFFFFF"), ("#FFFFFF", "#0F2A3D"), ("#B03A2E", "#FFFFFF"), ("#2E7D5B", "#FFFFFF")]:
        assert contrast(fg, bg) >= 4.5, (fg, bg, contrast(fg, bg))
    assert contrast("#B87333", "#FFFFFF") < 4.5      # copper is accent-only (documented)
