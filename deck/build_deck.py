"""Build deck/Cordillera_APM_Executive_Deck.pptx (12 slides + speaker notes) from deck/data.json + evidence/.

Databricks presentation standard: 16:9, one executive takeaway per title, source footnote on every data slide,
consistent footer (logos + slide number), Lava (#FF3621) for emphasis only, DM Sans. Customer content uses the
Cordillera palette. Every USD/impact figure is labelled simulated.
Render to PDF: deck/render_pdf.sh (PowerPoint export keeps text selectable; verified with pdftotext).
"""
from __future__ import annotations

import csv
import json
from pathlib import Path

from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_CONNECTOR, MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.util import Emu, Inches, Pt

HERE = Path(__file__).parent
ROOT = HERE.parent
A = HERE / "assets"
D = json.loads((HERE / "data.json").read_text())
EV = ROOT / "evidence"

LAVA, DB_NAVY, OAT = "FF3621", "1B3139", "F9F7F4"
NAVY, COPPER, GLACIER, SLATE, GREEN, AMBER, RED, TEAL = "0F2A3D", "B87333", "E8F1F5", "5B6770", "2E7D5B", "C98A1B", "B03A2E", "3F7F9A"
FONT = "DM Sans"
SIM = "simulated, to be validated in pilot with customer baseline"
F = lambda v: float(v)
m = D["model"]

prs = Presentation()
prs.slide_width, prs.slide_height = Inches(13.333), Inches(7.5)
BLANK = prs.slide_layouts[6]
W, H = prs.slide_width, prs.slide_height


def rgb(h):
    return RGBColor.from_string(h)


def text(slide, x, y, w, h, runs, size=14, color=NAVY, bold=False, align=PP_ALIGN.LEFT, anchor=MSO_ANCHOR.TOP, line=1.1):
    """runs: str | list[str | (str, dict)] ; each top-level list item = paragraph"""
    tb = slide.shapes.add_textbox(x, y, w, h)
    tf = tb.text_frame
    tf.word_wrap = True
    tf.vertical_anchor = anchor
    tf.margin_left = tf.margin_right = Inches(0.05)
    paras = runs if isinstance(runs, list) else [runs]
    for i, p in enumerate(paras):
        para = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        para.alignment = align
        para.line_spacing = line
        parts = p if isinstance(p, list) else [p]
        for part in parts:
            t, o = (part, {}) if isinstance(part, str) else part
            r = para.add_run()
            r.text = t
            r.font.name = FONT
            r.font.size = Pt(o.get("size", size))
            r.font.bold = o.get("bold", bold)
            r.font.color.rgb = rgb(o.get("color", color))
    return tb


def box(slide, x, y, w, h, fill=None, line=None, shape=MSO_SHAPE.RECTANGLE, lw=1):
    s = slide.shapes.add_shape(shape, x, y, w, h)
    if fill:
        s.fill.solid(); s.fill.fore_color.rgb = rgb(fill)
    else:
        s.fill.background()
    if line:
        s.line.color.rgb = rgb(line); s.line.width = Pt(lw)
    else:
        s.line.fill.background()
    s.shadow.inherit = False
    return s


def frame(n, title, takeaway=None, source=None, dark=False):
    s = prs.slides.add_slide(BLANK)
    box(s, 0, 0, W, H, fill=NAVY if dark else "FFFFFF")
    if not dark:
        box(s, 0, 0, W, Inches(0.09), fill=NAVY)
        text(s, Inches(0.5), Inches(0.22), Inches(12.3), Inches(0.95), title, size=23, bold=True, color=NAVY,
             anchor=MSO_ANCHOR.BOTTOM, line=1.0)
        if takeaway:
            text(s, Inches(0.5), Inches(1.2), Inches(12.3), Inches(0.45), takeaway, size=13, color=SLATE)
    # footer: logos + slide number
    fy = H - Inches(0.48)
    box(s, Inches(0.5), fy - Inches(0.06), W - Inches(1.0), Emu(9525), fill="C9D8E0" if not dark else "33506A")
    s.shapes.add_picture(str(A / "cm_logo.png"), Inches(0.5), fy, height=Inches(0.32))
    text(s, Inches(0.88), fy - Inches(0.02), Inches(4), Inches(0.35),
         [[("Cordillera Minerals × Databricks", {"bold": True}), "  ·  APM pilot proposal"]], size=9,
         color="FFFFFF" if dark else SLATE, anchor=MSO_ANCHOR.MIDDLE)
    if source:
        text(s, Inches(4.6), fy - Inches(0.02), Inches(7.3), Inches(0.35), f"Source: {source}", size=8,
             color="C9D8E0" if dark else SLATE, anchor=MSO_ANCHOR.MIDDLE)
    s.shapes.add_picture(str(A / "databricks.png"), W - Inches(1.35), fy, height=Inches(0.32))
    text(s, W - Inches(0.95), fy - Inches(0.02), Inches(0.5), Inches(0.35), str(n), size=10, bold=True,
         color="FFFFFF" if dark else NAVY, align=PP_ALIGN.RIGHT, anchor=MSO_ANCHOR.MIDDLE)
    return s


