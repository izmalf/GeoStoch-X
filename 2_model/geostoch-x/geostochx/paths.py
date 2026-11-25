"""Deterministic runs on the weather of every scenario path of the tree.

A stochastic run and a plain deterministic run do not see the same weather:
the deterministic run samples its own four weeks, so a stochastic /
deterministic comparison mixes the value of planning for uncertainty with a
difference in weather.

`run_paths` instead solves the deterministic model once on each of the
n_stochastics ** n_stages paths of the tree, every path getting its own design.
This is the "wait-and-see" problem of stochastic programming: the same weather
as the stochastic run, but each design knows its weather in advance. Hence

    stochastic LCOH - wait-and-see LCOH = expected value of perfect information,

the cost of not knowing which weather will come.
"""
from __future__ import annotations  # allows newer type-hint syntax

import copy  # deep copies of the config
import json  # read and write report.json
import shutil  # delete the temporary weather folder
import time  # measure run time

import numpy as np  # arrays of hourly weather
import pandas as pd  # tables and CSV files
from pyomo.environ import value  # read a number from the solved model

from .config import Config  # the settings object
from .model import build_model  # builds the optimisation model
from .sites import SOLAR_SUFFIX, WIND_SUFFIX, Site, weather_files  # site record and weather file names
from .solve import check_solution, dinkelbach, run_key, site_folder  # solver loop and result folders


