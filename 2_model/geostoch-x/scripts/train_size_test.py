"""Effect of the NH3 train size on LCOH: 57 t/h (242 t H2/day, text of Aldren et al. 2025) against our 114 t/h.

    python scripts/train_size_test.py        -> results/summary/train_size_test.csv (resumes)

2-week tree, 2023, seed 101. Train cost, electricity and limits scale with size, up to 10 trains instead of 5, so every
114 t/h design is also a 57 t/h design (two small trains per large one): 57 t/h can only be cheaper or equal.
"""
import json, os, sys, time
os.environ.setdefault("MKL_THREADING_LAYER", "SEQUENTIAL")
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT.parent / "src")]
import pandas as pd
from pyomo.environ import value
from geostochx import model as gm
from geostochx.__main__ import _override, _resolve_sites
from geostochx.config import load_config
from geostochx.sites import site_from_row
from geostochx.solve import dinkelbach, site_folder

OUT = ROOT / "results/summary/train_size_test.csv"
SITES = ["84df613ffffffff", "84cf157ffffffff", "84df6b1ffffffff", "84b3563ffffffff", "84cea15ffffffff", "84cfa87ffffffff"]
cfg = load_config(seed=101)
_override(cfg, "tree.sampling=random"); _override(cfg, "tree.stage_duration_h=336")
cfg["run_tag"] = "rnd2w"
cfg["nh3_synthesis"]["max_trains"] = 10
cfg["solver"]["options"]["Threads"] = 4
native = gm.core_parameters


def small(c):
    p = native(c)
    assert p["vector_production"]["single_train_throughput"]["NH3"] == 114
    p["vector_production"]["single_train_throughput"]["NH3"] = 57
    return p


gm.core_parameters = small
rows = _resolve_sites(cfg, ",".join(SITES)).set_index("h3_index", drop=False)
done = pd.read_csv(OUT).to_dict("records") if OUT.exists() else []
for s in SITES:
    if s in {d["site"] for d in done}:
        continue
    f = site_folder(cfg, s) / "report.json"
    old = json.loads(f.read_text(encoding="utf-8")) if f.exists() else {}
    ok = old.get("status") == "solved"
    t0 = time.time()
    r = {"site": s, "lcoh_114": old.get("lcoh_eur_per_kg_h2eq") if ok else None, "trains_114": old.get("nh3_trains") if ok else None,
         "wind_114": old.get("wind_mw") if ok else None, "buffer_114": old.get("h2_storage_t") if ok else None}
    try:
        m = gm.build_model(site_from_row(rows.loc[s]), cfg, f"TS57_{s}")
        assert abs(float(value(m.single_train_throughput_limit["NH3"])) - 57) < 1e-9
        h = dinkelbach(m, cfg)[-1]
        r.update(lcoh_57=h["ratio_eur_per_kg"], status_57=h["solver_status"], converged=h["converged"], trains_57=value(m.gx_trains),
                 wind_57=value(m.gx_wind_mw), solar_57=value(m.capacity_solar), buffer_57=value(m.capacity_gH2_storage) / 120)
    except Exception as e:
        r.update(lcoh_57=None, status_57=str(e)[:120])
    r["minutes"] = round((time.time() - t0) / 60, 1)
    done.append(r)
    pd.DataFrame(done).to_csv(OUT, index=False)
    print(r, flush=True)
print("FINISHED")