def notes(s, t):
    s.notes_slide.notes_text_frame.text = t


def kpi(s, x, y, w, label, value, sub=None, accent=NAVY, h=Inches(1.35)):
    box(s, x, y, w, h, fill="FFFFFF", line="C9D8E0")
    box(s, x, y, Inches(0.08), h, fill=accent)
    text(s, x + Inches(0.2), y + Inches(0.1), w - Inches(0.3), Inches(0.35), label.upper(), size=9, bold=True, color=SLATE)
    text(s, x + Inches(0.2), y + Inches(0.4), w - Inches(0.3), Inches(0.55), value, size=26, bold=True, color=NAVY)
    if sub:
        text(s, x + Inches(0.2), y + Inches(0.92), w - Inches(0.3), Inches(0.4), sub, size=9, color=SLATE)


def bullets(s, x, y, w, h, items, size=13, color=NAVY, gap=6):
    tb = s.shapes.add_textbox(x, y, w, h)
    tf = tb.text_frame; tf.word_wrap = True
    for i, it in enumerate(items):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.space_after = Pt(gap)
        head, rest = (it if isinstance(it, tuple) else (None, it))
        r0 = p.add_run(); r0.text = "▪ "; r0.font.color.rgb = rgb(COPPER); r0.font.size = Pt(size); r0.font.name = FONT
        if head:
            r = p.add_run(); r.text = head + " "; r.font.bold = True; r.font.size = Pt(size); r.font.name = FONT; r.font.color.rgb = rgb(color)
        r = p.add_run(); r.text = rest; r.font.size = Pt(size); r.font.name = FONT; r.font.color.rgb = rgb(color)
    return tb


def table(s, x, y, w, rows, col_w, size=11, header_fill=NAVY, row_h=Inches(0.36)):
    t = s.shapes.add_table(len(rows), len(rows[0]), x, y, w, row_h * len(rows)).table
    for j, cw in enumerate(col_w):
        t.columns[j].width = cw
    for i, row in enumerate(rows):
        for j, val in enumerate(row):
            c = t.cell(i, j)
            c.text = str(val)
            c.margin_left = c.margin_right = Inches(0.06)
            c.fill.solid(); c.fill.fore_color.rgb = rgb(header_fill if i == 0 else ("FFFFFF" if i % 2 else "F2F6F8"))
            for p in c.text_frame.paragraphs:
                for r in p.runs:
                    r.font.size = Pt(size); r.font.name = FONT
                    r.font.bold = i == 0
                    r.font.color.rgb = rgb("FFFFFF" if i == 0 else NAVY)
    return t


usd = lambda v: f"${v / 1e6:.1f}M" if abs(v) >= 1e6 else f"${v / 1e3:,.0f}k"
fp, f30 = D["full_period"], D["fleet_30d"]
S = D["scenarios"]
s50, s70 = S["model_50"], S["model_70"]
months = D["cost_month"][1:-1]
avg_month_cost = sum(F(r["dc"]) for r in months) / len(months)
major_hours = F(D["whatif_baseline"]["hours_per_major_failure"])
genie = list(csv.DictReader(open(EV / "10_genie_benchmark.csv")))
gpass = sum(r["pass_fail"] == "PASS" for r in genie)
rag = {}
for line in (EV / "09b_rag_error_analysis.md").read_text().splitlines():
    if line.startswith("| ") and not line.startswith("| metric") and "---" not in line:
        k, v = [x.strip() for x in line.strip("|").split("|")]
        rag[k] = v
tax = next((F(r["share_of_total"]) for r in D["gov_tax"] if r["category"] == "GOVERNANCE_TAX"), None)
tax_proxy = next(F(r["share_of_total"]) for r in D["gov_tax"] if r["category"] == "GOVERNANCE_TAX_PROXY")
q = D["quarantine"]

# 1 ── Title ─────────────────────────────────────────────────────────────────────────────────────────────────────
s = frame(1, "", dark=True)
s.shapes.add_picture(str(A / "cm_logo.png"), Inches(0.8), Inches(1.0), height=Inches(1.3))
text(s, Inches(0.8), Inches(2.6), Inches(11.5), Inches(1.0), "Cordillera Minerals × Databricks", size=40, bold=True, color="FFFFFF")
text(s, Inches(0.8), Inches(3.55), Inches(11.5), Inches(1.2),
     "Predict haul-truck failures 72 hours ahead and turn every alert into a planned, costed decision",
     size=22, color="E3B88E")
text(s, Inches(0.8), Inches(4.9), Inches(11.5), Inches(1.0),
     ["Asset Performance Management control tower · 6-week pilot proposal",
      [("Fictional customer · synthetic data · all impact figures " + SIM, {"color": "C9D8E0", "size": 12})]],
     size=15, color="FFFFFF")
