"""Value of the stochastic solution (VSS).

The deterministic design is built from one weather sequence known in advance
(by default the full-year run, DET52x168h). VSS asks what that design costs
when it meets the uncertain weather of the stochastic tree:

1. take every design variable of the deterministic run (capacities, NH3
   trains, tank, loading rate, line) from its report;
2. fix them in the stochastic model, so only the hourly operation is free;
3. minimise cost / output over the tree with the same Dinkelbach loop.

    VSS = LCOH of the deterministic design on the tree - stochastic LCOH  (>= 0)

The stochastic design is the best design for the tree, so VSS is non-negative
up to the solver tolerances. If the fixed design cannot operate in some
scenario (typically the worst week: the trains must keep running and the fuel
cell or buffer is too small), the result is "infeasible": the deterministic
design does not survive the tree's weather, and VSS is unbounded.
"""
from __future__ import annotations  # allows newer type-hint syntax

import json  # read and write report.json
import time  # measure run time

import pandas as pd  # tables and CSV files

from .config import Config, GJ_PER_MWH, H2_LHV_GJ_PER_T, load_config  # settings and unit constants
from .model import ELECTROLYSER, build_model  # builds the optimisation model
from .sites import Site  # site record
from .solve import build_report, check_solution, dinkelbach, run_key, run_site, site_folder  # solve helpers


def design_from_report(report: dict, cfg: Config) -> dict:
    """Design variable values, in model units, from a site report."""
    design = {  # model variable name -> value, converted back to the model's units
        "capacity_number_turbines": report["wind_mw"] / cfg["wind"]["turbine_rating_mw"],  # MW / 4 = turbines
        "capacity_solar": report["solar_mw"],  # MW
        "capacity_electrolysers": report["electrolyser_mw"] * GJ_PER_MWH,  # MW x 3.6 = GJ/h
        "capacity_gH2_storage": report["h2_storage_t"] * H2_LHV_GJ_PER_T,  # t x 120 = GJ
        "compressor_throughput": report["compressor_t_h2_per_h"],  # t H2/h
        "gx_trains": report["nh3_trains"],  # number of trains
        "gx_tank_t": report["nh3_tank_t"],  # t NH3
        "gx_berths": report["berths"],  # number of berths
        "gx_line_circuits": report["line_circuits"],  # number of circuits
    }
    if cfg["fuel_cell"]["enabled"]:  # fuel cell in the model
        design["capacity_HFC"] = report["fuel_cell_mw"] * GJ_PER_MWH  # MW x 3.6 = GJ/h
    return design


def fix_design(m, design: dict) -> None:  # fix every design variable, leaving only the hourly operation free
    for name, val in design.items():  # each design variable
        var = getattr(m, name)  # the model variable
        var = var[ELECTROLYSER] if name == "capacity_electrolysers" else var  # the electrolyser is indexed by type
        if var.is_indexed():  # must be a single value
            raise RuntimeError(f"Design variable {name} is indexed")
        # the deterministic optimum may sit a hair outside a bound after rounding
        lo, hi = var.lb, var.ub  # its bounds
        val = float(val)
        if lo is not None:
            val = max(val, lo)  # not below the lower bound
        if hi is not None:
            val = min(val, hi)  # not above the upper bound
        var.fix(round(val) if var.is_integer() else val)  # fix it (rounded if it is an integer variable)


def _solved_report(site: Site, cfg: Config) -> dict:
    """Report of a run, solving it first if it is missing."""
    path = site_folder(cfg, site.site_id) / "report.json"  # where the report should be
    report = json.loads(path.read_text(encoding="utf-8")) if path.exists() else None  # read it if present
    if (not report or report.get("status") != "solved"  # missing, failed,
            or report.get("model_version") != cfg.model_version):  # or from an older model version
        print(f"  solving {cfg.mode_label()} first")
        report = run_site(site, cfg)  # solve it now
    if report.get("status") != "solved":  # still not solved
        raise RuntimeError(f"{cfg.mode_label()} run failed: {report.get('error')}")
    return report


def vss_folder(cfg: Config, site_id: str):  # results folder: the stochastic name with VSS instead of STOCH
    key = run_key(site_id, cfg)
    return site_folder(cfg, site_id).with_name(key.replace("_STOCH", "_VSS"))


