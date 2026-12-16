"""Build the serialized Genie Agent definition (src/genie/cordillera_apm_genie_agent.json) from code.

python -m src.genie.build_space        -> writes the JSON the bundle deploys (resources/genie.yml)
IDs are deterministic (md5 of the text) so re-running produces a stable diff.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

import yaml

HERE = Path(__file__).parent
CAT = "fe_bar_cordillera"


def hid(text: str) -> str:
    return hashlib.md5(text.encode()).hexdigest()


TABLES = {
    f"{CAT}.gold.fleet_availability_daily": "Daily physical availability per truck: calendar, planned/unplanned down hours, operating hours, tons, failures.",
    f"{CAT}.gold.downtime_cost_by_site": "Monthly per-pit downtime, MTBF/MTTR and USD cost (assumption-based).",
    f"{CAT}.gold.pm_compliance_weekly": "Weekly per-pit preventive-maintenance compliance.",
    f"{CAT}.gold.truck_health_snapshot": "Current health of each truck (latest 24 h vs 30-day baseline), PM status, open work orders.",
    f"{CAT}.gold.failure_risk_scores": "Daily 72-hour failure probability per truck from the ML model, with USD avoided if actioned.",
    f"{CAT}.gold.failure_risk_drivers": "Top-3 SHAP risk drivers per truck per day with plain-language explanation.",
}
METRIC_VIEWS = [f"{CAT}.gold.apm_fleet_availability", f"{CAT}.gold.apm_downtime_cost"]

INSTRUCTIONS = [
    "You answer questions for Cordillera Minerals (fictional open-pit copper mine) about haul-truck Asset Performance Management. All data is synthetic; all USD values are simulated assumptions to be validated in a pilot.",
    "Vocabulary: haul truck = camión = CAEX = truck; pit = rajo = tajo (PIT_NORTE 'Pit Norte', PIT_SUR 'Pit Sur', PIT_ESTE 'Pit Este'); disponibilidad / DF = physical availability; utilización = utilization of availability; falla mayor = major failure; MTBF = mean time between failures; MTTR = mean time to repair; PM = preventive maintenance (mantenimiento preventivo).",
    "Physical availability = SUM(available_hours) / SUM(calendar_hours) - never average daily percentages. Prefer the metric views apm_fleet_availability and apm_downtime_cost (use MEASURE()) or compute ratios as ratio of sums from gold tables.",
    "MTBF = SUM(operating_hours) / SUM(major_failures). Unplanned downtime cost = unplanned_down_hours x USD 3,500/h (assumption).",
    "'Today', 'current' or 'now' means the latest date in the data: use is_latest = true in failure_risk_scores / failure_risk_drivers, and gold.truck_health_snapshot for current status. The synthetic data ends on 2026-12-14; interpret 'last N days/weeks' relative to MAX(date) in the table, not current_date().",
    "Risk bands: high = risk_score >= alert_threshold (alert = true); medium = at least half the threshold; low otherwise. Rank planner work by usd_avoided_if_actioned (priority_rank 1 = act first).",
    "PM compliance = SUM(pm_on_time) / SUM(pm_due) (a PM is on time if executed within due +/- 72 h).",
    "When the user writes in Spanish, answer in Spanish. Always show pit and truck ids as stored (e.g. PIT_NORTE, T028).",
]

SAMPLE_QUESTIONS = [
    "What was the fleet physical availability by pit last month?",
    "Which 5 haul trucks have the highest failure risk today and why?",
    "How many USD could we avoid today if we act on all high-risk alerts?",
    "What is the PM compliance by pit over the last 8 weeks?",
    "¿Cuál es el MTBF por rajo?",
    "Which trucks have their PM overdue by more than 3 days?",
]

EXAMPLE_SQL = [
    ("Fleet physical availability by pit",
     f"SELECT `Pit`, MEASURE(`Physical Availability`) AS physical_availability FROM {CAT}.gold.apm_fleet_availability GROUP BY ALL ORDER BY 1"),
    ("Top 10 trucks to act on today (prescriptive ranking)",
     f"SELECT priority_rank, truck_id, pit_id, risk_score, risk_band, likely_failure_mode, usd_avoided_if_actioned, recommended_action FROM {CAT}.gold.failure_risk_scores WHERE is_latest ORDER BY priority_rank LIMIT 10"),
    ("Monthly unplanned downtime cost by pit",
     f"SELECT `Month`, `Pit`, MEASURE(`Unplanned Downtime Cost USD`) AS cost_usd FROM {CAT}.gold.apm_downtime_cost GROUP BY ALL ORDER BY 1, 2"),
]


def build() -> dict:
    bench = yaml.safe_load(open(HERE / "benchmark.yml"))
    tables = [{"identifier": t} for t in sorted(TABLES)]
    space = {
        "version": 2,
        "config": {"sample_questions": sorted([{"id": hid("sq" + q), "question": [q]} for q in SAMPLE_QUESTIONS],
                                              key=lambda x: x["id"])},
        "data_sources": {"tables": tables,
                         "metric_views": [{"identifier": m} for m in sorted(METRIC_VIEWS)]},
        "instructions": {
            "text_instructions": [{"id": hid("instructions-v1"), "content": [l + "\n" for l in INSTRUCTIONS]}],
            "example_question_sqls": sorted([{"id": hid("ex" + q), "question": [q], "sql": [s]} for q, s in EXAMPLE_SQL],
                                            key=lambda x: x["id"]),
        },
        "benchmarks": {"questions": sorted([{"id": hid("bm" + b["id"]), "question": [b["question"]],
                                             "answer": [{"format": "SQL", "content": [b["sql"]]}]}
                                            for b in bench["questions"]], key=lambda x: x["id"])},
    }
    return space


if __name__ == "__main__":
    out = HERE / "cordillera_apm_genie_agent.json"
    out.write_text(json.dumps(build(), indent=2, ensure_ascii=False))
    print("wrote", out)