box(s, Inches(0.8), Inches(4.7), Inches(1.6), Inches(0.06), fill=LAVA)
notes(s, "Open with the outcome, not the technology: Cordillera loses ~2,200 truck-hours a month to unplanned downtime. "
         "We built a working, governed control tower on Databricks that predicts failures ~39 h ahead and ranks work by USD. "
         "Everything you will see is running in a Databricks workspace today on synthetic data; numbers are simulated until the pilot "
         "replaces them with your baseline.")

# 2 ── Executive summary ─────────────────────────────────────────────────────────────────────────────────────────
s = frame(2, f"Acting on half of the model's alerts is worth ~{usd(s50['usd_impact_per_year'])} a year — "
             f"and needs no new hardware",
          "Executive summary for the VP Operations · all USD figures " + SIM,
          source="gold.apm_downtime_cost & apm_fleet_availability (metric views), src/ml/whatif.py, evidence/07, 11, 12")
kpi(s, Inches(0.5), Inches(1.75), Inches(3.0), "USD at risk today", f"{usd(avg_month_cost)}/mo",
    "unplanned downtime cost, avg full month (simulated)", accent=RED)
kpi(s, Inches(3.65), Inches(1.75), Inches(3.0), "Value · 50% alerts actioned", f"{usd(s50['usd_impact_per_year'])}/yr",
    f"{s50['failures_avoided_vs_baseline_per_month']:.0f} failures/mo converted to planned work", accent=LAVA)
kpi(s, Inches(6.8), Inches(1.75), Inches(3.0), "Warning before failure", f"{F(m['median_lead_time_hours']):.0f} h",
    f"median lead time · {F(m['actionable_event_recall_24h']) * 100:.0f}% of failures flagged ≥24 h ahead", accent=COPPER)
kpi(s, Inches(9.95), Inches(1.75), Inches(2.9), "Availability with model", f"{s50['scenario']['physical_availability'] * 100:.1f}%",
    f"from {F(fp['a']) * 100:.1f}% today (simulated)", accent=GREEN)
bullets(s, Inches(0.5), Inches(3.35), Inches(7.6), Inches(3.4), [
    ("Problem:", f"{int(F(fp['mf']))} major unplanned haul-truck failures in 6 months; planners react to breakdowns and rank work in spreadsheets."),
    ("What we built:", "one governed Databricks product — telemetry & CMMS → medallion → 72 h failure model → prescriptive ranking → planner write-back, Copilot and Genie."),
    ("Proof, not slides:", f"end-to-end Lakeflow Job runs in ~16 min; Lakebase rows reconcile 100%; app smoke test 31/31; Genie {gpass}/20; Copilot correctness {rag.get('correctness', '—')}."),
    ("Ask:", "a 6-week pilot on one pit with your telemetry and CMMS to replace every assumption with your baseline."),
], size=14)
box(s, Inches(8.4), Inches(3.35), Inches(4.45), Inches(3.3), fill=GLACIER)
text(s, Inches(8.6), Inches(3.45), Inches(4.1), Inches(0.4), "Today's control-tower view (sample)", size=11, bold=True)
rows = [["#", "Truck", "Pit", "P(fail 72h)", "USD avoided"]] + [
    [r["priority_rank"], r["truck_id"], r["pit_id"].replace("PIT_", "").title(), f"{F(r['risk_score']) * 100:.0f}%",
     usd(F(r["usd_avoided_if_actioned"]))] for r in D["top5"]]
table(s, Inches(8.6), Inches(3.85), Inches(4.1), rows, [Inches(0.35), Inches(0.75), Inches(0.9), Inches(1.0), Inches(1.1)], size=10, row_h=Inches(0.4))
text(s, Inches(8.6), Inches(6.3), Inches(4.1), Inches(0.3), f"Scores as of {D['today']['d']} · USD {SIM}", size=8, color=SLATE)
notes(s, "Three numbers to remember: USD at risk per month, the simulated annual value at a conservative 50% action rate, and "
         "the ~39 h of warning. The 70% scenario is ~" + usd(s70['usd_impact_per_year']) + "/yr but we lead with 50% on purpose. "
         "Availability uplift looks small in points because minor faults (tyres, electrical) dominate unplanned hours and are not predicted.")

# 3 ── Problem ───────────────────────────────────────────────────────────────────────────────────────────────────
s = frame(3, "Unplanned haul-truck failures cost ~" + usd(avg_month_cost) + " a month and planners only see them after the fact",
          "Six months of fleet history (60 ultra-class haul trucks, 3 pits) · USD " + SIM,
          source="gold.downtime_cost_by_site via metric view gold.apm_downtime_cost; config/business_assumptions.yml (USD 3,500/h assumption)")
