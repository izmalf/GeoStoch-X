"""Dinkelbach solution of one site, solution checks and the site report."""
from __future__ import annotations  # allows newer type-hint syntax

import json  # write report.json
import math  # isfinite
import time  # measure run time
from pathlib import Path  # file-path handling

import pandas as pd  # tables and CSV files
from pyomo.environ import Constraint, SolverFactory, value  # constraint type, solver interface, read a number
from pyomo.opt import TerminationCondition  # why the solver stopped (optimal, time limit, ...)

from .config import Config, GJ_PER_MWH, H2_LHV_GJ_PER_T  # settings object and unit constants
from .model import (  # pieces of the model used for checks and reporting
    COST_COMPONENTS, ELECTROLYSER, VECTOR, _nh3_to_tank_tph, _vector_time, _weight,
    build_model, electrolyser_bound_mw, in_loading_window,
)
from .sites import Site  # site record

TOL = 1e-5  # tolerance for the physical checks (rounding in the solver)


def run_key(site_id: str, cfg: Config) -> str:  # the run's unique name
    return f"GX_{site_id}_{cfg.mode_label()}_seed{cfg['tree']['random_seed']}"  # e.g. GX_84cf157..._STOCH3x3repmean_seed42


def site_folder(cfg: Config, site_id: str) -> Path:  # where the run's results go
    return cfg.path("results_dir") / "sites" / run_key(site_id, cfg)  # results/sites/<run name>


def dinkelbach(m, cfg: Config, log_dir: Path | None = None) -> list[dict]:
    """Minimise annual cost / annual output.

    Each iteration solves min cost - lambda * output and then sets lambda to the
    cost/output ratio of that solution. The ratio falls monotonically and has
    converged when it stops changing.

    A sub-problem that reaches the solver time limit contributes the best
    solution it found, and the whole site stops after max_seconds_per_site.
    The last history row says whether the iteration converged; the result is
    proven optimal only if it did and its last sub-problem was solved to
    optimality.
    """
    # Why this works: LCOH = cost / output is a ratio, which a MILP solver cannot minimise
    # directly. For a guess lambda, min (cost - lambda x output) is below 0 if some design has
    # LCOH < lambda, and exactly 0 when lambda is the lowest LCOH. So: solve, set lambda to the
    # LCOH of that solution, and repeat until lambda stops changing.
    settings = cfg["dinkelbach"]  # Dinkelbach settings (start 10 EUR/kg, tolerance 0.001, 30 iterations, 4 h)
    solver = SolverFactory(cfg["solver"]["name"])  # Gurobi
    if not solver.available(exception_flag=False):  # Gurobi licence or install missing
        raise RuntimeError(f"Solver '{cfg['solver']['name']}' is not available")
    solver.options.update(cfg["solver"].get("options") or {})  # Gurobi options from the config (MIPGap etc.)
    multiplier = float(settings["lambda_initial_eur_per_kg"])  # first LCOH guess, lambda
    history = []  # one row per iteration
    started = time.time()  # start the clock
    sub_limit = solver.options.get("TimeLimit", float("inf"))  # time limit per sub-problem (1800 s)
    for iteration in range(1, settings["max_iterations"] + 1):  # iteration 1, 2, ...
        remaining = settings["max_seconds_per_site"] - (time.time() - started)  # time left in the site budget
        if history and remaining <= 0:  # budget used up (after at least one solution)
            print("  site time budget used up: reporting the best design found")
            return history  # stop and report the last design
        solver.options["TimeLimit"] = max(1.0, min(sub_limit, remaining))  # this solve may use at most the time left
        m.gx_lambda.set_value(multiplier)  # put the current guess into the objective
        kwargs = {"tee": bool(cfg["solver"].get("tee"))}  # whether to print Gurobi's log on screen
        if log_dir is not None:  # save Gurobi's log for each iteration
            log = str(log_dir / f"dinkelbach_{iteration:02d}.log")
            if "direct" in cfg["solver"]["name"] or "persistent" in cfg["solver"]["name"]:  # in-process Gurobi
                solver.options["LogFile"] = log    # in-process interfaces ignore logfile=
            else:
                kwargs["logfile"] = log
        if iteration > 1 and solver.warm_start_capable():  # from the second iteration
            kwargs["warmstart"] = True  # start Gurobi from the previous design (faster)
        result = solver.solve(m, **kwargs)  # solve min cost - lambda x output
        condition = result.solver.termination_condition  # why Gurobi stopped
        if condition == TerminationCondition.maxTimeLimit:  # hit the time limit
            incumbent = result.problem.upper_bound  # best solution found so far
            if incumbent is None or not math.isfinite(incumbent):  # none found at all
                raise RuntimeError(
                    f"Sub-problem {iteration} found no solution within the time limit")
        elif condition != TerminationCondition.optimal:  # infeasible, unbounded, error ...
            raise RuntimeError(f"Sub-problem {iteration} ended with: {condition}")
        cost = float(value(m.gx_annual_cost))  # annual cost of the solution, EUR
        output = float(value(m.gx_annual_h2eq_kg))  # annual output, kg H2-eq
        ratio = cost / output  # its LCOH
        history.append({  # record the iteration
            "iteration": iteration, "lambda_eur_per_kg": multiplier,
            "annual_cost_eur": cost, "annual_h2eq_kg": output,
            "ratio_eur_per_kg": ratio, "change_eur_per_kg": abs(ratio - multiplier),
            "solver_status": str(condition), "converged": False,
        })
        print(f"  [iter {iteration}] {ratio:.5f} EUR/kg H2-eq "  # progress line in the log
              f"(change {abs(ratio - multiplier):.3g}, {condition})")
        if abs(ratio - multiplier) <= settings["tolerance_eur_per_kg"]:  # LCOH changed by <= 0.001 EUR/kg
            history[-1]["converged"] = True  # converged: this is the minimum LCOH
            return history
        multiplier = ratio  # next guess = this solution's LCOH
    raise RuntimeError("Dinkelbach iteration limit reached without convergence")  # 30 iterations without converging


