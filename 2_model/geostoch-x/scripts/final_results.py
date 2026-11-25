"""Tables and figures of the report and presentation. Run from the geostoch-x folder, e.g.

    python scripts/final_results.py --runs 2023:1,101,201
    python scripts/final_results.py --runs 2023:1,101,201 2022:1,101,201 2021:1,101,201     (final)

A site is ranked only if every seed-year of --runs solved it. Its LCOH is the mean over the seed-years.
Writes results/summary/final/: sites.csv, top10.csv, numbers.json, fig_map.png, fig_top10.png, fig_costs.png,
fig_bridge.png, fig_geox.png.
"""
import argparse, json, os, sys
os.environ.setdefault("MKL_THREADING_LAYER", "SEQUENTIAL")
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.collections import PolyCollection
from matplotlib.colors import LinearSegmentedColormap, LogNorm
from geostochx.config import load_config
from geostochx.results import RAMP, hexagon_ring
from geostochx.sites import capacity_factors, load_site_table

ap = argparse.ArgumentParser()
ap.add_argument("--runs", nargs="+", default=["2023:1,101,201"])
a = ap.parse_args()
OUT = ROOT / "results/summary/final"
OUT.mkdir(parents=True, exist_ok=True)
INK, MUTED, GREY, ORANGE, BLUE = "#1a1a19", "#6b6b68", "#d9d8d3", "#eb6834", "#2a78d6"
plt.rcParams.update({"font.family": "Arial", "font.size": 9, "axes.edgecolor": MUTED, "axes.linewidth": .6,
                     "xtick.color": MUTED, "ytick.color": MUTED, "axes.spines.top": False, "axes.spines.right": False})
USD = 1.081269

rows = []
for item in a.runs:
    year, seeds = item.split(":")
    for seed in seeds.split(","):
        tag = "" if year == "2023" else f"_wy{year}"
        for f in (ROOT / "results/sites").glob(f"GX_*_STOCH3x3{tag}_rnd2w_seed{seed}/report.json"):
            d = json.loads(f.read_text(encoding="utf-8"))
            if d["status"] != "solved":
                continue
            r = {k: v for k, v in d.items() if not isinstance(v, (dict, list))}
            r.update({f"c_{k}": v for k, v in d["cost_breakdown_eur_per_kg_h2eq"].items()})
            rows.append({**r, "run": f"{year}:{seed}"})
D = pd.DataFrame(rows).rename(columns={"lcoh_eur_per_kg_h2eq": "lcoh"})
runs = sorted(D.run.unique())
wide = D.pivot(index="site_id", columns="run", values="lcoh")
full = wide.dropna()
num = D[D.site_id.isin(full.index)].groupby("site_id").mean(numeric_only=True)
T = num.copy()
T["std"] = full.std(axis=1)
T["lo"], T["hi"] = full.min(axis=1), full.max(axis=1)
T["trains_same"] = D[D.site_id.isin(full.index)].groupby("site_id").nh3_trains.nunique() == 1
cfg = load_config()
sites = load_site_table(cfg).set_index("h3_index")
CF = ROOT / "data/capacity_factors_2023.csv"   # precomputed, as the 2023 profiles of all sites are not in the repository
cf = (pd.read_csv(CF) if CF.exists() else capacity_factors(cfg, sites.reset_index())).set_index("h3_index")
T["port"] = sites.port_id
T["wind_cf"], T["solar_cf"] = cf.wind_cf, cf.solar_cf
T["geox_prod"] = sites.geox_production_lcoh_eur_per_kgH2
T["geox_deliv"] = sites.geox_lowest_delivered_cost_to_mejillones_eur_per_kgH2
T["solar_share"] = T.solar_mw / (T.solar_mw + T.wind_mw)
T = T.sort_values("lcoh")
T.insert(0, "rank", range(1, len(T) + 1))
T.to_csv(OUT / "sites.csv")
top = T.head(10)
top.to_csv(OUT / "top10.csv")

# how many pairs of top-ten neighbours can be told apart: paired differences over the runs
pair = []
for i in range(10):
    for j in range(i + 1, 10):
        x = (full.loc[top.index[j]] - full.loc[top.index[i]])
        pair.append(bool((x > 0).all()))
