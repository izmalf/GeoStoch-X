"""Expected value of perfect information (EVPI), ratio-consistent.

The stochastic (recourse) problem RP chooses ONE design for all 27 paths of the
tree and operates it without seeing later branches:

    RP = min over x of  E[cost(x, s)] / E[output(x, s)]

The wait-and-see problem WS removes both restrictions: every path s gets its own
design x_s and operation, chosen knowing the path in advance:

    WS = min over x_1..x_27 of  sum_s p_s cost_s(x_s) / sum_s p_s output_s(x_s)

WS keeps the same ratio of expectations as RP (an average of per-path LCOHs would
not be comparable and could exceed RP). It is RP with constraints removed, so
WS <= RP and EVPI = RP - WS >= 0 up to the solver tolerances.

Dinkelbach separates WS: for a fixed lambda,
    min sum_s p_s (cost_s - lambda * output_s) = sum_s p_s min (cost_s - lambda * output_s),
so each iteration solves the 27 one-path models independently, then sets lambda to
sum p_s cost_s / sum p_s output_s. Starting from lambda = RP makes the first step
already <= RP. Each one-path model is the stochastic model with one branch per
stage, filled with that path's four weeks (same constraints, costs and
annualisation as the tree).
"""
from __future__ import annotations  # allows newer type-hint syntax

import copy  # deep copies of the config
import json  # read and write report.json
import math  # isfinite
import time  # measure run time

import pandas as pd  # tables and CSV files
from pyomo.environ import SolverFactory, TerminationCondition, value  # solver, stop reasons, read a number

from . import weeks as weeks_mod  # the clustered-tree module (its functions are swapped temporarily below)
from .config import Config  # the settings object
from .model import build_model  # builds the optimisation model
from .sites import Site  # site record
from .solve import run_key, site_folder  # run names and result folders


def evpi_folder(cfg: Config, site_id: str):  # results folder: same as the stochastic run with EVPI instead of STOCH
    folder = site_folder(cfg, site_id)
    return folder.with_name(folder.name.replace("STOCH", "EVPI"))


def path_trees(tree: weeks_mod.WeekTree, stages: int, branches: int) -> list[tuple[int, float, weeks_mod.WeekTree]]:
    """(path index, probability, one-branch WeekTree holding that path's weeks)."""
    out = []  # one entry per path
    for leaf in range(branches ** stages):  # each of the 27 paths
        digits, node = [], leaf  # write the path number in base 3: one digit per stage
        for _ in range(stages):  # 3 stages
            digits.append(node % branches)  # last digit = branch taken at the last stage
            node //= branches  # move to the parent
        digits.reverse()                       # branch taken at stage 1, 2, 3
        starts = [[tree.stage_starts_h[k][b]] for k, b in enumerate(digits)]  # that branch's week at each stage
        one = weeks_mod.WeekTree(tree.week_h, tree.root_start_h, starts, [[1.0]] * stages,  # a tree with one branch per
                                 tree.worst_start_h, tree.wind, tree.solar,  # stage (probability 1) holding these weeks
                                 tree.year_mean_output_cf, tree.tree_mean_output_cf)
        out.append((leaf, weeks_mod.path_probability(tree, leaf, stages, branches), one))  # with the path's probability
    return out


def build_path_model(site: Site, cfg: Config, one_tree, key: str):
    """The GeoStoch-X model with one branch per stage, on the given path's weeks."""
    path_cfg = copy.deepcopy(cfg)  # a copy of the config ...
    path_cfg["tree"] = {**cfg["tree"], "n_stochastics": 1}  # ... with one branch per stage
    saved = weeks_mod.build_week_tree, weeks_mod.uses_representative_weeks  # keep the real functions
    weeks_mod.build_week_tree = lambda *_a, **_k: one_tree  # temporarily: "the tree" is this path's weeks
    weeks_mod.uses_representative_weeks = lambda *_a, **_k: True  # and always use it
    try:
        return build_model(site, path_cfg, key)  # build the one-path model
    finally:
        weeks_mod.build_week_tree, weeks_mod.uses_representative_weeks = saved  # put the real functions back


