"""Ridgeline of LCOH across seed-years for the ten cheapest sites, and the hub flowsheet. Run after final_results.py.

    python scripts/final_ridge_flowsheet.py --runs 2023:1,2,3,101,201 2022:1,2,3        (draft)
    python scripts/final_ridge_flowsheet.py --runs 2023:1,101,201 2022:1,101,201 2021:1,101,201   (final)

Writes fig_ridge.png and fig_flowsheet.png to results/summary/final/.
The curve is a Gaussian kernel density estimate (Scott's rule) of few points, so every point is drawn as well.
"""
import argparse, json, os
os.environ.setdefault("MKL_THREADING_LAYER", "SEQUENTIAL")
from pathlib import Path
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, FancyArrowPatch, Rectangle
from matplotlib.path import Path as MPath
ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "results/summary/final"
ap = argparse.ArgumentParser(); ap.add_argument("--runs", nargs="+", required=True); a = ap.parse_args()
INK, MUTED = "#1a1a19", "#6b6b68"
COL = {"2021": "#1baf7a", "2022": "#eb6834", "2023": "#2a78d6"}
plt.rcParams.update({"font.family": "Arial", "font.size": 8, "axes.spines.top": False, "axes.spines.right": False, "axes.spines.left": False, "axes.edgecolor": MUTED})
top = list(pd.read_csv(OUT / "top10.csv").site_id)
runs = [(i.split(":")[0], s) for i in a.runs for s in i.split(":")[1].split(",")]
V = {}
for s in top:
    V[s] = []
    for y, seed in runs:
        f = ROOT / f"results/sites/GX_{s}_STOCH3x3{'' if y == '2023' else '_wy' + y}_rnd2w_seed{seed}/report.json"
        if f.exists():
            d = json.loads(f.read_text(encoding="utf-8"))
            if d["status"] == "solved":
                V[s].append((d["lcoh_eur_per_kg_h2eq"], y))
print({s[:7]: len(v) for s, v in V.items()}, "of", len(runs))
allv = [x for v in V.values() for x, _ in v]
x = np.linspace(min(allv) - .35, max(allv) + .35, 500)
K = {}
for s in top:
    v = np.array([q for q, _ in V[s]])
    h = v.std(ddof=1) * len(v) ** -.2
    K[s] = np.exp(-.5 * ((x[:, None] - v) / h) ** 2).sum(1) / (len(v) * h * np.sqrt(2 * np.pi))
peak = max(k.max() for k in K.values())
fig, ax = plt.subplots(figsize=(3.5, 4.1))
for i, s in enumerate(top):
    y0 = -i
    z = 3 * i
    ax.fill_between(x, y0, y0 + K[s] / peak * 1.7, color="#9ec5f4", alpha=.75, lw=0, zorder=z)
    ax.plot(x, y0 + K[s] / peak * 1.7, color=INK, lw=.8, zorder=z + 1)
    for q, yr in V[s]:
        ax.plot(q, y0, "o", ms=3.4, color=COL[yr], mec="white", mew=.4, zorder=z + 2, clip_on=False)
    m = np.mean([q for q, _ in V[s]])
    ax.plot([m, m], [y0, y0 + np.interp(m, x, K[s]) / peak * 1.7], color=INK, lw=1, ls=":", zorder=z + 2)
ax.set_yticks([-i for i in range(10)], [f"{i+1}  {s[:7]}" for i, s in enumerate(top)], color=INK); ax.tick_params(axis="y", length=0)
ax.set_xlabel("LCOH, EUR per kg H$_2$-eq"); ax.set_ylim(-9.35, 1.9); ax.set_xlim(x[0], x[-1])
for yr in sorted({y for y, _ in runs}):
    ax.plot([], [], "o", ms=4, color=COL[yr], label=f"{yr} weather")
ax.plot([], [], color=INK, ls=":", label="mean")
ax.legend(frameon=False, fontsize=7.5, ncol=4, loc="lower center", bbox_to_anchor=(.42, 1.0), columnspacing=1, handletextpad=.3)
fig.savefig(OUT / "fig_ridge.png", dpi=250, bbox_inches="tight"); plt.close(fig)

# ---- flowsheet
fig, ax = plt.subplots(figsize=(7.2, 2.75)); ax.set_xlim(0, 14.4); ax.set_ylim(0, 5.5); ax.axis("off")


PAD = .03  # FancyBboxPatch pad: a box's drawn edge is this far outside w x h
LW = 1.3   # one line width for every link