ranks = full.rank()
spear = ranks.corr().values[np.triu_indices(len(runs), 1)]
best10 = [set(full[r].nsmallest(10).index) for r in runs]
g = {"wind-led (solar share < 10%)": T[T.solar_share < .1], "mixed": T[(T.solar_share >= .1) & (T.solar_share < .9)],
     "solar-led (> 90%)": T[T.solar_share >= .9]}
N = {"runs": runs, "solved": {r: int(wide[r].notna().sum()) for r in runs}, "ranked": len(T), "all_sites": len(sites),
     "lcoh": {k: round(float(T.lcoh.quantile(q)), 2) for k, q in dict(min=0, q25=.25, median=.5, q75=.75, max=1).items()},
     "below6": int((T.lcoh < 6).sum()), "median_seed_std": round(float(T["std"].median()), 3),
     "median_cv_pct": round(float((T["std"] / T.lcoh).median() * 100), 1), "top10_std_mean": round(float(top["std"].mean()), 3),
     "spearman_runs": [round(float(s), 3) for s in spear],
     "top10_in_every_run": sorted(x[:7] for x in set.intersection(*best10)),
     "pairs_top10_same_order_in_all_runs": f"{sum(pair)}/45",
     "spearman_geox_prod": round(float(T.lcoh.corr(T.geox_prod, method="spearman")), 3),
     "spearman_geox_deliv": round(float(T.lcoh.corr(T.geox_deliv, method="spearman")), 3),
     "geox_top10_overlap": int(len(set(T.head(10).index) & set(T.geox_prod.nsmallest(10).index))),
     "trains_same_sites": int(T.trains_same.sum()), "trains_gt1": int((T.nh3_trains > 1.5).sum()),
     "circuits_gt1": int((T.line_circuits > 1.01).sum()),
     "groups": {k: {"n": len(v), "median": round(float(v.lcoh.median()), 2), "min": round(float(v.lcoh.min()), 2),
                    "flh": round(float(v.electrolyser_full_load_hours.median())),
                    "wind_cf": round(float(v.wind_cf.mean()), 3), "solar_cf": round(float(v.solar_cf.mean()), 3),
                    "lat": [round(float(v.latitude.min()), 1), round(float(v.latitude.max()), 1)],
                    "wind": round(float(v.c_wind.median()), 2), "solar": round(float(v.c_solar.median()), 2),
                    "ely": round(float((v.c_electrolyser + v.c_stack_replacement).median()), 2),
                    "buffer_fc": round(float((v.c_h2_storage + v.c_fuel_cell).median()), 2),
                    "curtailed": round(float(v.curtailed_fraction.median()), 3)} for k, v in g.items()},
     "top10": [[i[:7], round(r.lcoh, 2), round(r["std"], 2), round(r.cost_eur_per_t_nh3), r.port, round(r.wind_mw), round(r.solar_mw),
                round(r.electrolyser_mw), round(r.h2_storage_t), round(r.fuel_cell_mw), round(r.nh3_trains, 2), round(r.nh3_tank_t / 1000, 1),
                round(r.annual_nh3_loaded_t / 1000), round(r.geox_prod, 2), int(r.geox_rank), round(r.wind_cf, 3), round(r.line_km),
                round(r.latitude, 2), round(r.longitude, 2), round(r.wind_max_mw)] for i, r in top.iterrows()],
     "corr_wind_cf_top": round(float(T[T.solar_share < .1].lcoh.corr(T[T.solar_share < .1].wind_cf)), 3),
     "failed": sorted(x[:7] for x in set(sites.index) - set(T.index)),
     "proven": bool(D.proven_optimal.all()), "minutes_median": round(float(D.total_seconds.median() / 60), 1)}
(OUT / "numbers.json").write_text(json.dumps(N, indent=1))
print(json.dumps(N, indent=0)[:6500])