def wait_and_see(site: Site, cfg: Config, lambda_start: float) -> tuple[list[dict], list[dict]]:
    tree_cfg = cfg["tree"]  # tree settings
    stages, branches = tree_cfg["n_stages"], tree_cfg["n_stochastics"]  # 3, 3
    tree = weeks_mod.build_week_tree(site, cfg)  # the clustered tree (same weeks as the stochastic run)
    paths = path_trees(tree, stages, branches)  # its 27 paths
    if abs(sum(p for _, p, _ in paths) - 1.0) > 1e-9:  # path probabilities must add up to 1
        raise RuntimeError("path probabilities do not sum to 1")
    key = run_key(site.site_id, cfg)  # run name
    models = [(leaf, p, build_path_model(site, cfg, one, f"{key}_EVPI_p{leaf:02d}"))  # one model per path
              for leaf, p, one in paths]
    solver = SolverFactory(cfg["solver"]["name"])  # Gurobi
    solver.options.update(cfg["solver"].get("options") or {})  # with the config's options
    settings = cfg["dinkelbach"]  # tolerance and iteration limit
    multiplier = lambda_start  # first guess = the stochastic LCOH (RP)
    history, per_path = [], []
    for iteration in range(1, settings["max_iterations"] + 1):  # Dinkelbach iterations
        cost = output = 0.0  # expected cost and output over the paths
        per_path = []  # this iteration's per-path results
        all_optimal = True  # becomes False if any solve hits the time limit
        for leaf, p, m in models:  # each path's model
            m.gx_lambda.set_value(multiplier)  # same lambda for every path
            result = solver.solve(m, warmstart=iteration > 1 and solver.warm_start_capable())  # its own best design
            cond = result.solver.termination_condition  # why Gurobi stopped
            if cond == TerminationCondition.maxTimeLimit:  # time limit hit
                all_optimal = False
                if result.problem.upper_bound is None or not math.isfinite(result.problem.upper_bound):  # no solution
                    raise RuntimeError(f"path {leaf}: no solution within the time limit")
            elif cond != TerminationCondition.optimal:  # infeasible or error
                raise RuntimeError(f"path {leaf}: sub-problem ended with {cond}")
            c, q = float(value(m.gx_annual_cost)), float(value(m.gx_annual_h2eq_kg))  # path's cost and output
            cost += p * c  # add p x cost
            output += p * q  # add p x output
            per_path.append({"path": leaf, "probability": p, "annual_cost_eur": c,  # record the path
                             "annual_h2eq_kg": q, "lcoh_eur_per_kg_h2eq": c / q,
                             "wind_mw": float(value(m.capacity_number_turbines)) * cfg["wind"]["turbine_rating_mw"],
                             "solar_mw": float(value(m.capacity_solar)),
                             "nh3_trains": float(value(m.gx_trains)) if hasattr(m, "gx_trains") else None})
        ratio = cost / output  # wait-and-see LCOH = expected cost / expected output
        history.append({"iteration": iteration, "lambda_eur_per_kg": multiplier,  # record the iteration
                        "expected_cost_eur": cost, "expected_h2eq_kg": output,
                        "ratio_eur_per_kg": ratio, "change_eur_per_kg": abs(ratio - multiplier),
                        "all_optimal": all_optimal})
        print(f"  [WS iter {iteration}] {ratio:.5f} EUR/kg (change {abs(ratio - multiplier):.3g})", flush=True)
        if abs(ratio - multiplier) <= settings["tolerance_eur_per_kg"]:  # converged
            history[-1]["converged"] = True
            return history, per_path
        multiplier = ratio  # next guess
    history[-1]["converged"] = False  # iteration limit reached
    return history, per_path


def run_evpi(site: Site, cfg: Config) -> dict:  # EVPI for one site; writes report.json
    folder = evpi_folder(cfg, site.site_id)  # results folder
    folder.mkdir(parents=True, exist_ok=True)
    started = time.time()  # start the clock
    report = {**site.as_dict(), "mode": cfg.mode_label().replace("STOCH", "EVPI"),  # site details and run name
              "model_version": cfg.model_version}
    try:
        stoch_report = site_folder(cfg, site.site_id) / "report.json"  # the stochastic run's report
        stoch = json.loads(stoch_report.read_text(encoding="utf-8"))  # read it
        if stoch.get("status") != "solved" or stoch.get("model_version") != cfg.model_version:  # must exist and be current
            raise RuntimeError("no solved stochastic report of the current model version")
        rp = float(stoch["lcoh_eur_per_kg_h2eq"])  # RP = stochastic LCOH
        history, per_path = wait_and_see(site, cfg, rp)  # solve WS
        pd.DataFrame(history).to_csv(folder / "ws_history.csv", index=False)  # save iterations
        pd.DataFrame(per_path).to_csv(folder / "ws_paths.csv", index=False)  # save per-path results
        ws = history[-1]["ratio_eur_per_kg"]  # WS = wait-and-see LCOH
        report.update({
            "status": "solved",
            "stochastic_lcoh_eur_per_kg_h2eq": rp,
            "wait_and_see_lcoh_eur_per_kg_h2eq": ws,
            "evpi_eur_per_kg_h2eq": rp - ws,  # EVPI = RP - WS
            "evpi_percent": 100 * (rp - ws) / rp,  # as a % of RP
            "converged": bool(history[-1].get("converged")),
            "proven_optimal": bool(history[-1].get("converged")) and all(h["all_optimal"] for h in history),
            "iterations": len(history),
            "path_lcoh_min": min(p["lcoh_eur_per_kg_h2eq"] for p in per_path),  # cheapest path
            "path_lcoh_max": max(p["lcoh_eur_per_kg_h2eq"] for p in per_path),  # dearest path
        })
    except Exception as error:  # one bad site must not stop a campaign
        report.update({"status": "failed", "error": f"{type(error).__name__}: {error}"})
    report["total_seconds"] = time.time() - started  # run time
    (folder / "report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")  # save
    return report