def check_solution(m, site: Site, cfg: Config) -> dict:
    """Physical checks on the solved model. Raises if any fails."""
    mapping = _vector_time(m)  # hour -> NH3-train decision
    points = list(m.full_set)  # all operating points
    produced = sum(float(value(_weight(m, p) * _nh3_to_tank_tph(m, p, mapping))) * p[2]  # expected NH3 into the tank
                   for p in points)
    withdrawn = sum(float(value(_weight(m, p) * m.gx_withdrawal_tph[p])) * p[2] for p in points)  # expected NH3 loaded
    outside = max((float(value(m.gx_withdrawal_tph[p])) for p in points  # largest loading outside the ship window
                   if not in_loading_window(p[1], cfg)), default=0.0)
    peak_withdrawal = max(float(value(m.gx_withdrawal_tph[p])) for p in points)  # fastest loading, t/h
    peak_inventory = max(float(value(m.gx_nh3_t[p])) for p in points)  # fullest tank level, t
    peak_sent_mw = max(float(value(m.gx_sent_gjh[p])) for p in points) / GJ_PER_MWH  # biggest line flow, MW
    line_capacity_mw = (cfg["transmission"]["circuit_capacity_mw"]  # line capacity = 4000 MW x circuits
                        * round(float(value(m.gx_line_circuits))))
    berths = round(float(value(m.gx_berths)))  # berths built
    calls = {}  # tonnes loaded per ship call
    for p in points:  # cargo of each ship call on each scenario path
        if in_loading_window(p[1], cfg):  # a loading hour
            key = (p[0], p[1] // cfg["ship_loading"]["call_interval_h"])  # (node, week number) identifies the call
            calls[key] = calls.get(key, 0.0) + float(value(m.gx_withdrawal_tph[p])) * p[2]  # add this hour's tonnes
    peak_call_t = max(calls.values(), default=0.0)  # biggest cargo
    peak_compression_mw = max(float(value(m.energy_compression[p])) for p in points) / GJ_PER_MWH  # compressor peak power
    trains = float(value(m.gx_trains))  # trains built (should be a whole number)
    checks = {  # each check is True if it passes
        "all_product_shipped": abs(produced - withdrawn) <= 1e-6 * max(1.0, produced),  # made = shipped
        "no_loading_outside_ship_calls": outside <= TOL,  # no loading without a ship
        "loading_rate_respected": peak_withdrawal <= float(value(m.gx_loading_tph)) + TOL,  # within berth rate
        "tank_respected": peak_inventory <= float(value(m.gx_tank_t)) + TOL,  # within tank size
        "line_respected": peak_sent_mw <= line_capacity_mw + TOL,  # within line capacity
        "cargo_per_call_respected": peak_call_t <= berths * cfg["ship_loading"]["cargo_t"] + 1e-3,  # within ship size
        "wind_ceiling_respected": float(value(m.gx_wind_mw)) <= site.wind_max_mw + TOL,  # within Geo-X wind ceiling
        "solar_ceiling_respected": float(value(m.capacity_solar)) <= site.solar_max_mw + TOL,  # within solar ceiling
        "train_count_integer": abs(trains - round(trains)) <= TOL,  # whole trains
        "cost_components_sum_to_total": abs(  # cost items add up to the total
            sum(float(value(getattr(m, f"gx_cost_{c}"))) for c in COST_COMPONENTS)
            - float(value(m.gx_annual_cost))) <= 1e-6 * float(value(m.gx_annual_cost)),
    }
    worst = 0.0  # largest violation of any active constraint
    for c in m.component_data_objects(Constraint, active=True):  # every active constraint
        body = value(c.body)  # its value at the solution
        if c.has_lb():  # has a lower bound
            worst = max(worst, value(c.lower) - body)  # how far below it
        if c.has_ub():  # has an upper bound
            worst = max(worst, body - value(c.upper))  # how far above it
    checks["constraints_satisfied"] = worst <= 1e-4  # all within 0.0001
    failed = [name for name, ok in checks.items() if not ok]  # failed checks
    if failed:  # any failure stops the site (reported as failed)
        raise RuntimeError(f"Solution checks failed: {failed}")
    return {"checks": checks, "max_constraint_violation": worst,  # check results and peaks, added to the report
            "peak_withdrawal_tph": peak_withdrawal, "peak_nh3_inventory_t": peak_inventory,
            "peak_line_flow_mw": peak_sent_mw, "peak_cargo_per_call_t": peak_call_t,
            "compressor_power_mw": peak_compression_mw}


def build_report(m, site: Site, cfg: Config, history: list[dict], extra: dict) -> dict:  # contents of report.json
    output = float(value(m.gx_annual_h2eq_kg))  # annual kg H2-eq shipped
    cost = float(value(m.gx_annual_cost))  # annual cost, EUR
    points = list(m.full_set)  # all operating points
    hours = sum(float(value(_weight(m, p))) * p[2] for p in points)  # expected hours = horizon length (check)
    available = sum(float(value(_weight(m, p) * m.gx_available_gjh[p])) * p[2] for p in points)  # expected generation
    curtailed = sum(float(value(_weight(m, p) * m.energy_curtailed[p])) * p[2] for p in points)  # expected curtailment
    electrolyser_mw = float(value(m.gx_electrolyser_mw))  # electrolyser size
    electrolyser_mwh = float(value(m.gx_annual_electrolyser_mwh))  # its annual electricity use
    breakdown = {c: float(value(getattr(m, f"gx_cost_{c}"))) for c in COST_COMPONENTS}  # cost of each item, EUR/yr
    report = {
        **site.as_dict(),  # site details
        "status": "solved",
        "mode": cfg.mode_label(),  # run name
        "model_version": cfg.model_version,
        "n_scenarios": len(m.scenario),  # e.g. 27
        "horizon_h": int(round(hours)),  # e.g. 672
        "random_seed": cfg["tree"]["random_seed"],
        "currency": "EUR", "cost_year": 2023,
        "lcoh_eur_per_kg_h2eq": cost / output,  # THE RESULT: cost per kg of hydrogen (as NH3) loaded onto ships
        "cost_eur_per_t_nh3": cost / float(value(m.gx_annual_nh3_t)),  # the same per tonne of NH3
        "annual_cost_eur": cost,
        "annual_h2eq_kg": output,
        "annual_nh3_loaded_t": float(value(m.gx_annual_nh3_t)),
        "wind_mw": float(value(m.gx_wind_mw)),  # design sizes:
        "solar_mw": float(value(m.capacity_solar)),
        # line size = peak flow; capacity = circuits x circuit rating
        "line_mw": extra["peak_line_flow_mw"],
        "line_circuits": int(round(float(value(m.gx_line_circuits)))),
        "line_capacity_mw": cfg["transmission"]["circuit_capacity_mw"]
        * int(round(float(value(m.gx_line_circuits)))),
        "electrolyser_mw": electrolyser_mw,
        "electrolyser_bound_mw": electrolyser_bound_mw(site, cfg),
        "electrolyser_full_load_hours": electrolyser_mwh / electrolyser_mw if electrolyser_mw else 0.0,  # MWh / MW
        "fuel_cell_mw": float(value(m.gx_fuel_cell_mw)),
        "h2_storage_t": float(value(m.capacity_gH2_storage)) / H2_LHV_GJ_PER_T,  # GJ / 120 = tonnes H2
        "compressor_t_h2_per_h": float(value(m.compressor_throughput)),
        "nh3_trains": int(round(float(value(m.gx_trains)))),
        "nh3_tank_t": float(value(m.gx_tank_t)),
        "berths": int(round(float(value(m.gx_berths)))),
        "loading_rate_tph": float(value(m.gx_loading_tph)),
        "curtailed_fraction": curtailed / available if available else 0.0,  # share of generation thrown away
        "dinkelbach_iterations": len(history),
        "week_tree": (m.gx_week_tree.as_dict() if m.gx_week_tree is not None  # which weeks were used
                      else {"sampling": "random"}),
        "dinkelbach_converged": history[-1]["converged"],
        "proven_optimal": (history[-1]["converged"] and history[-1]["solver_status"]  # converged and last solve optimal
                           == str(TerminationCondition.optimal)),
        "cost_breakdown_eur_per_year": breakdown,  # each item, EUR/yr
        "cost_breakdown_eur_per_kg_h2eq": {c: v / output for c, v in breakdown.items()},  # each item, EUR/kg
        **extra,  # check results, peaks and run times
    }
    return report


def dispatch_table(m) -> pd.DataFrame:  # hour-by-hour operation of every node (optional output)
    mapping = _vector_time(m)  # hour -> train decision
    rows = []
    for p in m.full_set:  # each operating point
        s, t, d = p
        rows.append({
            "scenario": s, "time_h": t, "probability": float(value(_weight(m, p))),  # node, hour, probability
            "available_mw": float(value(m.gx_available_gjh[p])) / GJ_PER_MWH,  # generated
            "sent_mw": float(value(m.gx_sent_gjh[p])) / GJ_PER_MWH,  # sent down the line
            "curtailed_mw": float(value(m.energy_curtailed[p])) / GJ_PER_MWH,  # thrown away
            "electrolyser_mw": float(value(m.energy_electrolysers[s, t, d, ELECTROLYSER])) / GJ_PER_MWH,
            "fuel_cell_mw": float(value(m.energy_HFC[p])) / GJ_PER_MWH,
            "h2_buffer_t": float(value(m.gh2_storage[p])) / H2_LHV_GJ_PER_T,
            "active_trains": float(value(m.number_active_trains[(*mapping[p], VECTOR)])),
            "nh3_to_tank_tph": float(value(_nh3_to_tank_tph(m, p, mapping))),
            "nh3_tank_t": float(value(m.gx_nh3_t[p])),
            "nh3_loaded_tph": float(value(m.gx_withdrawal_tph[p])),
        })
    return pd.DataFrame(rows).sort_values(["time_h", "scenario"])  # sorted by hour


def run_site(site: Site, cfg: Config, build_only: bool = False,
             save_dispatch: bool = False) -> dict:
    """Build, solve, check and report one site. Always writes report.json."""
    folder = site_folder(cfg, site.site_id)  # results folder for this run
    folder.mkdir(parents=True, exist_ok=True)
    report_path = folder / "report.json"
    started = time.time()  # start the clock
    try:
        m = build_model(site, cfg, run_key(site.site_id, cfg))  # build the model (model.py)
        build_seconds = time.time() - started  # time to build
        if build_only:  # --build-only: just check it builds
            report = {**site.as_dict(), "status": "built", "mode": cfg.mode_label(),
                      "model_version": cfg.model_version,
                      "operating_points": len(m.full_set), "n_scenarios": len(m.scenario),
                      "build_seconds": build_seconds}
        else:
            history = dinkelbach(m, cfg, folder)  # solve for the minimum LCOH
            pd.DataFrame(history).to_csv(folder / "dinkelbach_history.csv", index=False)  # save the iterations
            extra = check_solution(m, site, cfg)  # physical checks
            extra.update({"build_seconds": build_seconds,
                          "total_seconds": time.time() - started})
            report = build_report(m, site, cfg, history, extra)  # assemble the report
            if save_dispatch:  # --dispatch: also save the hourly operation
                dispatch_table(m).to_csv(folder / "dispatch.csv", index=False)
    except Exception as error:  # one bad site must not stop a campaign
        report = {**site.as_dict(), "status": "failed", "mode": cfg.mode_label(),  # record the failure and why
                  "model_version": cfg.model_version,
                  "error": f"{type(error).__name__}: {error}",
                  "total_seconds": time.time() - started}
    report_path.write_text(json.dumps(report, indent=2), encoding="utf-8")  # write report.json
    return report