# ---- Fig: map
fig, axs = plt.subplots(1, 2, figsize=(6.6, 6.6), gridspec_kw={"width_ratios": [1, 1.55]})
cm = LinearSegmentedColormap.from_list("l", RAMP)
nrm = LogNorm(T.lcoh.min(), T.lcoh.quantile(.98))
ports = pd.read_csv(ROOT / "config/ports.csv")
for ax, zoom in zip(axs, (False, True)):
    fail = [hexagon_ring(s) for s in sites.index if s not in T.index]
    ax.add_collection(PolyCollection(fail, facecolors=GREY, edgecolors="#9a9994", linewidths=.4, hatch="////"))
    pc = PolyCollection([hexagon_ring(s) for s in T.index], array=T.lcoh.values, cmap=cm, norm=nrm, edgecolors="white", linewidths=.25)
    ax.add_collection(pc)
    if zoom:
        ax.add_collection(PolyCollection([hexagon_ring(s) for s in top.index], facecolors="none", edgecolors=ORANGE, linewidths=1.3))
    for p in ports.itertuples():
        ax.plot(p.longitude, p.latitude, "^", color=INK, ms=6, mec="white", mew=.8)
        if not zoom or p.latitude < -48:
            ax.annotate(p.port_name.split("_")[0] if p.port_id != "PORT_PTA" else "Punta Arenas", (p.longitude, p.latitude),
                        xytext=(6, 4) if not zoom else (-58, -12), textcoords="offset points", fontsize=8, color=INK)
    if zoom:
        ax.set_xlim(-76.6, -66.4); ax.set_ylim(-56.2, -48.4)
        ax.set_aspect(1 / np.cos(np.radians(52)))
        for i, (s, r) in enumerate(top.iterrows(), 1):
            ax.annotate(str(i), (r.longitude, r.latitude), ha="center", va="center", fontsize=7, color=INK, fontweight="bold",
                        bbox=dict(boxstyle="circle,pad=.12", fc="white", ec=ORANGE, lw=.6))
        ax.set_title("Southern Chile, ten cheapest sites ranked", fontsize=9, loc="left", color=INK)
    else:
        ax.set_xlim(-77, -62.5); ax.set_ylim(-56.2, -17); ax.set_aspect(1 / np.cos(np.radians(36)))
        ax.set_title("Chile", fontsize=9, loc="left", color=INK)
    ax.set_xlabel("Longitude (°)", fontsize=8, color=MUTED)
axs[0].set_ylabel("Latitude (°)", fontsize=8, color=MUTED)
cb = fig.colorbar(pc, ax=axs, orientation="horizontal", fraction=.035, pad=.09, shrink=.6, ticks=[5, 6, 8, 10, 12, 15, 20], extend="max")
cb.ax.set_xticklabels(["5", "6", "8", "10", "12", "15", "20"]); cb.minorticks_off()
cb.set_label("LCOH, EUR per kg H$_2$-eq loaded (log scale); hatched: not solved in every run", fontsize=8)
fig.savefig(OUT / "fig_map.png", dpi=250, bbox_inches="tight"); plt.close(fig)

# ---- Fig: top ten with every run
fig, ax = plt.subplots(figsize=(3.4, 2.9))
for k, (s, r) in enumerate(top.iterrows()):
    v = full.loc[s].values
    ax.plot([v.min(), v.max()], [k, k], color=GREY, lw=3, solid_capstyle="round", zorder=1)
    ax.plot(v, [k] * len(v), "o", ms=3.6, color=BLUE, mec="white", mew=.5, zorder=2, label="one seed-year" if k == 0 else None)
    ax.plot(r.lcoh, k, "D", ms=5, color=INK, mec="white", mew=.6, zorder=3, label="mean" if k == 0 else None)
ax.set_yticks(range(10), [f"{i+1}  {s[:7]}" for i, s in enumerate(top.index)], fontsize=8, color=INK)
ax.invert_yaxis(); ax.set_xlabel("LCOH, EUR per kg H$_2$-eq", fontsize=8)
ax.grid(axis="x", color="#ecebe6", lw=.6); ax.set_axisbelow(True); ax.tick_params(length=0)
ax.legend(frameon=False, fontsize=7.5, loc="lower center", bbox_to_anchor=(.45, 1), ncol=2)
fig.savefig(OUT / "fig_top10.png", dpi=250, bbox_inches="tight"); plt.close(fig)

# ---- Fig: cost split, top ten and median solar-led site
parts = [("Wind", ["wind"], "#2a78d6"), ("Solar", ["solar"], "#eda100"), ("Electrolyser and stacks", ["electrolyser", "stack_replacement"], "#1baf7a"),
         ("H$_2$ buffer and fuel cell", ["h2_storage", "fuel_cell"], "#4a3aa7"), ("NH$_3$ trains, tank and port", ["nh3_synthesis", "nh3_storage", "port"], "#e87ba4"),
         ("Line, compressor, water", ["transmission", "compressor", "water"], "#8a8984")]