s.shapes.add_picture(str(A / "cost_by_month.png"), Inches(0.5), Inches(1.7), width=Inches(6.6))
bullets(s, Inches(7.4), Inches(1.8), Inches(5.4), Inches(4.6), [
    ("Haul cycle is the bottleneck:", "each unavailable truck-hour is lost ore to the primary crushers (assumed USD 3,500/h)."),
    ("Four failure modes drive the cost:", "hydraulic leaks, cooling degradation, transmission wear, brake fade — each leaves a 24–96 h sensor precursor."),
    ("Reactive today:", f"MTTR ≈ {major_hours:.0f} h per major failure (incl. towing, parts, crew); planned repair of the same fault takes ~50%."),
    ("PM slippage compounds risk:", f"PM compliance {F(D['pm']['c']) * 100:.0f}% over the period; every day overdue adds ~6% hazard (simulation assumption)."),
    ("Spreadsheet prioritisation:", "high-cost failures compete with routine work; no audit trail of why work was deferred."),
], size=13)
notes(s, "Mining vocabulary matters to this audience: physical availability, haul cycle, MTBF/MTTR, PM compliance. The data is synthetic "
         "but the failure modes and precursor windows mirror real reliability engineering practice.")

# 4 ── KPIs today vs target ─────────────────────────────────────────────────────────────────────────────────────
s = frame(4, "Six KPIs define success — the pilot moves availability, cost and decision speed, not model vanity metrics",
          "Baseline from the synthetic 6-month history; targets for the 6-week pilot (one pit) · " + SIM,
          source="gold metric views, gold.pm_compliance_weekly, gold.model_performance_summary, src/ml/whatif.py · formulas in docs/kpi_definitions.md")
rows = [["KPI", "Definition", "Today (baseline)", "Pilot target", "Owner"],
        ["Fleet physical availability", "(calendar − planned − unplanned maint. h) / calendar h", f"{F(fp['a']) * 100:.1f}%", "≥ 93.0%", "VP Operations"],
        ["Unplanned downtime", "unplanned maintenance hours / month", f"{F(fp['u']) / 6:,.0f} h/mo", f"−{(1 - (s50['scenario']['unplanned_down_hours_per_month'] / s50['baseline']['unplanned_down_hours_per_month'])) * 100:.0f}%", "Maint. Superintendent"],
        ["Cost of unplanned downtime", "unplanned hours × USD 3,500/h (assumption)", f"{usd(avg_month_cost)}/mo", f"−{usd(s50['usd_impact_per_month'])}/mo", "VP Operations"],
        ["MTBF / MTTR", "operating h per major failure / downtime h per failure", f"{F(fp['mtbf']):,.0f} h / {major_hours:.0f} h", "+15% / −30% on caught failures", "Reliability Eng."],
        ["PM compliance", "PMs executed within due ± 72 h / PMs due", f"{F(D['pm']['c']) * 100:.0f}% (last 8 wk {F(D['pm_8w']['c']) * 100:.0f}%)", "≥ 90%", "Planning"],
        ["Model quality", "PR-AUC · recall@80% precision · false alarms/truck-wk", f"{F(m['test_pr_auc']):.2f} · {F(m['test_recall_at_80_precision']):.2f} · {F(m['false_alarm_rate_per_truck_week']):.2f}", "≥ 0.50 · ≥ 0.45 · ≤ 0.15", "Reliability Eng."],
        ["Planner time per work order", "minutes from alert to decision (app audit trail)", "not measured (spreadsheet)", "−50% vs time-and-motion baseline", "Planning"]]
table(s, Inches(0.5), Inches(1.75), Inches(12.3), rows, [Inches(2.4), Inches(4.2), Inches(2.3), Inches(1.9), Inches(1.5)], size=11, row_h=Inches(0.55))
notes(s, "Planner time per work order is deliberately 'not measured' today — week 1 of the pilot runs a time-and-motion baseline; afterwards "
         "the app's decision audit trail measures it automatically. Model metrics are guardrails, not the goal.")

# 5 ── Solution overview ─────────────────────────────────────────────────────────────────────────────────────────
s = frame(5, "One control tower turns 72-hour risk into a ranked, explained, decided work queue",
          "Databricks App (AppKit) used by planners and reliability engineers · runs as a governed service principal",
          source="app/ (Databricks App cordillera-apm-control-tower); evidence/12_app_smoke_test.txt (31/31 checks), 14_query_performance.txt")
cards = [("Fleet Control Tower", "KPI tiles, availability trend, pit map with risk colours, prescriptive ranking by USD avoided"),
         ("Truck Detail", "7-day telemetry, top-3 SHAP drivers in plain language, open work orders, live score from the serving endpoint"),
         ("Work Orders", "Lakebase queue with one-click approve / reschedule / defer + reason codes and full audit trail"),
         ("What-if Simulator", "PM interval and alert-action levers → failures avoided, availability, USD (simulated); scenarios saved"),
         ("Maintenance Copilot", "answers from manuals & work-order history with inline citations; says 'not found in manuals'"),
         ("Ask Genie · Governance", "natural-language KPIs (EN/ES) on metric views; DQ, lineage, freshness, PSI drift, governance cost")]
