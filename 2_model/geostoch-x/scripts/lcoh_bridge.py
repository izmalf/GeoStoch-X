"""Why is our LCOH above published values?  Run from the geostoch-x folder: python scripts/lcoh_bridge.py

Reads solved reports (no optimisation). For each site, averaged over the seeds given:
  1. splits every cost component into annualised CAPEX and fixed O&M;
  2. reprices the same design under other cost assumptions. The design is fixed, so a cheaper case is an upper
     bound: re-optimising can only lower it further.
Output: results/summary/lcoh_bridge.csv
"""
import csv, json, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
import yaml
C = yaml.safe_load(open(ROOT / "config/geostoch_x.yaml", encoding="utf-8"))
USD = C["financial"]["usd_per_eur_2023"]
SEEDS = [1, 101, 201]
YEARS = ["", "_wy2022", "_wy2021"]  # 2023, 2022, 2021 weather
SITES = ["84cf157", "84df613", "84cf149", "84df6b1"]


def crf(r, n):
    return r * (1 + r) ** n / ((1 + r) ** n - 1)


def parts(d, r=0.06, wind=1580e3, ely=1250e3, no_om=False, n=20):
    """Annual EUR by component, CAPEX and fixed O&M apart. Keys: (component, 'capex'|'om'|'variable')."""
    a = crf(r, n)
    k = 0.0 if no_om else 1.0
    nh3_t = d["nh3_trains"] * 114.0
    p = {
        ("wind", "capex"): d["wind_mw"] * wind * a, ("wind", "om"): k * d["wind_mw"] * 39768,
        ("solar", "capex"): d["solar_mw"] * 1470e3 * a, ("solar", "om"): k * d["solar_mw"] * 9500,
        ("electrolyser", "capex"): d["electrolyser_mw"] * ely * a, ("electrolyser", "om"): k * d["electrolyser_mw"] * ely * 0.03,
        ("h2_storage", "capex"): d["h2_storage_t"] * S * 21700 * a, ("h2_storage", "om"): k * d["h2_storage_t"] * S * 868,
        ("compressor", "capex"): d["compressor_t_h2_per_h"] * 9.8e6 / USD * crf(r, 15),
        ("compressor", "om"): k * d["compressor_t_h2_per_h"] * 0.196e6 / USD,
        ("fuel_cell", "capex"): d["fuel_cell_mw"] * 0.8388e6 / USD * crf(r, 10),
        ("fuel_cell", "om"): k * d["fuel_cell_mw"] * 0.033588e6 / USD,
        ("nh3_synthesis", "capex"): nh3_t * T * 6.745e6 / USD * a, ("nh3_synthesis", "om"): k * nh3_t * T * 0.1956e6 / USD,
    }
    c = d["cost_breakdown_eur_per_year"]
    f = ely / 1250e3
    p[("stack_replacement", "variable")] = c["stack_replacement"] * f
    p[("other", "all")] = c["nh3_storage"] + c["port"] + c["water"]
    p[("transmission", "all")] = c["transmission"]
    return p


out = []
for s in SITES:
    ds = []
    for wy, seed in [(w, x) for w in YEARS for x in SEEDS]:
        f = ROOT / f"results/sites/GX_{s}ffffffff_STOCH3x3{wy}_rnd2w_seed{seed}/report.json"
        d = json.loads(f.read_text(encoding="utf-8")) if f.exists() else {}
        if d.get("status") == "solved":
            ds.append(d)
    if not ds:
        continue
    res = {}
    for d in ds:
        c = d["cost_breakdown_eur_per_year"]
        # storage energy and train size factors from the report itself, so units cannot drift
        S = c["h2_storage"] / (d["h2_storage_t"] * (21700 * crf(.06, 20) + 868))
        T = c["nh3_synthesis"] / (d["nh3_trains"] * 114.0 * (6.745e6 * crf(.06, 20) + .1956e6) / USD)
        h = d["annual_h2eq_kg"]
        b = parts(d)
        assert abs(sum(b.values()) / d["annual_cost_eur"] - 1) < 2e-3, (s, sum(b.values()), d["annual_cost_eur"])
        tot = lambda **kw: sum(parts(d, **kw).values()) / h
        row = {"lcoh": sum(b.values()) / h, "fixed_om": sum(v for (_, t), v in b.items() if t == "om") / h,
               "nh3_chain": (c["nh3_synthesis"] + c["nh3_storage"] + c["port"]) / h, "line": c["transmission"] / h,
               "buffer_fc": (c["h2_storage"] + c["fuel_cell"]) / h, "compressor": c["compressor"] / h,
               "wind_total": c["wind"] / h, "solar_total": c["solar"] / h,
               "ely_total": (c["electrolyser"] + c["stack_replacement"]) / h,
               "no_om": tot(no_om=True), "wind_1200": tot(wind=1200e3), "ely_600": tot(ely=600e3),
               "wind_1200_ely_600": tot(wind=1200e3, ely=600e3), "life_30": tot(n=30),
               "r_8pct": tot(r=.08), "r_4pct": tot(r=.04), "ely_flh": d["electrolyser_full_load_hours"],
               "kwh_per_kg_shipped": d["electrolyser_mw"] * d["electrolyser_full_load_hours"] * 1000 / h,
               "curtailed": d["curtailed_fraction"]}
        for k, v in row.items():
            res.setdefault(k, []).append(v)
    r = {"site": s, "seeds": len(ds), **{k: round(sum(v) / len(v), 4) for k, v in res.items()}}
    out.append(r)
with open(ROOT / "results/summary/lcoh_bridge.csv", "w", newline="") as fh:
    w = csv.DictWriter(fh, out[0].keys()); w.writeheader(); w.writerows(out)
for k in out[0]:
    print(f"{k:20s}", *[f"{str(r[k]):>10s}" for r in out])