def run_vss(site: Site, cfg: Config, reference: str = "fullyear") -> dict:
    """Evaluate a deterministic design on the stochastic tree; write report.json."""
    if cfg["tree"]["n_stochastics"] == 1:  # needs a tree with branches
        raise ValueError("VSS needs a stochastic tree (n_stochastics > 1)")
    if reference != "fullyear":  # only the full-year design is implemented
        raise ValueError("Only the full-year deterministic design is supported")
    det_cfg = load_config(full_year=True, weather_year=cfg.weather_year)  # config of the full-year run, same weather year
    det_cfg["tree"] = {**det_cfg["tree"],
                       "week_representative": cfg["tree"].get("week_representative")}  # same tree setting (affects the name)
    det_cfg["solver"] = cfg["solver"]  # same solver settings
    for key in [k for k in cfg if k not in det_cfg or k == "run_tag"]:  # extra keys such as the run tag
        det_cfg[key] = cfg[key]          # --tag / --set runs compare like with like
    for section in ("financial", "wind", "solar", "electrolyser", "h2_storage", "compressor",  # same costs and
                    "fuel_cell", "nh3_synthesis", "nh3_storage", "ship_loading",  # technical data
                    "port_terminal", "transmission", "water"):
        det_cfg[section] = cfg[section]
    stoch_key = run_key(site.site_id, cfg)  # stochastic run name
    folder = vss_folder(cfg, site.site_id)  # results folder
    folder.mkdir(parents=True, exist_ok=True)
    started = time.time()  # start the clock
    report = {**site.as_dict(), "mode": cfg.mode_label().replace("STOCH", "VSS"),  # site details and run name
              "model_version": cfg.model_version,
              "reference_design": det_cfg.mode_label()}  # e.g. DET52x168h
    try:
        det = _solved_report(site, det_cfg)  # full-year result (solved now if missing)
        stoch = _solved_report(site, cfg)  # stochastic result (solved now if missing)
        design = design_from_report(det, cfg)  # the full-year design
        m = build_model(site, cfg, f"{stoch_key}_VSS")  # a stochastic model ...
        fix_design(m, design)  # ... with the full-year design fixed
        try:
            history = dinkelbach(m, cfg, folder)  # best operation of that design on the tree
        except RuntimeError as error:  # the design could not operate in some scenario
            if "infeasible" not in str(error).lower():  # a different error: pass it on
                raise
            report.update({"status": "infeasible", "error": str(error),  # record it as infeasible
                           "reference_lcoh_eur_per_kg_h2eq": det["lcoh_eur_per_kg_h2eq"],
                           "stochastic_lcoh_eur_per_kg_h2eq": stoch["lcoh_eur_per_kg_h2eq"]})
        else:  # it operated
            pd.DataFrame(history).to_csv(folder / "dinkelbach_history.csv", index=False)  # save iterations
            fixed = build_report(m, site, cfg, history, check_solution(m, site, cfg))  # check and report it
            report.update({
                "status": "solved",
                # deterministic design, operated on the tree's weather
                "lcoh_eur_per_kg_h2eq": fixed["lcoh_eur_per_kg_h2eq"],
                "annual_h2eq_kg": fixed["annual_h2eq_kg"],
                "curtailed_fraction": fixed["curtailed_fraction"],
                "proven_optimal": fixed["proven_optimal"],
                "reference_lcoh_eur_per_kg_h2eq": det["lcoh_eur_per_kg_h2eq"],  # full-year LCOH (its own weather)
                "stochastic_lcoh_eur_per_kg_h2eq": stoch["lcoh_eur_per_kg_h2eq"],  # stochastic LCOH
                "vss_eur_per_kg_h2eq": fixed["lcoh_eur_per_kg_h2eq"]  # VSS = fixed-design LCOH on the tree
                - stoch["lcoh_eur_per_kg_h2eq"],  # - stochastic LCOH
                "vss_percent": 100 * (fixed["lcoh_eur_per_kg_h2eq"]  # as a % of the stochastic LCOH
                                      / stoch["lcoh_eur_per_kg_h2eq"] - 1),
            })
        report["design"] = {k: float(v) for k, v in design.items()}  # the fixed design
        report["stochastic_design"] = design_from_report(stoch, cfg)  # the stochastic design, for comparison
    except Exception as error:  # one bad site must not stop a campaign
        report.update({"status": "failed", "error": f"{type(error).__name__}: {error}"})
    report["total_seconds"] = time.time() - started  # run time
    (folder / "report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")  # save
    return report