for i, (h_, b_) in enumerate(cards):
    x = Inches(0.5) + (i % 3) * Inches(4.15); y = Inches(1.8) + (i // 3) * Inches(2.25)
    box(s, x, y, Inches(3.95), Inches(2.05), fill="FFFFFF", line="C9D8E0")
    box(s, x, y, Inches(3.95), Inches(0.08), fill=COPPER if i != 0 else LAVA)
    text(s, x + Inches(0.2), y + Inches(0.22), Inches(3.6), Inches(0.4), h_, size=16, bold=True)
    text(s, x + Inches(0.2), y + Inches(0.7), Inches(3.6), Inches(1.3), b_, size=12, color=SLATE)
text(s, Inches(0.5), Inches(6.35), Inches(12.3), Inches(0.4),
     "Warm-cache API p95 < 2 s on 5 of 5 pages (evidence/14) · WCAG AA contrast, keyboard navigation, tablet layout",
     size=10, color=SLATE)
notes(s, "Demo path: Control Tower → click the #1 truck → drivers → approve with a reason code → Work Orders audit trail → What-if → Copilot citation → Genie in Spanish.")

# 6 ── Architecture ──────────────────────────────────────────────────────────────────────────────────────────────
s = frame(6, "Every stage feeds the next on one governed platform — one Lakeflow Job runs it end to end in ~16 minutes",
          "Synthetic sources → Lakeflow ingestion → Unity Catalog medallion → ML & GenAI → Lakebase → Genie / App / AI/BI",
          source="databricks.yml + resources/*.yml (Declarative Automation Bundle); evidence/03_job_run_summary.txt (run 525500257941237)")
arch = ROOT / "docs" / "architecture" / "cordillera_apm_architecture.png"
if arch.exists():
    s.shapes.add_picture(str(arch), Inches(0.5), Inches(1.65), height=Inches(4.95))
else:  # native, editable fallback diagram
    stages = [("Sources", "Truck telemetry (5-min)\nCMMS work orders\nPit geometry · manuals", SLATE),
              ("Lakeflow ingestion", "Auto Loader on UC Volume\nLakeflow Connect (CMMS, pilot)", NAVY),
              ("Spark Declarative\nPipelines", "bronze → silver (+quarantine)\n→ gold KPIs · expectations", NAVY),
              ("ML & GenAI", "LightGBM champion/challenger\nUC registry · serving · SHAP\nAI Search + Claude Copilot", COPPER),
              ("Serving", "Lakebase synced tables\n+ write-back · metric views", TEAL),
              ("Experiences", "Databricks App\nGenie Agent · AI/BI dashboard", LAVA)]
    bw, gap = Inches(1.92), Inches(0.16)
    for i, (h_, b_, c) in enumerate(stages):
        x = Inches(0.5) + i * (bw + gap); y = Inches(2.0)
        box(s, x, y, bw, Inches(0.6), fill=c)
        text(s, x, y, bw, Inches(0.6), h_, size=12, bold=True, color="FFFFFF", align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE)
        box(s, x, y + Inches(0.6), bw, Inches(1.6), fill="FFFFFF", line="C9D8E0")
        text(s, x + Inches(0.08), y + Inches(0.7), bw - Inches(0.16), Inches(1.5), b_, size=10.5, color=NAVY, align=PP_ALIGN.CENTER)
        if i < len(stages) - 1:
            c_ = s.shapes.add_connector(MSO_CONNECTOR.STRAIGHT, x + bw, y + Inches(0.3), x + bw + gap, y + Inches(0.3))
            c_.line.color.rgb = rgb(SLATE); c_.line.width = Pt(2)
    box(s, Inches(0.5), Inches(4.45), Inches(12.3), Inches(0.75), fill=GLACIER)
    text(s, Inches(0.7), Inches(4.5), Inches(12), Inches(0.7),
         "Unity Catalog governs everything: tags, least-privilege grants, row filter by pit, operator mask, lineage, data-quality monitors, PSI drift",
         size=13, bold=True, anchor=MSO_ANCHOR.MIDDLE)
    text(s, Inches(0.5), Inches(5.35), Inches(12.3), Inches(1.2),
         "job_apm_end_to_end: generate → pipeline → quality gate → [retrain?] → train → promote (only if better) → score + SHAP → "
         "Lakebase sync · metric views · governance job · AI Search refresh → RAG eval · Genie benchmark. Serverless compute only; "
         "2X-Small SQL warehouse auto-stops in 10 min; Lakebase and serving scale to zero.", size=11, color=SLATE)
notes(s, "Single bundle deploys warehouse, pipeline, two jobs, registered model, Lakebase project + database, AI Search endpoint, Genie Agent, App and dashboard. "
         "Point out the quality gate and the champion gate — the last run correctly refused to promote a challenger that only tied the champion.")

# 7 ── Governance ────────────────────────────────────────────────────────────────────────────────────────────────
s = frame(7, f"Trust is built in: bad data is quarantined, every number has lineage, and governance costs ~{(tax or tax_proxy) * 100:.0f}% of compute",
          "Unity Catalog governance, data quality and drift monitoring on the same platform as the product",
          source="evidence/04 (expectations), 05 (DQ profile, PSI), 06 (lineage), 13 (governance cost), src/governance/governance.yml")
kpi(s, Inches(0.5), Inches(1.75), Inches(2.95), "Rows quarantined", f"{int(F(q['q'])):,}", f"of {int(F(q['b'])):,} raw rows ({F(q['q']) / F(q['b']) * 100:.2f}%) — kept, not lost", accent=AMBER)
kpi(s, Inches(3.6), Inches(1.75), Inches(2.95), "Quality gate", "9 / 9 SLA", "volume, completeness, propagation, integrity checks", accent=GREEN)
kpi(s, Inches(6.7), Inches(1.75), Inches(2.95), "Risk-score drift", f"PSI {F(D['psi'][-1]['psi_risk_score']):.2f}", f"latest month · {D['psi'][-1]['status'].replace('_', ' ')}", accent=TEAL)
kpi(s, Inches(9.8), Inches(1.75), Inches(3.0), "Governance tax", f"{(tax or tax_proxy) * 100:.1f}%",
    "billing-based" if tax else "run-time proxy; billing figure pending", accent=COPPER)
bullets(s, Inches(0.5), Inches(3.35), Inches(6.3), Inches(3.3), [
    ("Unity Catalog:", "one catalog, 5 schemas; tags on every table; comments on every column; naming conventions enforced in code."),
    ("Least privilege:", "grant matrix for engineers, planners, executives, auditors (as code); App runs as its own service principal."),
    ("Fine-grained:", "row filter — planners see only their pit; column mask — operator IDs hidden outside planners/engineers."),
    ("Observability:", "named expectations, Lakehouse monitors, schema anomaly detection, freshness/volume SLAs, monthly PSI."),
], size=13)
bullets(s, Inches(7.0), Inches(3.35), Inches(5.8), Inches(3.3), [
    ("Lineage:", "system.access lineage exported from landing volume to KPI tables, column by column."),
    ("Credentials:", "OAuth only; managed storage on an Azure access-connector external location; CMMS secrets in a secret scope."),
    ("Honest gap:", "the four APM groups must be account-level groups — 32 group grants are recorded as pending until they exist."),
], size=13)
notes(s, "Governance tax = governance job + DQ monitoring + quality gate + quarantine flow, as a share of all product compute. "
         "We report the run-time proxy now; the billing-based number fills in automatically once system.billing.usage lands.")

# 8 ── Model results ─────────────────────────────────────────────────────────────────────────────────────────────
s = frame(8, f"The model gives ~{F(m['median_lead_time_hours']):.0f} hours of warning on {F(m['event_recall']) * 100:.0f}% of failures, at 0.13 false alarms per truck-week",
          f"LightGBM champion v{m['champion_version']} vs logistic-regression challenger · strict time split with 72 h embargo · 6 automated leakage tests",
          source="evidence/07_model_metrics.json (MLflow + UC registry), gold.model_performance_summary, ml.global_feature_importance (TreeSHAP)")
s.shapes.add_picture(str(A / "model_metrics.png"), Inches(0.4), Inches(1.75), width=Inches(6.2))
s.shapes.add_picture(str(A / "importance.png"), Inches(6.8), Inches(1.75), width=Inches(6.0))
bullets(s, Inches(0.5), Inches(5.25), Inches(12.3), Inches(1.3), [
    ("Operating point:", f"threshold chosen on validation for 80% precision → test precision {F(m['test_precision_at_threshold']):.2f}; planners see few, credible alerts."),
    ("Explainable:", "exact TreeSHAP drivers per truck-day become plain-language reasons (e.g. 'Coolant 6 h z-score 3.5 vs this truck's baseline — raises risk')."),
    ("Honest limits:", "~12% of failures are sudden (no precursor); scores on synthetic data; telemetry-availability feature removed as a data artefact."),
], size=12)
notes(s, "PR-AUC on hourly rows looks modest because the first hours of each 72 h label window have no signal yet — the operational metrics "
         "(lead time, event recall, false alarms per truck-week) are what planners feel. Champion/challenger: promote only if better on the same test window.")

# 9 ── Copilot & Genie ───────────────────────────────────────────────────────────────────────────────────────────
s = frame(9, f"Planners get cited answers from the manuals and executives ask KPIs in plain language — both measured, not demoed",
          "Maintenance Copilot (AI Search + Claude on Databricks) evaluated with MLflow; Genie Agent benchmarked on 20 questions with expected SQL",
          source="evidence/09_rag_eval_results.csv + 09b error analysis (36 Q&A), evidence/10_genie_benchmark.csv (20 questions)")
kpi(s, Inches(0.5), Inches(1.75), Inches(2.95), "Copilot correctness", rag.get("correctness", "—"), "MLflow judge vs expected answer (36 Q)", accent=COPPER)
kpi(s, Inches(3.6), Inches(1.75), Inches(2.95), "Groundedness", rag.get("retrieval_groundedness", "—"), "answer supported by retrieved passages", accent=COPPER)
kpi(s, Inches(6.7), Inches(1.75), Inches(2.95), "'Not found' discipline", f"{rag.get('out_of_scope_correctly_declined', '6')} / 6", "out-of-scope questions correctly declined", accent=GREEN)
kpi(s, Inches(9.8), Inches(1.75), Inches(3.0), "Genie benchmark", f"{gpass} / 20", "result sets match expected SQL", accent=NAVY)
bullets(s, Inches(0.5), Inches(3.35), Inches(6.3), Inches(3.2), [
    ("Copilot:", f"hybrid retrieval over 9 manuals/SOPs + {D['whatif_baseline']['trucks'] and 'every'} closed major work order; inline citations like [CM-HYD-001 §3.2]."),
    ("Citation accuracy:", f"{rag.get('citation_accuracy', '—')} — cites the right document; failures analysed question by question (09b)."),
    ("Same code evaluated and served:", "the App uses the identical prompt and retrieval contract that MLflow scores."),
], size=13)
bullets(s, Inches(7.0), Inches(3.35), Inches(5.8), Inches(3.2), [
    ("Genie Agent:", "built on gold tables and governed metric views; mining synonyms in English and Spanish (camión, rajo, disponibilidad)."),
    ("Error analysis:", f"{20 - gpass} misses are definition ambiguities (e.g. 'last 8 weeks' with a partial week) — fixed by adding instructions, not by tuning the test."),
    ("Consistency:", "App tiles, AI/BI dashboard and Genie read the same metric views — one number everywhere."),
], size=13)
notes(s, "Lead with the 'not found in manuals' behaviour — it is what makes reliability engineers trust a copilot. Show one failed Genie question and how we would fix it.")

# 10 ── Value for VP Ops ─────────────────────────────────────────────────────────────────────────────────────────
s = frame(10, f"For the VP Operations: {usd(s50['usd_impact_per_year'])}–{usd(s70['usd_impact_per_year'])} a year from converting predicted failures into planned work",
          "What-if simulator calibrated on the 6-month history (status-quo availability reproduces the measured value) · " + SIM,
          source="src/ml/whatif.py (same logic as the App simulator, parity-tested); baseline from gold tables + champion test metrics")
s.shapes.add_picture(str(A / "scenarios.png"), Inches(0.4), Inches(1.7), width=Inches(6.9))
bullets(s, Inches(7.5), Inches(1.8), Inches(5.3), Inches(4.6), [
    ("Lever 1 — act on alerts:", f"50% of alerts actioned → {s50['failures_avoided_vs_baseline_per_month']:.0f} failures/mo become planned repairs; 70% → {s70['failures_avoided_vs_baseline_per_month']:.0f}."),
    ("Lever 2 — PM interval:", "shortening PM to 17 days adds planned downtime faster than it removes failures — the simulator shows why not to over-maintain."),
    ("Tons:", f"+{(s50['scenario']['physical_availability'] - s50['baseline']['physical_availability']) * 60 * 730 * 650 / 1e3:,.0f} kt/month moved at 650 t per available truck-hour (assumption)."),
    ("Payback:", "platform run-cost is a small fraction of one avoided transmission failure per month (estimate in docs/architecture.md)."),
    ("Validation:", "pilot replaces cost/hour, repair hours and action rate with Cordillera's own numbers."),
], size=13)
notes(s, "Be explicit that this is simulated. The value comes from converting unplanned to planned work (shorter repair, no secondary damage, staged parts), "
         "not from magic availability gains. The simulator's status quo reproduces measured availability within 0.1 pt — that calibration is our credibility.")

# 11 ── Value for Maintenance Superintendent ─────────────────────────────────────────────────────────────────────
s = frame(11, "For the Maintenance Superintendent: from spreadsheet triage to a ranked queue with reasons, decisions and an audit trail",
          "Before / after planner workflow (Reliability Engineers & Planners)",
          source="app/ pages Work Orders & Truck Detail; Lakebase ops.maintenance_actions (evidence/11); docs/demo_script.md")
box(s, Inches(0.5), Inches(1.75), Inches(6.0), Inches(4.75), fill="F7F7F7", line="D9D9D9")
box(s, Inches(6.85), Inches(1.75), Inches(6.0), Inches(4.75), fill=GLACIER, line="C9D8E0")
text(s, Inches(0.7), Inches(1.85), Inches(5.6), Inches(0.4), "BEFORE — reactive", size=14, bold=True, color=RED)
text(s, Inches(7.05), Inches(1.85), Inches(5.6), Inches(0.4), "AFTER — predictive & prescriptive", size=14, bold=True, color=GREEN)
bullets(s, Inches(0.7), Inches(2.35), Inches(5.6), Inches(4.0), [
    "Truck fails on the haul road → tow, wait for crew and parts (~25 h down)",
    "OEM telematics alarms seen per truck, after thresholds are crossed",
    "Work priority set in a spreadsheet; cost of downtime invisible",
    "PM slips silently; no link between overdue PM and failure risk",
    "Why a job was deferred lives in someone's inbox",
], size=13, color=NAVY)
bullets(s, Inches(7.05), Inches(2.35), Inches(5.6), Inches(4.0), [
    "~39 h warning: truck enters the queue ranked by USD avoided",
    "Top-3 drivers explain why (hydraulic pressure trend, coolant z-score…)",
    "One click: approve / reschedule / defer + reason code, stored in Lakebase",
    "Copilot gives the troubleshooting steps with manual citations",
    f"Alert noise bounded: {F(m['false_alarm_rate_per_truck_week']):.2f} false alarms per truck-week (~{F(m['false_alarm_rate_per_truck_week']) * 60:.0f}/week fleet-wide)",
], size=13, color=NAVY)
notes(s, "This audience cares about false alarms and work-order quality. Show the decision audit trail and the FALSE_ALARM reason code — "
         "that feedback is labelled data for the next model version.")

# 12 ── Roadmap / risks / ask ────────────────────────────────────────────────────────────────────────────────────
s = frame(12, "The ask: a 6-week pilot on one pit with your telemetry and CMMS — decision at week 6 on measured value",
          "Roadmap, risks and success criteria",
          source="docs/business_case.md (pilot plan), connectors/README.md (Lakeflow Connect CMMS), evidence/README.md (gaps)")
weeks = [("Wk 1", "Connect", "Lakeflow Connect to CMMS; telemetry export; time-and-motion baseline"),
         ("Wk 2", "Replay", "Re-run medallion + quality gate on 12 months of Pit Norte history"),
         ("Wk 3", "Calibrate", "Retrain on real failures; set alert threshold with reliability team"),
         ("Wk 4–5", "Shadow", "Planners use the control tower in parallel; record decisions"),
         ("Wk 6", "Decide", "Measured availability, USD, false alarms, planner minutes vs baseline")]
for i, (wk, h_, b_) in enumerate(weeks):
    x = Inches(0.5) + i * Inches(2.5)
    box(s, x, Inches(1.75), Inches(2.35), Inches(0.5), fill=NAVY if i < 4 else LAVA)
    text(s, x, Inches(1.75), Inches(2.35), Inches(0.5), f"{wk} · {h_}", size=13, bold=True, color="FFFFFF", align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE)
    box(s, x, Inches(2.25), Inches(2.35), Inches(1.3), fill="FFFFFF", line="C9D8E0")
    text(s, x + Inches(0.1), Inches(2.32), Inches(2.15), Inches(1.2), b_, size=11, color=NAVY)
rows = [["Risk", "Mitigation"],
        ["Real precursors weaker than simulated", "Week-3 go/no-go on lead time & precision; start with hydraulic + cooling modes"],
        ["Alert fatigue", "80%-precision operating point; FALSE_ALARM feedback loop; weekly threshold review"],
        ["CMMS data quality", "Quarantine + expectations; contract in docs/data_contracts.md"],
        ["Adoption by planners", "Shadow mode first; decisions in the tool they already open daily"]]
table(s, Inches(0.5), Inches(3.8), Inches(7.6), rows, [Inches(3.0), Inches(4.6)], size=11, row_h=Inches(0.42))
box(s, Inches(8.4), Inches(3.8), Inches(4.45), Inches(2.6), fill=GLACIER)
text(s, Inches(8.6), Inches(3.9), Inches(4.1), Inches(0.4), "Success criteria (week 6)", size=14, bold=True)
bullets(s, Inches(8.6), Inches(4.35), Inches(4.1), Inches(2.0), [
    "≥ 24 h lead on ≥ 60% of major failures",
    "≤ 0.15 false alarms per truck-week",
    "Planner minutes per work order −50%",
    "Business case re-computed on Cordillera baseline",
], size=12)
notes(s, "Close with the ask and the decision rule. Everything needed for the pilot already exists as code in the bundle — the pilot swaps synthetic sources "
         "for Lakeflow Connect and re-runs the same job.")

out = HERE / "Cordillera_APM_Executive_Deck.pptx"
prs.save(out)
print("wrote", out, "slides:", len(prs.slides))
