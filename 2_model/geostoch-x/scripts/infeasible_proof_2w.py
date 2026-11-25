"""Are the unsolved 2-week-tree sites infeasible?  Run from the geostoch-x folder:

    python scripts/infeasible_proof_2w.py            -> results/summary/infeasible_proof_2w.csv (resumes)

Every path of the tree is one of the tree's constraints, so if a single path (with a plant of its own and full
knowledge of its weather) is infeasible, the whole tree is. The paths are tried from the least power upwards, with
Gurobi's DualReductions off, so "infeasible" is a proof and not "infeasible or unbounded". If no path tried is
infeasible the full tree model is solved (first feasible solution is enough).
"""
import os, sys, copy, json, time
os.environ.setdefault("MKL_THREADING_LAYER", "SEQUENTIAL")
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT.parent / "src")]
import numpy as np
import pandas as pd
from pyomo.environ import SolverFactory
from PyStochOpt import StochasticGrid
from geostochx import weeks as wk
from geostochx.__main__ import _override, _resolve_sites
from geostochx.config import load_config
from geostochx.model import build_model
from geostochx.sites import site_from_row, weather_files
from geostochx.solve import site_folder

MAX_PATHS, LIMIT = 3, 60  # LIMIT s per path; full tree only with --full
CASES = [(2022, 1), (2022, 2), (2022, 3), (2023, 101)]
if "--control" in sys.argv:  # solved sites, to see that the test does not call them infeasible
    CASES = [(2022, 2)]
OUT = ROOT / "results/summary" / ("infeasible_proof_2w_control.csv" if "--control" in sys.argv else "infeasible_proof_2w.csv")


def config(year, seed):
    c = load_config(seed=seed, weather_year=None if year == 2023 else year)
    _override(c, "tree.sampling=random"); _override(c, "tree.stage_duration_h=336")
    c["run_tag"] = "rnd2w"
    return c


def path_model(cfg, site, weather, leaf, key):  # as in evpi_2w.py
    nodes = [0, leaf // 9, leaf // 3, leaf]
    wind, solar = weather
    n_h = cfg["tree"]["stage_duration_h"]

    def node_weather(_tree, grid, _branches):
        w, s = {}, {}
        for p in grid:
            q = (nodes[p[1] // n_h], p[1], p[2])
            w[tuple(p)], s[tuple(p)] = float(wind[q]), float(solar[q])
        return w, s

    one = wk.WeekTree(n_h, 0, [[0]] * 3, [[1.0]] * 3, None, None, None, 0.0, 0.0)
    c = copy.deepcopy(cfg)
    c["tree"] = {**cfg["tree"], "n_stochastics": 1}
    saved = wk.build_week_tree, wk.uses_representative_weeks, wk.node_weather
    wk.build_week_tree, wk.uses_representative_weeks = (lambda *_a, **_k: one), (lambda *_a, **_k: True)
    wk.node_weather = node_weather
    try:
        return build_model(site, c, key)
    finally:
        wk.build_week_tree, wk.uses_representative_weeks, wk.node_weather = saved


def solver(cfg):
    s = SolverFactory(cfg["solver"]["name"])
    s.options.update({**cfg["solver"]["options"], "DualReductions": 0, "SolutionLimit": 1, "TimeLimit": LIMIT, "Threads": 2})
    return s


done = pd.read_csv(OUT, dtype={"site": str}).to_dict("records") if OUT.exists() else []
seen = {(r["year"], r["seed"], r["site"]) for r in done}
for year, seed in CASES:
    cfg = config(year, seed)
    rows = _resolve_sites(cfg, "all")
    todo = []
    for _, row in rows.iterrows():
        f = site_folder(cfg, row["h3_index"]) / "report.json"
        solved = f.exists() and json.loads(f.read_text(encoding="utf-8"))["status"] == "solved"
        if row["weather_available"] and solved == ("--control" in sys.argv):
            todo.append(row)
    if "--control" in sys.argv:
        todo = todo[-400::100]
    print(year, seed, len(rows), "sites,", len(todo), "to test", flush=True)
    t = cfg["tree"]
    g = StochasticGrid(t["n_stages"], t["n_stochastics"], t["stage_duration_h"], seed)
    for row in todo:
        site = site_from_row(row)
        if (year, seed, site.site_id) in seen:
            continue
        t0 = time.time()
        try:
            wf, sf = weather_files(cfg, site.site_id)
            weather = tuple(dict(g.add_dataset(f.name, str(f.parent.resolve()), cluster=False)) for f in (wf, sf))
            # mean power per block if all the land is built (as in infeasible_check_2w.py)
            b = {}
            for (n, h, d), v in weather[0].items():
                p = min(site.wind_max_mw / 4 * v * 0.97 / 3.6 + site.solar_max_mw * weather[1][n, h, d] * 0.0036 / 3.6, 16000)
                b.setdefault((h // 336, n), []).append(p * (1 - site.line_loss_fraction))
            b = {k: np.mean(v) for k, v in b.items()}
            power = {l: np.mean([b[k, l // 3 ** (3 - k)] for k in range(4)]) for l in range(27)}
            verdict, proof, tried = None, "", 0
            for leaf in sorted(power, key=power.get)[:MAX_PATHS]:
                tried += 1
                m = path_model(cfg, site, weather, leaf, f"IP_{site.site_id}_{year}_{seed}")
                m.gx_lambda.set_value(10.0)
                cond = str(solver(cfg).solve(m, load_solutions=False).solver.termination_condition)
                del m
                if cond == "infeasible":
                    verdict, proof = "infeasible", f"path {leaf}"
                    break
            if verdict is None and "--full" not in sys.argv:
                verdict, proof = "not proven", f"last path: {cond}"
            elif verdict is None:
                m = build_model(site, cfg, f"IPF_{site.site_id}_{year}_{seed}")
                m.gx_lambda.set_value(10.0)
                cond = str(solver(cfg).solve(m, load_solutions=False).solver.termination_condition)
                del m
                verdict, proof = ("infeasible" if cond == "infeasible" else "not proven: " + cond), "full tree"
        except Exception as e:
            verdict, proof, tried = "error", f"{type(e).__name__}: {e}"[:150], 0
            power = {0: float("nan")}
        done.append({"year": year, "seed": seed, "site": site.site_id, "verdict": verdict, "proof": proof, "paths_tried": tried,
                     "worst_path_mw": min(power.values()), "seconds": round(time.time() - t0)})
        pd.DataFrame(done).to_csv(OUT, index=False)
        print(time.strftime("%H:%M:%S"), done[-1], flush=True)
print("FINISHED")
