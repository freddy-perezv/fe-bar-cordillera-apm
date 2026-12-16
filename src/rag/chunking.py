"""Section-aware chunking of maintenance manuals (Markdown) + work-order history documents.

Each chunk keeps its document id, document title and section number/title so the Copilot can cite
"[CM-HYD-001 §3.2]" precisely, and so citation accuracy can be scored against expected sources.
"""
from __future__ import annotations

import hashlib
import re

MAX_CHARS = 1800


def _doc_meta(text: str, filename: str) -> tuple[str, str]:
    title = next((l[2:].strip() for l in text.splitlines() if l.startswith("# ")), filename)
    m = re.search(r"Document ID:\s*([A-Z0-9-]+)", text)
    return (m.group(1) if m else filename.split("_")[0].upper()), title


def chunk_markdown(text: str, filename: str) -> list[dict]:
    doc_id, title = _doc_meta(text, filename)
    chunks, current, section = [], [], "0 Front matter"
    for line in text.splitlines():
        if line.startswith("## ") or line.startswith("### "):
            if current:
                chunks.append((section, "\n".join(current).strip()))
            section, current = line.lstrip("#").strip(), [line]
        else:
            current.append(line)
    if current:
        chunks.append((section, "\n".join(current).strip()))
    out = []
    for section, body in chunks:
        if len(body) < 40:
            continue
        # split very long sections on paragraph boundaries
        parts, buf = [], ""
        for para in body.split("\n\n"):
            if len(buf) + len(para) > MAX_CHARS and buf:
                parts.append(buf); buf = para
            else:
                buf = f"{buf}\n\n{para}" if buf else para
        parts.append(buf)
        sec_num = section.split(" ")[0].rstrip(".")
        for i, p in enumerate(parts):
            cid = hashlib.md5(f"{filename}|{section}|{i}".encode()).hexdigest()[:16]
            out.append({"chunk_id": cid, "source_type": "manual", "doc_id": doc_id, "doc_file": filename,
                        "doc_title": title, "section": section, "section_number": sec_num,
                        "content": f"{title} | {doc_id} §{sec_num}\n{p}"})
    return out


def work_order_document(r: dict) -> dict:
    """Render a closed major corrective work order as a short searchable history record."""
    text = (f"Historical work order {r['wo_id']} - truck {r['truck_id']} ({r['pit_id']}). "
            f"Unplanned corrective repair for failure mode {r['failure_code']}. Opened {r['opened_ts']}, "
            f"closed {r['closed_ts']}; truck down {r['duration_hours']:.1f} h; labour {r['labor_hours']:.1f} h; "
            f"parts and services USD {r['parts_cost_usd']:,.0f}; crew {r['crew_id']}. Priority {r['priority']}.")
    return {"chunk_id": hashlib.md5(r["wo_id"].encode()).hexdigest()[:16], "source_type": "work_order",
            "doc_id": r["wo_id"], "doc_file": "cmms", "doc_title": f"Work order {r['wo_id']}",
            "section": r["failure_code"], "section_number": "", "content": text}