def path_weather(site: Site, cfg: Config) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Hourly wind and solar of every tree path, shape (paths, horizon), and
    the probability of each path.

    Uses the same weeks as the stochastic model (representative weeks, or
    PyStochOpt with the same seed), so path p is exactly the weather that
    scenario p of the stochastic model sees.
    """
    from PyStochOpt import StochasticGrid  # the original StochasticModel tree builder
    from .weeks import build_week_tree, node_start, path_probability, uses_representative_weeks  # clustered-tree code

    tree = cfg["tree"]  # tree settings
    stages, branches, hours = tree["n_stages"], tree["n_stochastics"], tree["stage_duration_h"]  # 3, 3, 168
    n_paths = branches ** stages  # 27 paths
    horizon = (stages + 1) * hours  # 672 hours per path
    if uses_representative_weeks(cfg):  # clustered tree
        weeks = build_week_tree(site, cfg)  # the chosen weeks
        wind = np.empty((n_paths, horizon))  # empty table: one row per path, one column per hour
        solar = np.empty((n_paths, horizon))
        for p in range(n_paths):  # each path
            for t in range(horizon):  # each hour
                stage, hour = divmod(t, hours)  # which stage (week) and which hour inside it
                node = p // branches ** (stages - stage)  # tree node of path p at this stage (paths sharing it share the week)
                start = node_start(weeks, node, stage, branches)  # first hour of that node's week in the year
                wind[p, t] = weeks.wind[start + hour]  # copy the hour's wind
                solar[p, t] = weeks.solar[start + hour]  # and solar
        probability = np.array([path_probability(weeks, p, stages, branches)  # probability of each path
                                for p in range(n_paths)])
        return wind, solar, probability
    out = []  # random sampling: rebuild PyStochOpt's draw, file by file
    for path in weather_files(cfg, site.site_id):  # wind file, then solar file
        grid = StochasticGrid(stages, branches, hours, tree["random_seed"])  # same tree and seed as the stochastic run
        samples = grid.add_dataset(path.name, str(path.parent), cluster=False)  # value at each node (node, hour, 1)
        series = np.empty((n_paths, horizon))  # one row per path
        for p in range(n_paths):  # each path
            for t in range(horizon):  # each hour
                node = p // branches ** (stages - t // hours)  # tree node of path p at this hour's stage
                series[p, t] = samples[(node, t, 1)]  # its value
        out.append(series)
    return out[0], out[1], np.full(n_paths, 1.0 / n_paths)  # wind, solar, equal probabilities (1/27)


def _write_profile(path, values) -> None:
    """Weather file that PyStochOpt reads back unchanged in a deterministic run.

    PyStochOpt skips the first data row and draws a start hour in
    [0, rows - horizon); one padding row at each end makes that start 0.
    """
    padded = np.concatenate(([values[0]], values, [values[-1]]))  # one extra row at each end
    pd.DataFrame({"time": range(len(padded)), "value": padded}).to_csv(path, index=False)  # same layout as the real files


def run_paths(site: Site, cfg: Config) -> dict:
    """Solve the deterministic model on every tree path; write paths.csv and report.json."""
    tree = cfg["tree"]  # tree settings
    if tree["n_stochastics"] == 1:  # needs a tree with branches
        raise ValueError("Wait-and-see runs need a stochastic tree (n_stochastics > 1)")
    stochastic_key = run_key(site.site_id, cfg)  # name of the matching stochastic run
    folder = site_folder(cfg, site.site_id).with_name(  # results folder: same name with WS instead of STOCH
        stochastic_key.replace("_STOCH", "_WS"))
    folder.mkdir(parents=True, exist_ok=True)  # create it
    started = time.time()  # start the clock
    wind, solar, probability = path_weather(site, cfg)  # weather of all 27 paths
    rows = []  # one result row per path
    for p in range(len(wind)):  # each path
        weather_dir = folder / "weather_tmp"  # temporary folder for this path's weather files
        weather_dir.mkdir(exist_ok=True)
        _write_profile(weather_dir / f"{site.site_id}{WIND_SUFFIX}", wind[p])  # this path's wind as a file
        _write_profile(weather_dir / f"{site.site_id}{SOLAR_SUFFIX}", solar[p])  # and solar
        det = copy.deepcopy(cfg)  # a copy of the config ...
        det["tree"] = {**tree, "n_stochastics": 1}  # ... made deterministic (one path)
        det["paths"] = {**cfg["paths"], "weather_dir": str(weather_dir.resolve()),  # reading the temporary files
                        "weather_dir_fixed": True}  # (do not add a year folder)
        row = {"path": p, "probability": float(probability[p]),  # path number and probability
               "mean_wind_gjh_per_turbine": float(wind[p].mean()),  # its mean wind
               "mean_solar_kw_per_mw": float(solar[p].mean())}  # and mean solar
        try:  # solve this path
            m = build_model(site, det, f"{stochastic_key}_WS{p:03d}")  # deterministic model on this path's weather
            # The rebuilt weather must be the path's weather, hour for hour.
            rebuilt = np.array([value(m.turbine_power[0, t, 1]) for t in range(wind.shape[1])])  # wind the model read
            if not np.allclose(rebuilt, wind[p]):  # must equal the path's wind
                raise RuntimeError("Rebuilt weather differs from the tree path")
            history = dinkelbach(m, det)  # solve for the minimum LCOH
            check_solution(m, site, det)  # check balances and limits hold
            cost, output = float(value(m.gx_annual_cost)), float(value(m.gx_annual_h2eq_kg))  # annual cost and output
            row.update({  # record the result
                "status": "solved", "lcoh_eur_per_kg_h2eq": cost / output,  # LCOH of this path's own design
                "annual_cost_eur": cost, "annual_h2eq_kg": output,
                "wind_mw": float(value(m.gx_wind_mw)), "solar_mw": float(value(m.capacity_solar)),  # design sizes
                "electrolyser_mw": float(value(m.gx_electrolyser_mw)),
                "fuel_cell_mw": float(value(m.gx_fuel_cell_mw)),
                "h2_storage_t": float(value(m.capacity_gH2_storage)) / 120.0,  # GJ / 120 GJ/t = tonnes
                "nh3_trains": int(round(float(value(m.gx_trains)))),
                "nh3_tank_t": float(value(m.gx_tank_t)),
                "proven_optimal": history[-1]["converged"]  # Dinkelbach converged ...
                and history[-1]["solver_status"] == "optimal",  # ... and Gurobi proved the last step optimal
            })
        except Exception as error:  # one infeasible path must not stop the others
            row.update({"status": "failed", "error": f"{type(error).__name__}: {error}"})  # record the failure
        finally:  # always
            shutil.rmtree(weather_dir, ignore_errors=True)  # delete the temporary weather files
        rows.append(row)  # keep the row
        print(f"  [path {p + 1}/{len(wind)}] {row.get('lcoh_eur_per_kg_h2eq', float('nan')):.4f} "  # progress line
              f"EUR/kg H2-eq ({row['status']})", flush=True)

    table = pd.DataFrame(rows)  # all paths as a table
    table.to_csv(folder / "paths.csv", index=False)  # saved
    solved = table[table["status"] == "solved"]  # the solved paths
    report = {**site.as_dict(), "mode": cfg.mode_label().replace("STOCH", "WS"),  # site details and run name
              "random_seed": tree["random_seed"], "n_paths": len(table),
              "n_solved": len(solved), "total_seconds": time.time() - started}
    if len(solved) == len(table):  # every path solved
        report.update({
            "status": "solved",
            # expected cost over expected output, the ratio the stochastic
            # objective minimises
            "lcoh_eur_per_kg_h2eq": ((solved["probability"] * solved["annual_cost_eur"]).sum()  # sum of p x cost
                                     / (solved["probability"] * solved["annual_h2eq_kg"]).sum()),  # / sum of p x output
            "path_lcoh_min": solved["lcoh_eur_per_kg_h2eq"].min(),  # cheapest path
            "path_lcoh_max": solved["lcoh_eur_per_kg_h2eq"].max(),  # dearest path
            "all_paths_proven_optimal": bool(solved["proven_optimal"].all()),
        })
        stochastic = site_folder(cfg, site.site_id) / "report.json"  # the stochastic run's report
        if stochastic.exists():  # if it has been run
            s = json.loads(stochastic.read_text(encoding="utf-8"))  # read it
            if s.get("status") == "solved":
                report["stochastic_lcoh_eur_per_kg_h2eq"] = s["lcoh_eur_per_kg_h2eq"]  # its LCOH
                report["evpi_eur_per_kg_h2eq"] = (s["lcoh_eur_per_kg_h2eq"]  # EVPI = stochastic LCOH
                                                  - report["lcoh_eur_per_kg_h2eq"])  # - wait-and-see LCOH
    else:  # some path failed
        report["status"] = "failed"
    (folder / "report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")  # save the report
    return report
