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
from matplotlib.patches import FancyBboxPatch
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


def box(X, Y, text, w=1.75, h=.8, fc="white"):
    ax.add_patch(FancyBboxPatch((X - w / 2, Y - h / 2), w, h, boxstyle="round,pad=0.03,rounding_size=.08", fc=fc, ec=INK, lw=.8, zorder=3))
    ax.text(X, Y, text, ha="center", va="center", fontsize=7.5, color=INK, zorder=4)


def arrow(p, q, c, ls="-"):
    ax.annotate("", xy=q, xytext=p, arrowprops=dict(arrowstyle="-|>", color=c, lw=1.3, ls=ls, shrinkA=0, shrinkB=0, mutation_scale=8), zorder=2)


E, H, A = "#c98500", "#2a78d6", "#1baf7a"
for X, w, t in ((.1, 2.35, "Hexagon (site)"), (4.35, 9.95, "Port")):
    ax.add_patch(FancyBboxPatch((X, .25), w, 4.75, boxstyle="round,pad=0.02,rounding_size=.1", fc="#f6f5f1", ec="#c9c8c2", lw=.8, zorder=0))
    ax.text(X + .12, 5.08, t, fontsize=8.5, fontweight="bold", color=INK)
box(1.25, 3.6, "Wind farm"); box(1.25, 1.7, "Solar farm")
ax.plot([2.14, 2.45, 2.45, 2.14], [3.6, 3.6, 1.7, 1.7], color=E, lw=1.3)
arrow((2.45, 2.65), (4.75, 2.65), E); ax.text(3.4, 2.82, "line, losses", ha="center", fontsize=7.5, color=INK)
ax.plot([4.75, 4.75], [.8, 4.45], color=E, lw=3); ax.text(4.75, .4, "power\nbalance", ha="center", va="center", fontsize=7, color=INK)
arrow((4.75, 3.2), (5.25, 3.2), E); box(6.15, 3.2, "Electrolyser"); arrow((7.05, 3.2), (7.4, 3.2), H)
box(8.2, 3.2, "Compressor", w=1.55); arrow((9.0, 3.2), (9.55, 3.2), H); box(10.6, 3.2, "NH$_3$ trains\n(always on)", w=2.0)
arrow((8.2, 2.78), (8.2, 2.05), H); box(8.2, 1.6, "H$_2$ buffer", w=1.55)
ax.plot([9.0, 10.6], [1.6, 1.6], color=H, lw=1.3); arrow((10.6, 1.6), (10.6, 2.75), H)
arrow((7.4, 1.6), (7.07, 1.6), H); box(6.15, 1.6, "Fuel cell"); arrow((5.25, 1.6), (4.8, 1.6), E)
ax.plot([4.75, 10.6], [4.45, 4.45], color=E, lw=1.3); arrow((10.6, 4.45), (10.6, 3.65), E); arrow((8.2, 4.45), (8.2, 3.65), E)
arrow((11.62, 3.2), (12.15, 3.2), A); box(13.0, 3.2, "NH$_3$ tank", w=1.6); arrow((13.0, 2.78), (13.0, 1.95), A); box(13.0, 1.5, "Berth, weekly\nship call", w=1.9)
arrow((13.0, 1.08), (13.0, .05), A)
ax.text(12.85, .62, "system boundary", ha="right", fontsize=7, color=MUTED)
for k, (n, c) in enumerate((("electricity", E), ("hydrogen", H), ("ammonia", A))):
    ax.plot([8.6 + k * 1.95, 8.95 + k * 1.95], [5.2, 5.2], color=c, lw=2); ax.text(9.05 + k * 1.95, 5.2, n, va="center", fontsize=7.5, color=INK)
fig.savefig(OUT / "fig_flowsheet.png", dpi=250, bbox_inches="tight")
