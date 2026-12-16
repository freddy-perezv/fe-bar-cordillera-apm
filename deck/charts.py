"""Matplotlib charts + raster logo for the executive deck (all numbers from deck/data.json)."""
from __future__ import annotations

import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib import font_manager  # noqa: E402
from matplotlib.patches import FancyBboxPatch, Polygon  # noqa: E402

HERE = Path(__file__).parent
ROOT = HERE.parent
OUT = HERE / "assets"
OUT.mkdir(exist_ok=True)
for f in [Path.home() / "Library/Fonts/DMSans-Regular.ttf", Path.home() / "Library/Fonts/DMSans-Bold.ttf"]:
    if f.exists():
        font_manager.fontManager.addfont(str(f))
plt.rcParams.update({"font.family": ["DM Sans", "Arial"], "font.size": 11, "axes.spines.top": False,
                     "axes.spines.right": False, "axes.edgecolor": "#5B6770", "axes.labelcolor": "#1B3139",
                     "xtick.color": "#5B6770", "ytick.color": "#5B6770"})
NAVY, COPPER, TEAL, SLATE, LAVA, GREEN, OAT = "#0F2A3D", "#B87333", "#3F7F9A", "#5B6770", "#FF3621", "#2E7D5B", "#F9F7F4"
PIT = {"PIT_NORTE": NAVY, "PIT_SUR": COPPER, "PIT_ESTE": TEAL}
D = json.loads((HERE / "data.json").read_text())
F = lambda v: float(v)


def save(fig, name):
    p = OUT / name
    fig.savefig(p, dpi=220, bbox_inches="tight", transparent=False, facecolor="white")
    plt.close(fig)
    return p


def logo(path: Path, size=4):
    fig, ax = plt.subplots(figsize=(size, size))
    ax.set_xlim(0, 96); ax.set_ylim(96, 0); ax.axis("off")
    ax.add_patch(FancyBboxPatch((0, 0), 96, 96, boxstyle="round,pad=0,rounding_size=18", fc=NAVY, ec="none"))
    ax.plot([8, 28, 38, 52, 66, 74, 88], [66, 40, 52, 30, 50, 42, 66], color="#E8F1F5", lw=size * 2.2, alpha=0.55,
            solid_joinstyle="round", solid_capstyle="round")
    ax.plot([44, 52, 60], [42, 30, 42], color=COPPER, lw=size * 3.1, solid_joinstyle="round", solid_capstyle="round")
    ax.text(37, 84, "C", ha="center", va="baseline", color="white", fontsize=size * 15, fontweight="bold")
    ax.text(60, 84, "M", ha="center", va="baseline", color=COPPER, fontsize=size * 15, fontweight="bold")
    fig.savefig(path, dpi=200, transparent=True, bbox_inches="tight", pad_inches=0)
    plt.close(fig)


def availability_trend():
    rows = D["weekly"]
    weeks = sorted({r["wk"][:10] for r in rows})[1:-1]
    fig, ax = plt.subplots(figsize=(7.2, 3.3))
    for pit, c in PIT.items():
        ys = [F(r["a"]) * 100 for r in rows if r["pit"] == pit and r["wk"][:10] in weeks]
        ax.plot(range(len(weeks)), ys, color=c, lw=2.2, label=pit.replace("PIT_", "Pit ").title())
    ax.axhline(93, color=LAVA, ls="--", lw=1.4)
    ax.text(len(weeks) - 1, 93.15, "pilot target 93%", color=LAVA, ha="right", fontsize=9)
    ax.set_xticks(range(0, len(weeks), 4)); ax.set_xticklabels([weeks[i][5:] for i in range(0, len(weeks), 4)])
    ax.set_ylabel("Physical availability (%)"); ax.legend(frameon=False, ncol=3, loc="lower left", fontsize=9)
    ax.set_ylim(86, 96)
    return save(fig, "availability_trend.png")


def cost_by_month():
    rows = [r for r in D["cost_month"]][1:-1]
    fig, ax = plt.subplots(figsize=(6.2, 3.3))
    xs = [r["m"][:7] for r in rows]; ys = [F(r["dc"]) / 1e6 for r in rows]
    ax.bar(xs, ys, color=NAVY, width=0.6)
    for x, y in zip(xs, ys):
        ax.text(x, y + 0.1, f"${y:.1f}M", ha="center", fontsize=9, color=NAVY)
    ax.set_ylabel("Unplanned downtime cost (USD M)"); ax.set_ylim(0, max(ys) * 1.2)
    return save(fig, "cost_by_month.png")


def scenarios():
    S = D["scenarios"]
    names = [("status_quo", "Today\n(OEM PM, no model)"), ("model_50", "Model alerts\n50% actioned"),
             ("model_70", "Model alerts\n70% actioned"), ("pm_17_model_70", "PM 17 d +\n70% actioned")]
    fig, ax = plt.subplots(figsize=(6.4, 3.3))
    vals = [S[k]["usd_impact_per_year"] / 1e6 for k, _ in names]
    bars = ax.bar([n for _, n in names], vals, color=[SLATE, COPPER, NAVY, TEAL], width=0.6)
    for b, v, (k, _) in zip(bars, vals, names):
        ax.text(b.get_x() + b.get_width() / 2, v + 0.25, f"${v:.1f}M\n{S[k]['scenario']['physical_availability'] * 100:.1f}% avail.",
                ha="center", fontsize=9, color=NAVY)
    ax.set_ylabel("USD / year vs today (simulated)"); ax.set_ylim(0, max(vals) * 1.35); ax.tick_params(axis="x", labelsize=9)
    return save(fig, "scenarios.png")


def importance():
    rows = D["importance"][::-1]
    labels = {"coolant": "Coolant temp", "hyd_press": "Hydraulic pressure", "trans_temp": "Transmission oil temp",
              "brake_temp": "Brake temp", "vibration": "Vibration", "fuel_rate": "Fuel rate"}
    def lab(f):
        for k, v in labels.items():
            if f.startswith(k + "_"):
                return f"{v} · {f[len(k) + 1:].replace('_', ' ')}"
        return f.replace("_", " ")
    fig, ax = plt.subplots(figsize=(5.6, 3.3))
    ax.barh([lab(r["feature"]) for r in rows], [F(r["mean_abs_shap"]) for r in rows], color=COPPER)
    ax.set_xlabel("mean |SHAP| (log-odds) on test window"); ax.tick_params(axis="y", labelsize=9)
    return save(fig, "importance.png")


def model_compare():
    m = D["model"]
    fig, ax = plt.subplots(figsize=(5.8, 3.0))
    labels = ["Test PR-AUC", "Recall @80% prec.", "Event recall\n(≤96 h)", "Actionable recall\n(≥24 h lead)"]
    vals = [F(m["test_pr_auc"]), F(m["test_recall_at_80_precision"]), F(m["event_recall"]), F(m["actionable_event_recall_24h"])]
    bars = ax.bar(labels, vals, color=[NAVY, NAVY, TEAL, COPPER], width=0.6)
    for b, v in zip(bars, vals):
        ax.text(b.get_x() + b.get_width() / 2, v + 0.02, f"{v:.2f}", ha="center", color=NAVY, fontsize=10)
    ax.set_ylim(0, 1.05); ax.tick_params(axis="x", labelsize=9)
    return save(fig, "model_metrics.png")


def build_all():
    logo(OUT / "cm_logo.png")
    logo(ROOT / "docs" / "brand" / "cm_logo.png")
    return [availability_trend(), cost_by_month(), scenarios(), importance(), model_compare()]


if __name__ == "__main__":
    print(build_all())