so = g["solar-led (> 90%)"].sort_values("lcoh")
pick = list(top.index[:5]) + [so.index[0], so.index[len(so) // 2]]
names = [f"{i+1}  {s[:7]}" for i, s in enumerate(top.index[:5])] + [f"Best solar-led  {pick[5][:7]}", f"Median solar-led  {pick[6][:7]}"]
fig, ax = plt.subplots(figsize=(3.4, 2.6))
for k, s in enumerate(pick):
    left = 0
    for n, cols, col in parts:
        v = sum(T.loc[s].get(f"c_{c}", 0) for c in cols)
        ax.barh(k, v, left=left, color=col, height=.62, edgecolor="white", lw=.8, label=n if k == 0 else None); left += v
    ax.text(left + .12, k, f"{left:.2f}", va="center", fontsize=7.5, color=INK)
ax.set_yticks(range(len(pick)), names, fontsize=7.5, color=INK); ax.invert_yaxis(); ax.tick_params(length=0)
ax.set_xlim(0, T.loc[pick].lcoh.max() * 1.14); ax.set_xlabel("EUR per kg H$_2$-eq", fontsize=8)
ax.legend(frameon=False, fontsize=6.8, ncol=2, loc="lower center", bbox_to_anchor=(.3, 1), columnspacing=1, handlelength=1)
fig.savefig(OUT / "fig_costs.png", dpi=250, bbox_inches="tight"); plt.close(fig)

# ---- Fig: repricing (lcoh_bridge.csv), site with the lowest LCOH
b = pd.read_csv(ROOT / "results/summary/lcoh_bridge.csv").iloc[0]
items = [("No fixed O&M (as Geo-X)", b.no_om), ("Electrolyser EUR 600/kW", b.ely_600), ("Plant life 30 years", b.life_30), ("Discount rate 4%", b.r_4pct),
         ("Wind EUR 1,200/kW", b.wind_1200), ("Discount rate 8%", b.r_8pct)]
fig, ax = plt.subplots(figsize=(3.4, 1.9))
for k, (n, v) in enumerate(items):
    ax.barh(k, v - b.lcoh, left=b.lcoh, color=BLUE if v < b.lcoh else ORANGE, height=.55)
    ax.text(v + (-.04 if v < b.lcoh else .04), k, f"{v:.2f}", ha="right" if v < b.lcoh else "left", va="center", fontsize=7.5, color=INK)
ax.axvline(b.lcoh, color=INK, lw=.8); ax.text(b.lcoh, -.75, f"base {b.lcoh:.2f}", ha="center", fontsize=7.5, color=INK)
ax.set_yticks(range(len(items)), [n for n, _ in items], fontsize=7.5, color=INK); ax.invert_yaxis(); ax.tick_params(length=0)
ax.set_xlim(3.5, 5.95); ax.set_xlabel(f"LCOH at {b.site}, EUR per kg H$_2$-eq", fontsize=8)
fig.savefig(OUT / "fig_bridge.png", dpi=250, bbox_inches="tight"); plt.close(fig)

# ---- Fig: Geo-X against ours
fig, ax = plt.subplots(figsize=(3.4, 2.7))
for n, v, c in (("solar-led", g["solar-led (> 90%)"], "#eda100"), ("mixed", g["mixed"], "#8a8984"), ("wind-led", g["wind-led (solar share < 10%)"], BLUE)):
    ax.plot(v.geox_prod, v.lcoh, "o", ms=3.2, color=c, mec="white", mew=.3, label=n)
m = [3, float(max(T.geox_prod.max(), T.lcoh.max())) * 1.05]
ax.plot(m, m, color=MUTED, lw=.7, ls="--"); ax.set_xscale("log"); ax.set_yscale("log")
tk = [3, 5, 8, 12, 20, 30]
for axx in (ax.xaxis, ax.yaxis):
    axx.set_major_locator(matplotlib.ticker.FixedLocator(tk)); axx.set_major_formatter(matplotlib.ticker.FuncFormatter(lambda x, _: f"{x:g}")); axx.set_minor_locator(matplotlib.ticker.NullLocator())
ax.set_xlabel("Geo-X production LCOH, EUR/kg H$_2$", fontsize=8); ax.set_ylabel("This work, EUR/kg H$_2$-eq loaded", fontsize=8)
ax.legend(frameon=False, fontsize=7.5); fig.savefig(OUT / "fig_geox.png", dpi=250, bbox_inches="tight"); plt.close(fig)
