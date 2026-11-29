"""Reprice our fixed designs with the cost data of Aldren et al. (StochasticModel default.json, central values, 2050).

    python scripts/lcoh_aldren_costs.py     -> results/summary/lcoh_aldren_costs.csv
Steps are cumulative. The design is kept; step 3 scales the electrolyser and the power it needs by the efficiency ratio
(an estimate, not a re-solve). Wind 2.145 MUSD per 3.3 MW turbine (650 USD/kW) and 0.0575 MUSD/yr; alkaline electrolyser
0.0972 MUSD per GJ/h (350 USD/kW) and 0.00194 MUSD per GJ/h/yr, efficiency 0.70 LHV; discount rate 12.1%, 30 years;
NH3 train 21.82 MUSD per (t NH3/h)^(2/3), i.e. 513 MUSD per 114 t/h train (the parent code multiplies by size^(2/3)), 4% O&M. Stack replacement keeps our rule at the new electrolyser cost.
"""
import csv, json
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
USD = 1.081269
crf = lambda r, n: r * (1 + r) ** n / ((1 + r) ** n - 1)
out = []
for s in ("84cf157", "84df613", "84cf149", "84df6b1"):
    acc = []
    for wy, seed in [(w, x) for w in ("", "_wy2022", "_wy2021") for x in (1, 101, 201)]:
        d = json.loads((ROOT / f"results/sites/GX_{s}ffffffff_STOCH3x3{wy}_rnd2w_seed{seed}/report.json").read_text(encoding="utf-8"))
        c, h = d["cost_breakdown_eur_per_year"], d["annual_h2eq_kg"]
        W, E = d["wind_mw"] * 1000, d["electrolyser_mw"] * 1000
        fixed = sum(c.values()) - c["wind"] - c["electrolyser"] - c["stack_replacement"]
        base = sum(c.values())
        w = W * (650 / USD * crf(.06, 20) + 0.0575e6 / 3300 / USD)
        e = E * (350 / USD * crf(.06, 20) + 0.00194e6 * 3.6 / 1000 / USD)
        st = c["stack_replacement"] * 350 / USD / 1250
        kw = (66.8 * .499 / .70 + 71.2 - 66.8) / 71.2
        ke = .499 / .70
        s1 = fixed + w + c["electrolyser"] + c["stack_replacement"]
        s2 = fixed + w + e + st
        s3 = fixed + w * kw + (e + st) * ke
        # everything at 12.1% over 30 years, and their train cost
        k = crf(.121, 30) / crf(.06, 20)
        capex = lambda name: c[name]
        om = {"h2_storage": 868 / (868 + 21700 * crf(.06, 20)), "nh3_synthesis": .1956 / (.1956 + 6.745 * crf(.06, 20))}
        hs = c["h2_storage"] * (om["h2_storage"] + (1 - om["h2_storage"]) * k)
        ns = d["nh3_trains"] * 114 ** (2 / 3) * 1e6 / USD * (21.82 * crf(.121, 30) + .8728)
        w4 = W * kw * (650 / USD * crf(.121, 30) + 0.0575e6 / 3300 / USD)
        e4 = E * ke * (350 / USD * crf(.121, 30) + 0.00194e6 * 3.6 / 1000 / USD)
        s4 = fixed - c["h2_storage"] - c["nh3_synthesis"] + hs + c["nh3_synthesis"] * (om["nh3_synthesis"] + (1 - om["nh3_synthesis"]) * k) + w4 + e4 + st * ke
        s5 = s4 - c["nh3_synthesis"] * (om["nh3_synthesis"] + (1 - om["nh3_synthesis"]) * k) + ns
        acc.append([x / h for x in (base, s1, s2, s3, s4, s5)])
    m = [sum(z) / len(z) for z in zip(*acc)]
    out.append(dict(zip(["site", "base", "wind_2050", "electrolyser_2050", "efficiency_070", "r121_30y", "train_cost"], [s] + [round(v, 2) for v in m])))
with open(ROOT / "results/summary/lcoh_aldren_costs.csv", "w", newline="") as f:
    w = csv.DictWriter(f, out[0].keys()); w.writeheader(); w.writerows(out)
for r in out:
    print(r)