def box(X, Y, text, w=1.75, h=.8, fc="white"):
    ax.add_patch(FancyBboxPatch((X - w / 2, Y - h / 2), w, h, boxstyle="round,pad=0.03,rounding_size=.08", fc=fc, ec=INK, lw=.8, zorder=3))
    ax.text(X, Y, text, ha="center", va="center", fontsize=7.5, color=INK, zorder=4)
    return dict(l=X - w / 2 - PAD, r=X + w / 2 + PAD, t=Y + h / 2 + PAD, b=Y - h / 2 - PAD, x=X, y=Y)


def link(pts, c, head=True):
    """One polyline from pts[0] to pts[-1]; same width, square joins and, if head, the same
    arrowhead with its tip exactly on the last point (a box edge)."""
    path = MPath(pts, [MPath.MOVETO] + [MPath.LINETO] * (len(pts) - 1))
    ax.add_patch(FancyArrowPatch(path=path, arrowstyle="-|>,head_length=4,head_width=2.2" if head else "-",
                                 color=c, lw=LW, shrinkA=0, shrinkB=0, mutation_scale=1,
                                 joinstyle="miter", capstyle="butt", zorder=2))


E, H, A = "#c98500", "#2a78d6", "#1baf7a"
for X, w, t in ((.1, 2.35, "Hexagon (site)"), (4.35, 9.95, "Port")):
    ax.add_patch(FancyBboxPatch((X, .25), w, 4.75, boxstyle="round,pad=0.02,rounding_size=.1", fc="#f6f5f1", ec="#c9c8c2", lw=.8, zorder=0))
    ax.text(X + .12, 5.08, t, fontsize=8.5, fontweight="bold", color=INK)
wind = box(1.25, 3.6, "Wind farm"); solar = box(1.25, 1.7, "Solar farm")
ely = box(6.15, 3.2, "Electrolyser"); comp = box(8.2, 3.2, "Compressor", w=1.55)
nh3 = box(10.6, 3.2, "NH$_3$ trains\n(always on)", w=2.0); buf = box(8.2, 1.6, "H$_2$ buffer", w=1.55)
fc = box(6.15, 1.6, "Fuel cell"); tank = box(13.0, 3.2, "NH$_3$ tank", w=1.6)
berth = box(13.0, 1.5, "Berth, weekly\nship call", w=1.9)
# power balance: a node (busbar) drawn as a narrow bar, not as a thick line
BL, BR, BB, BT = 4.69, 4.81, .8, 4.45
ax.add_patch(Rectangle((BL, BB), BR - BL, BT - BB + .06, fc=E, ec="none", zorder=2.5))
ax.text((BL + BR) / 2, .4, "power\nbalance", ha="center", va="center", fontsize=7, color=INK)
J = 2.45  # x where wind and solar join
link([(wind["r"], wind["y"]), (J, wind["y"]), (J, 2.65), (BL, 2.65)], E)
link([(solar["r"], solar["y"]), (J, solar["y"]), (J, 2.65)], E, head=False)
ax.text(3.57, 2.82, "line, losses", ha="center", fontsize=7.5, color=INK)
link([(BR, ely["y"]), (ely["l"], ely["y"])], E)
link([(BR, BT), (nh3["x"], BT), (nh3["x"], nh3["t"])], E)
link([(comp["x"], BT), (comp["x"], comp["t"])], E)
link([(fc["l"], fc["y"]), (BR, fc["y"])], E)
link([(ely["r"], ely["y"]), (comp["l"], comp["y"])], H)
link([(comp["r"], comp["y"]), (nh3["l"], nh3["y"])], H)
link([(comp["x"], comp["b"]), (buf["x"], buf["t"])], H)
link([(buf["r"], buf["y"]), (nh3["x"], buf["y"]), (nh3["x"], nh3["b"])], H)
link([(buf["l"], buf["y"]), (fc["r"], fc["y"])], H)
link([(nh3["r"], nh3["y"]), (tank["l"], tank["y"])], A)
link([(tank["x"], tank["b"]), (berth["x"], berth["t"])], A)
link([(berth["x"], berth["b"]), (berth["x"], .05)], A)
ax.text(12.85, .62, "system boundary", ha="right", fontsize=7, color=MUTED)
for k, (n, c) in enumerate((("electricity", E), ("hydrogen", H), ("ammonia", A))):
    ax.plot([8.6 + k * 1.95, 8.95 + k * 1.95], [5.2, 5.2], color=c, lw=LW, solid_capstyle="butt"); ax.text(9.05 + k * 1.95, 5.2, n, va="center", fontsize=7.5, color=INK)
fig.savefig(OUT / "fig_flowsheet.png", dpi=250, bbox_inches="tight")
