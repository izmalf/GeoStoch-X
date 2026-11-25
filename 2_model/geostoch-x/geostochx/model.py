"""The GeoStoch-X export-hub model for one hexagon.

StochasticModel (h2_plan) supplies the scenario tree, the sampled weather and the
plant physics: electrolysis, compression, gaseous-H2 buffer and NH3 trains.
This module then changes that instance so that it describes one export hub:

    wind / solar at the hexagon  (Geo-X capacity ceilings and weather)
      -> transmission line to the nearest port
      -> electrolysis -> compression -> H2 buffer -> NH3 synthesis
      -> NH3 tank -> ship loading
    (a fuel cell can turn buffered H2 back into power for the NH3 trains)

All costs are annual EUR; the objective is cost per kg of hydrogen (as NH3)
loaded onto ships, minimised with Dinkelbach's algorithm (see solve.py).
Every expression is weighted over the scenario tree, so the same code serves a
deterministic run (n_stochastics = 1) and a stochastic one.
"""
# ---------------------------------------------------------------------------
# HOW TO READ THIS FILE
# Units used throughout (inherited from h2_plan):
#   energy flows are in GJ per hour (GJ/h); 1 MW = 3.6 GJ/h (GJ_PER_MWH)
#   hydrogen energy uses the lower heating value, 120 GJ per tonne
#   NH3 energy uses 18.8 GJ per tonne (h2_plan vector_calorific_value)
#   NH3 flows are in tonnes per hour (t/h), tank levels in tonnes
#   costs are EUR per year; output is kg of hydrogen-equivalent per year
# Index sets (built by h2_plan from the scenario tree, see h2_plan/opt/vars/param.py):
#   p = (s, t, d) is one "operating point": a node of the tree at hour t.
#     s = the node's number within its stage (0 at the root week, 0-2 in stage 1,
#         0-8 in stage 2, 0-26 in stage 3 for a 3 x 3 tree; see weeks.py),
#     t = hour of the horizon (0 .. horizon-1), d = length of the step in hours
#     (always 1 here: hourly, unclustered). m.full_set holds every p.
#   m.continuity_set pairs each p with the operating point one hour earlier on
#     the same scenario path: (s, t, d, s0, t0, d0). The very first hour is
#     paired with itself (0, 0, 1, 0, 0, 1).
#   m.vector_set_time pairs each p with the NH3-train decision that covers it
#     (one decision per hour here, because vector_operating_duration = 1).
#   m.vector_continuity_set (12 numbers) = p, the previous p, the train
#     decision now and the train decision one hour earlier.
#   m.scenario = the leaf scenarios (27 for a 3 x 3 tree): complete paths
#     from the first hour to the last.
# Names that start with gx_ are added by GeoStoch-X; every other name on the
# model m comes from h2_plan.
# ---------------------------------------------------------------------------
from __future__ import annotations  # lets type hints name classes before they are defined

from copy import deepcopy  # full copy of a nested dict, so h2_plan's defaults are not changed
from pathlib import Path  # file-path handling (used to delete h2_plan's cached pickle)

from pyomo.environ import (  # Pyomo: the modelling library that writes the MILP for Gurobi
    Constraint, Expression, NonNegativeIntegers, NonNegativeReals, Objective,  # model building blocks
    Param, Var, minimize, value,  # parameters, variables, objective sense, and value() to read a number
)

from .config import (  # shared settings and unit constants (geostochx/config.py)
    Config, capital_recovery_factor, GJ_PER_MWH, H2_KG_PER_KG_NH3, H2_LHV_GJ_PER_T, HOURS_PER_YEAR,
)
from .sites import Site, WIND_SUFFIX, weather_files  # one hexagon's data, and where its weather files are

VECTOR = "NH3"  # the energy carrier: hydrogen is exported as ammonia
ELECTROLYSER = "alkaline"  # the one electrolyser type switched on in h2_plan

# Native h2_plan components replaced by the export-hub formulation below.
NATIVE_CONSTRAINTS_OFF = (  # h2_plan constraints that are switched off (deactivated)
    "NPV", "obj_constraint", "obj_constraint_2", "obj_bound",  # h2_plan's own objective (NPV, levelised cost)
    "total_capital_expenditure", "total_operating_expenditure",  # h2_plan's own cost totals (replaced by _add_costs)
    "origin_vector_storage_balance", "origin_vector_storage_balance_contiguity",  # h2_plan's NH3 tank ...
    "origin_vector_storage_limit", "origin_vector_storage_lower_limit",  # ... (replaced by _add_nh3_tank_and_loading)
    "shipping_balance_charging", "shipping_balance_charging_t_0",  # h2_plan's ship fleet (replaced by ship calls)
    "hydrogen_storage_balance", "hydrogen_storage_balance_contiguity",  # H2 buffer balance (replaced by _add_h2_buffer)
    "energy_balance", "active_train_limit", "upper_ramping_limit",  # electricity balance and train rules ...
    "lower_ramping_limit",  # ... (replaced by _add_transmission and _add_train_design)
)
NATIVE_VARIABLES_ZERO = (  # h2_plan variables fixed at 0 because the hub does not use them
    "energy_vector_consumption_flux", "vector_storage_origin",  # NH3 cracking and h2_plan's NH3 tank
    "capacity_vector_storage_origin", "number_ships_start_charging",  # h2_plan's tank size and ships
    "number_ships_charging", "energy_grid", "net_grid", "CAPEX", "OPEX", "Y", "Z",  # grid power and old cost terms
)

FUEL_CELL_VARIABLES = ("capacity_HFC", "energy_HFC_flux", "energy_HFC")  # fuel cell size, H2 burned, power out

COST_COMPONENTS = (  # every annual cost item; the model checks that _add_costs defines exactly these
    "wind", "solar", "transmission", "electrolyser", "stack_replacement",
    "compressor", "h2_storage", "fuel_cell", "nh3_synthesis", "nh3_storage",
    "port", "loading", "variable_om", "water",
)


def core_parameters(cfg: Config) -> dict:
    """h2_plan parameter dictionary for an off-grid wind + solar NH3 plant."""
    from h2_plan.data.default import DefaultParams  # h2_plan's default.json values (imported here, only when needed)

    tree = cfg["tree"]  # the scenario-tree settings from geostoch_x.yaml
    params = deepcopy(DefaultParams().formulation_parameters)  # copy of h2_plan's default parameters
    params.update({  # overwrite the defaults that describe this plant
        "booleans": {  # on/off switches in h2_plan
            "vector_choice": {"NH3": True, "LH2": False},  # make ammonia, not liquid hydrogen
            "electrolysers": {"alkaline": True, "PEM": False, "SOFC": False},  # one electrolyser type only
            "grid_connection": False, "wind": True, "solar": True,  # off-grid; wind and solar both available
            "net_present_value": True, "grid_wheel": False,  # h2_plan objective switch (its objective is off anyway); no grid wheeling
            "geographical_storage": False,  # no salt-cavern H2 storage
        },
        "wheel_period": 24,  # grid wheeling period (unused: wheeling is off)
        "stage_duration": tree["stage_duration_h"],  # hours per tree stage (168 = one week, 336 = two weeks)
        "n_stages": tree["n_stages"],  # number of branching points after the first stage (3)
        "n_stochastics": tree["n_stochastics"],  # branches at each branching point (3; 1 = deterministic)
        "random_seed": tree["random_seed"],  # seed for PyStochOpt's random choice of weeks
        "hydrogen_price": 5,  # h2_plan revenue price (unused: h2_plan's objective is switched off)
        "relaxed_ramping": True,  # h2_plan ramping option (its ramp rules are replaced below)
        "vector_operating_duration": 1,  # NH3 trains can change their output every hour
        "shipping_decision": cfg["ship_loading"]["call_interval_h"],  # hours between ship decisions (168)
    })
    params["efficiencies"]["electrolysers"][ELECTROLYSER] = (  # electrolyser efficiency, as [low, central, high]
        [cfg.electrolyser_efficiency_lhv] * 3  # all three set to the Geo-X value, so whichever h2_plan uses is the same
    )
    params["equipment"]["vector_production"][VECTOR] = cfg["nh3_synthesis"]["max_trains"]  # most NH3 trains allowed (5)
    return params  # the finished parameter dictionary


def build_core_instance(site: Site, cfg: Config, run_key: str):
    """Build the unmodified h2_plan instance on this site's weather."""
    import h2_plan.opt.core as core  # h2_plan module (used to find its cache folder)
    from h2_plan.opt import H2Planning  # h2_plan class that builds the Pyomo model

    import h2_plan.opt.vars.param as h2_param  # h2_plan parameter module (holds WEATHER_OVERRIDE)
    from PyStochOpt import StochasticGrid  # the tree builder used by the original StochasticModel
    from .weeks import build_week_tree, node_weather, uses_representative_weeks  # clustered-tree code (weeks.py)

    wind_file, solar_file = weather_files(cfg, site.site_id)  # this hexagon's hourly wind and solar files
    for path in (wind_file, solar_file):  # check both files exist
        if not path.is_file():  # missing file
            raise FileNotFoundError(f"Missing weather file: {path}")  # stop with a clear message
    week_tree = None  # stays None for random sampling (the original StochasticModel method)
    if uses_representative_weeks(cfg):  # clustered tree (tree.sampling: representative)
        tree = cfg["tree"]  # tree settings
        week_tree = build_week_tree(site, cfg)  # pick the representative weeks and their probabilities (weeks.py)
        grid = StochasticGrid(tree["n_stages"], tree["n_stochastics"],  # the list of tree nodes (s, t, d) ...
                              tree["stage_duration_h"], tree["random_seed"]).get_grid()  # ... in h2_plan's order
        wind, solar = node_weather(week_tree, [tuple(g) for g in grid], tree["n_stochastics"])  # weather for every node
        h2_param.WEATHER_OVERRIDE = {"wind": wind, "solar": solar}  # tell h2_plan to use these weeks, not random ones
    try:  # build the h2_plan model; 'finally' below always clears the override
        planning = H2Planning(  # h2_plan builds sets, parameters, variables and constraints
            core_parameters(cfg), key=run_key,  # parameters above; run_key names this run
            filename=f"{site.site_id}{WIND_SUFFIX}",  # wind file name (h2_plan finds the matching solar file)
            filepath=str(wind_file.parent.resolve()),  # folder holding the weather files
        )
    finally:  # runs even if the build failed
        h2_param.WEATHER_OVERRIDE = None  # so the next site does not reuse this site's weather
    # h2_plan pickles every instance it builds; GeoStoch-X does not use the copy.
    cached = Path(core.__file__).resolve().parent.parent / "tmp" / "pre" / f"{run_key}.pickle"  # where h2_plan saved it
    cached.unlink(missing_ok=True)  # delete it to save disk space
    m = planning.instance  # the Pyomo model built by h2_plan
    m.gx_week_tree = week_tree  # keep the chosen weeks on the model (None for random sampling)
    return m  # unmodified h2_plan model


def build_model(site: Site, cfg: Config, run_key: str):
    m = build_core_instance(site, cfg, run_key)  # 1. h2_plan model on this site's weather
    _check_core(m, cfg)  # 2. check h2_plan built what this file expects
    _add_probabilities(m, cfg)  # 3. probability of each tree node
    _switch_off_native_parts(m, cfg)  # 4. remove the h2_plan parts that GeoStoch-X replaces
    _add_site_limits(m, site, cfg)  # 5. Geo-X wind/solar ceilings and electrolyser bound
    _add_transmission(m, site, cfg)  # 6. line from hexagon to port and the electricity balance at the port
    _add_h2_buffer(m, cfg)  # 7. hydrogen buffer storage
    _add_train_design(m, cfg)  # 8. integer number of NH3 trains and their ramp rules
    _add_nh3_tank_and_loading(m, cfg)  # 9. NH3 tank, ship calls and berths
    _add_output(m, cfg)  # 10. annual hydrogen-equivalent shipped (the denominator of LCOH)
    _add_costs(m, site, cfg)  # 11. annual cost of every asset (the numerator of LCOH)
    _add_objective(m, cfg)  # 12. Dinkelbach objective: cost - lambda x output
    return m  # the finished model, ready for solve.py


# --------------------------------------------------------------------------
# helpers
# --------------------------------------------------------------------------

def _check_core(m, cfg: Config) -> None:
    if set(m.vectors) != {VECTOR} or set(m.electrolysers) != {ELECTROLYSER}:  # only NH3 and alkaline must be on
        raise ValueError("Expected an NH3 / alkaline core instance")
    if any(float(d) != 1.0 for _, _, d in m.full_set):  # every step must be one hour long
        raise ValueError("Expected unclustered hourly operating points")
    if bool(value(m.grid_connection)) or bool(value(m.grid_wheel)):  # no grid electricity allowed
        raise ValueError("Export hub is off-grid")
    if not (bool(value(m.wind)) and bool(value(m.solar))):  # both renewables must be present
        raise ValueError("Wind and solar must both be enabled")
    if abs(float(value(m.hydrogen_LHV)) - H2_LHV_GJ_PER_T) > 1e-9:  # hydrogen energy basis must be 120 GJ/t
        raise ValueError("Hydrogen energy basis differs from 120 GJ/t")
    if int(value(m.end_time_index)) + 1 != cfg.horizon_h:  # number of hours must match the tree settings
        raise ValueError("Core horizon differs from configured horizon")
    if len(m.scenario) != cfg.n_scenarios:  # number of leaf scenarios must match (e.g. 27)
        raise ValueError("Core scenario count differs from configured tree")
    mapping = _vector_time(m)  # hour -> NH3-train decision
    if set(mapping) != set(m.full_set):  # every hour must have a train decision
        raise ValueError("Incomplete production-time mapping")


def _vector_time(m) -> dict:
    """Operating point -> index of the NH3-train decision that covers it."""
    return {(s, t, d): (sv, tv, dv) for s, t, d, sv, tv, dv in m.vector_set_time}  # dictionary built from h2_plan's set


def _add_probabilities(m, cfg: Config) -> None:
    """Probability of each tree node: equal branches for random weeks, cluster
    shares for representative weeks (see weeks.py)."""
    from .weeks import node_probability  # cluster share of a node (weeks.py)
    tree = cfg["tree"]  # tree settings
    if m.gx_week_tree is None:  # random sampling: every branch equally likely
        # leaf_nodes[p] = how many leaf scenarios pass through node p; divided by the number
        # of scenarios this gives the node's probability (1 for the root, 1/3, 1/9, 1/27 below)
        rule = {p: float(value(m.leaf_nodes[p])) / len(m.scenario) for p in m.full_set}
    else:  # clustered tree: each branch weighted by the share of the year's weeks in its cluster
        rule = {(s, t, d): node_probability(m.gx_week_tree, s, t // tree["stage_duration_h"],  # t // stage length = stage number
                                            tree["n_stochastics"])
                for s, t, d in m.full_set}  # one probability per operating point
    m.gx_probability = Param(m.full_set, initialize=rule)  # store the probabilities on the model
    for t in m.time:  # check every hour
        total = sum(rule[p] for p in m.full_set if p[1] == t)  # probabilities of all nodes at this hour
        if abs(total - 1.0) > 1e-9:  # they must add up to 1
            raise RuntimeError(f"Node probabilities at hour {t} sum to {total}")


def _weight(m, p):
    """Probability of operating point p (a branch node covers all its leaves)."""
    return m.gx_probability[p]  # look up the stored probability


def _annual(m, hourly_rule):
    """Expected annual total of an hourly quantity."""
    factor = HOURS_PER_YEAR / (int(value(m.end_time_index)) + 1)  # scale the horizon up to 8760 h (e.g. 8760 / 672)
    # probability-weighted sum over every node and hour, times the step length p[2] (1 h)
    return factor * sum(_weight(m, p) * hourly_rule(p) * p[2] for p in m.full_set)


def _nh3_to_tank_tph(m, p, mapping):
    sv, tv, dv = mapping[p]  # the train decision that covers hour p
    return (m.energy_vector_production_flux[sv, tv, dv, VECTOR]  # NH3 made, in GJ/h
            * m.vector_fugitive_efficiency[VECTOR] / m.vector_calorific_value[VECTOR])  # x 0.95 kept, / 18.8 GJ/t = t/h into the tank


def in_loading_window(t, cfg: Config) -> bool:
    s = cfg["ship_loading"]  # ship-loading settings
    hour = int(t) % s["call_interval_h"]  # hour within the current 168 h call cycle
    return s["call_start_h"] <= hour < s["call_start_h"] + s["loading_hours"]  # True from hour 144 to 167 of each week


# --------------------------------------------------------------------------
# model changes
# --------------------------------------------------------------------------

def _switch_off_native_parts(m, cfg: Config) -> None:
    for name in NATIVE_CONSTRAINTS_OFF:  # each h2_plan constraint listed at the top
        component = m.find_component(name)  # look it up on the model
        if component is not None:  # some exist only for certain options
            component.deactivate()  # Gurobi will not see it
    for objective in m.component_objects(Objective, active=True):  # h2_plan's own objective(s)
        objective.deactivate()  # replaced by the Dinkelbach objective in _add_objective
    zero = NATIVE_VARIABLES_ZERO  # variables to fix at zero
    if not cfg["fuel_cell"]["enabled"]:  # fuel cell switched off in the config
        zero += FUEL_CELL_VARIABLES  # also fix the fuel cell at zero
    for name in zero:  # each variable name
        for variable in getattr(m, name).values():  # each index of that variable
            variable.fix(0)  # fixed to 0, so it is a constant, not a decision
    m.gx_fuel_cell_mw = Expression(expr=m.capacity_HFC / GJ_PER_MWH)  # fuel cell size in MW (h2_plan uses GJ/h)


def electrolyser_bound_mw(site: Site, cfg: Config) -> float:
    """Upper bound on the electrolyser.

    With electrolyser.max_mw null, the bound is the most power the site can
    deliver to the port: its wind and solar ceilings, limited by the largest
    line, after line losses. It never cuts off a better design, but keeps the
    MILP bounded. A number in the config caps every site at that size instead.
    """
    fixed = cfg["electrolyser"].get("max_mw")  # a fixed cap from the config, or None
    if fixed is not None:  # a cap was given
        return float(fixed)  # use it for every site
    tx = cfg["transmission"]  # line settings
    deliverable = min(site.wind_max_mw + site.solar_max_mw,  # all the wind and solar the hexagon can host ...
                      tx["circuit_capacity_mw"] * tx["max_circuits"])  # ... but no more than 4 circuits x 4000 MW carry
    return deliverable * (1.0 - site.line_loss_fraction)  # minus the line loss to the port


def _add_site_limits(m, site: Site, cfg: Config) -> None:
    """Geo-X land-availability ceilings and the electrolyser bound."""
    m.capacity_number_turbines.setub(site.wind_max_mw / cfg["wind"]["turbine_rating_mw"])  # most turbines (Geo-X MW / 4 MW)
    m.capacity_solar.setub(site.solar_max_mw)  # most solar (Geo-X MW)
    m.capacity_electrolysers[ELECTROLYSER].setub(electrolyser_bound_mw(site, cfg) * GJ_PER_MWH)  # biggest electrolyser, in GJ/h
    m.gx_wind_mw = Expression(  # wind capacity in MW ...
        expr=m.capacity_number_turbines * cfg["wind"]["turbine_rating_mw"])  # ... = turbines x 4 MW
    m.gx_electrolyser_mw = Expression(  # electrolyser size in MW ...
        expr=m.capacity_electrolysers[ELECTROLYSER] / GJ_PER_MWH)  # ... = GJ/h / 3.6


def _add_transmission(m, site: Site, cfg: Config) -> None:
    """Renewables are generated at the hexagon and consumed at the port."""
    tx = cfg["transmission"]  # line settings
    m.gx_line_loss = Param(initialize=site.line_loss_fraction)  # share of power lost on this site's line (by distance)
    # Geo-X costs a line per km with no MW term; a plant that needs more than
    # one circuit carries builds parallel circuits, each at the Geo-X cost.
    # The line is sized by its circuits only; the report gives the peak flow.
    m.gx_line_circuits = Var(within=NonNegativeIntegers, bounds=(1, tx["max_circuits"]), initialize=1)  # 1 to 4 circuits

    def available(a, s, t, d):  # power generated at the hexagon in hour p, GJ/h
        return (a.capacity_number_turbines * a.turbine_power[s, t, d] * a.turbine_efficiency  # turbines x GJ/h per turbine x 0.97
                + a.capacity_solar * a.solar_power[s, t, d] * 0.0036)  # MW solar x kW per MW x 0.0036 (kW -> GJ/h)
    m.gx_available_gjh = Expression(m.full_set, rule=available)  # one expression per operating point

    m.gx_sent_gjh = Var(m.full_set, within=NonNegativeReals)  # power sent down the line each hour, GJ/h
    m.gx_line_limit = Constraint(  # the line cannot carry more than its circuits allow:
        m.full_set, rule=lambda a, s, t, d:
            a.gx_sent_gjh[s, t, d] <= tx["circuit_capacity_mw"] * GJ_PER_MWH * a.gx_line_circuits)  # sent <= 4000 MW x circuits
    m.gx_source_balance = Constraint(  # at the hexagon, generated power is either sent or curtailed:
        m.full_set,
        rule=lambda a, s, t, d:
            a.gx_sent_gjh[s, t, d] + a.energy_curtailed[s, t, d] == a.gx_available_gjh[s, t, d])  # sent + curtailed = generated

    def port_balance(a, s, t, d, sv, tv, dv):  # electricity balance at the port, every hour
        return ((1.0 - a.gx_line_loss) * a.gx_sent_gjh[s, t, d]  # power arriving after line losses
                + a.energy_grid[s, t, d] + a.energy_HFC[s, t, d]  # + grid (fixed at 0) + fuel cell output
                - sum(a.energy_electrolysers[s, t, d, k] for k in a.electrolysers)  # - power used by the electrolyser
                - sum(a.energy_penalty_vector_production[sv, tv, dv, q] for q in a.vectors)  # - power used by the NH3 trains
                - a.energy_compression[s, t, d]  # - power used by the H2 compressor
                == 0)  # supply = demand: there is no battery, so it must balance every hour
    m.gx_port_energy_balance = Constraint(m.vector_set_time, rule=port_balance)  # one balance per hour


def _add_h2_buffer(m, cfg: Config) -> None:
    """Gaseous-H2 buffer with a free, recurring (cyclic) starting level.

    h2_storage.reset_every_h (default null) is an analysis switch: in a
    deterministic run the buffer must return to its starting level at the end
    of every block of that many hours. With 168 on a full-year run, hydrogen
    can still be moved within a week but not from one week (or season) to
    another, so comparing the result with the free full-year run measures
    the value of seasonal storage.
    """
    m.gx_h2_initial = Var(within=NonNegativeReals)  # buffer level at the first hour (chosen by the optimiser), GJ
    m.gx_h2_initial_upper = Constraint(expr=m.gx_h2_initial <= m.capacity_gH2_storage)  # start level <= buffer size
    m.gx_h2_initial_lower = Constraint(expr=m.gx_h2_initial >= 0.2 * m.capacity_gH2_storage)  # start level >= 20 % (h2_plan minimum)

    def balance(a, s, t, d, s0, t0, d0):  # buffer level now = level one hour earlier + in - out
        previous = a.gx_h2_initial if (s, t, d) == (s0, t0, d0) else a.gh2_storage[s0, t0, d0]  # first hour starts from the start level
        return a.gh2_storage[s, t, d] == previous + (
            a.energy_gh2_in_store[s, t, d]  # + hydrogen put into the buffer
            - sum(a.energy_gh2_rem[s, t, d, q] for q in a.vectors)  # - hydrogen taken out for the NH3 trains
            - a.energy_HFC_flux[s, t, d]) * d  # - hydrogen burned in the fuel cell; all x 1 hour
    m.gx_h2_balance = Constraint(m.continuity_set, rule=balance)  # one balance per hour on every path
    end = int(value(m.end_time_index))  # last hour of the horizon
    m.gx_h2_cyclic = Constraint(  # every scenario path must end where it started, so no hydrogen is
        m.scenario, rule=lambda a, s: a.gh2_storage[s, end, 1] == a.gx_h2_initial)  # created from an unpaid-for start level

    block = cfg["h2_storage"].get("reset_every_h")  # optional analysis switch (normally None)
    if block:  # switch is on
        if cfg["tree"]["n_stochastics"] != 1:  # only meaningful for a single deterministic year
            raise ValueError("h2_storage.reset_every_h is for deterministic runs only")
        ends = [p for p in m.full_set if (p[1] + 1) % block == 0 and p[1] != end]  # last hour of each block
        m.gx_h2_block_reset = Constraint(  # at those hours the buffer is back at its start level
            ends, rule=lambda a, s, t, d: a.gh2_storage[s, t, d] == a.gx_h2_initial)


def _add_train_design(m, cfg: Config) -> None:
    """Integer number of NH3 trains and the rules for running them.

    With allow_shutdown false every installed train is on in every hour, so
    the rules below reduce to the ramp limits of a running train and the fuel
    cell (or wind and solar) must always cover the trains' electricity.

    With allow_shutdown true trains may be stopped and restarted:

    The native ramp rules do not let a running train stop, and need spare
    trains to start one. A train draws electricity whenever it is on and the
    hub has no electricity storage, so trains must be able to stop in calm
    hours. Here a train starts at, and stops from, its start/stop load; trains
    that stay on follow the native ramp limits. With N = active trains,
    f = NH3 make (t/h) and S = train size:

        f[t] - f[t-1] <= ramp_up   * S * N[t-1] + load * S * (N[t] - N[t-1])
        f[t-1] - f[t] <= ramp_down * S * N[t]   + load * S * (N[t-1] - N[t])

    where load = max(minimum throughput, ramp limit). A train that stops
    stays off for min_down_time_h: the trains stopped during the last
    min_down_time_h hours (along the scenario path) cannot be among the active
    ones. No start-up cost or start-up time is modelled.
    """
    m.gx_trains = Var(within=NonNegativeIntegers,  # number of NH3 trains built (a design decision) ...
                      bounds=(1, cfg["nh3_synthesis"]["max_trains"]))  # ... between 1 and 5
    allow_shutdown = bool(cfg["nh3_synthesis"]["allow_shutdown"])  # False in the base case: trains never stop

    def active_rule(a, s, t, d, sv, tv, dv, q):  # trains running in each hour
        active = a.number_active_trains[sv, tv, dv, q]  # h2_plan variable: trains on in this hour
        return active <= a.gx_trains if allow_shutdown else active == a.gx_trains  # all built trains on (base case)
    m.gx_active_train_limit = Constraint(m.vector_set_time, m.vectors, rule=active_rule)  # one rule per hour

    # h2_plan NH3 train data (default.json, central values), read as plain numbers:
    size = float(value(m.single_train_throughput_limit[VECTOR]))  # train size, 114 t NH3/h
    minimum = float(value(m.minimum_process_throughput[VECTOR]))  # minimum load, 0.4 (40 % of size)
    ramp_up = float(value(m.ramp_up_limit[VECTOR]))  # most a train can increase per hour, 0.1 of size
    ramp_down = float(value(m.ramp_down_limit[VECTOR]))  # most a train can decrease per hour, 0.25 of size
    heat = float(value(m.vector_calorific_value[VECTOR]))  # 18.8 GJ per tonne NH3 (converts GJ/h to t/h)

    def step(a, index):
        """Change in NH3 make (t/h) and in active trains since the previous hour."""
        now, before = tuple(index[6:9]), tuple(index[9:12])  # the train decision now and one hour earlier
        if now == before:  # the first hour is linked to itself: no ramp limit
            return None  # nothing to limit
        make = (a.energy_vector_production_flux[(*now, VECTOR)]  # NH3 made now (GJ/h) ...
                - a.energy_vector_production_flux[(*before, VECTOR)]) / heat  # ... minus an hour earlier, in t/h
        return (make, a.number_active_trains[(*now, VECTOR)],  # change in output, trains on now,
                a.number_active_trains[(*before, VECTOR)], index[2])  # trains on before, and step length (1 h)

    def ramp_up_rule(a, *index):  # how fast output may rise
        change = step(a, index)  # change since the previous hour
        if change is None:  # first hour
            return Constraint.Skip  # no constraint
        make, trains_now, trains_before, hours = change  # unpack
        return make <= size * hours * (  # rise in t/h <= 114 x 1 h x (
            ramp_up * trains_before + max(minimum, ramp_up) * (trains_now - trains_before))  # 0.1 x running trains + 0.4 x newly started trains)

    def ramp_down_rule(a, *index):  # how fast output may fall
        change = step(a, index)  # change since the previous hour
        if change is None:  # first hour
            return Constraint.Skip  # no constraint
        make, trains_now, trains_before, hours = change  # unpack
        return -make <= size * hours * (  # fall in t/h <= 114 x 1 h x (
            ramp_down * trains_now + max(minimum, ramp_down) * (trains_before - trains_now))  # 0.25 x trains still on + 0.4 x trains stopped)

    m.gx_ramp_up_limit = Constraint(m.vector_continuity_set, rule=ramp_up_rule)  # one ramp-up rule per hour
    m.gx_ramp_down_limit = Constraint(m.vector_continuity_set, rule=ramp_down_rule)  # one ramp-down rule per hour

    down_time = cfg["nh3_synthesis"]["min_down_time_h"]  # hours a stopped train must stay off (48)
    if down_time <= 1 or not allow_shutdown:  # base case (trains never stop): nothing more to add
        return
    previous = {tuple(i[6:9]): tuple(i[9:12]) for i in m.vector_continuity_set  # train decision -> the one an hour earlier
                if tuple(i[6:9]) != tuple(i[9:12])}  # (the first hour has no earlier hour)
    m.gx_trains_stopped = Var(m.vector_param_set, within=NonNegativeReals)  # trains stopped in each hour

    def stopped_rule(a, *now):  # count the trains that stopped this hour
        if now not in previous:  # first hour
            return a.gx_trains_stopped[now] == 0  # nothing can stop
        return a.gx_trains_stopped[now] >= (  # stopped >= trains on an hour ago - trains on now
            a.number_active_trains[(*previous[now], VECTOR)]
            - a.number_active_trains[(*now, VECTOR)])

    def min_down_rule(a, *now):  # trains stopped in the last 48 h must still be off
        window, node, hours = [], now, 0  # walk back along the scenario path from this hour
        while node is not None and hours < down_time:  # until 48 hours are covered (or the start is reached)
            window.append(node)  # include this hour
            hours += node[2]  # add its length (1 h)
            node = previous.get(node)  # step one hour back
        return (sum(a.gx_trains_stopped[n] for n in window)  # trains stopped in the window
                <= a.gx_trains - a.number_active_trains[(*now, VECTOR)])  # <= trains currently off

    m.gx_trains_stopped_count = Constraint(m.vector_param_set, rule=stopped_rule)  # one count per hour
    m.gx_min_down_time = Constraint(m.vector_param_set, rule=min_down_rule)  # one minimum-down rule per hour


def berth_rate_tph(cfg: Config) -> float:
    """Loading rate of one berth: one ship's cargo within the loading window."""
    s = cfg["ship_loading"]  # ship-loading settings
    return s["cargo_t"] / s["loading_hours"]  # 50,000 t / 24 h = about 2,083 t/h


def _add_nh3_tank_and_loading(m, cfg: Config) -> None:
    """NH3 tank, periodic ship calls and the number of berths.

    The tank level recurs (start = end on every scenario path), so everything
    produced is shipped. Each berth loads one ship of cargo_t per call, at
    berth_rate_tph during the loading window, so a call ships at most
    berths x cargo_t. Berths are integer and each costs the terminal investment.
    """
    s = cfg["ship_loading"]  # ship-loading settings
    mapping = _vector_time(m)  # hour -> NH3-train decision
    m.gx_tank_t = Var(within=NonNegativeReals, bounds=(0, cfg["nh3_storage"]["max_tank_t"]))  # tank size (t), up to 200,000 t
    m.gx_nh3_t = Var(m.full_set, within=NonNegativeReals)  # tank level each hour (t)
    m.gx_nh3_initial_t = Var(within=NonNegativeReals)  # tank level at the first hour (chosen by the optimiser)
    m.gx_berths = Var(within=NonNegativeIntegers, bounds=(1, s["max_berths"]), initialize=1)  # number of berths (fixed at 1 now)
    m.gx_loading_tph = Expression(expr=berth_rate_tph(cfg) * m.gx_berths)  # fastest loading rate, t/h
    m.gx_withdrawal_tph = Var(m.full_set, within=NonNegativeReals)  # NH3 pumped from tank to ship each hour, t/h

    for p in m.full_set:  # every hour
        if not in_loading_window(p[1], cfg):  # outside the 24 h loading window of each week
            m.gx_withdrawal_tph[p].fix(0)  # no ship at the berth, so nothing can be loaded

    m.gx_tank_limit = Constraint(  # tank level never exceeds tank size
        m.full_set, rule=lambda a, s_, t, d: a.gx_nh3_t[s_, t, d] <= a.gx_tank_t)
    m.gx_tank_initial_limit = Constraint(expr=m.gx_nh3_initial_t <= m.gx_tank_t)  # neither does the start level

    def loading_limit(a, s_, t, d):  # inside the window, loading is limited by the berths
        if not in_loading_window(t, cfg):  # outside the window loading is already fixed at 0
            return Constraint.Skip
        return a.gx_withdrawal_tph[s_, t, d] <= a.gx_loading_tph  # loading <= berth rate x berths
    m.gx_loading_limit = Constraint(m.full_set, rule=loading_limit)  # one limit per hour

    def balance(a, s_, t, d, s0, t0, d0):  # tank level now = level an hour earlier + made - loaded
        previous = a.gx_nh3_initial_t if (s_, t, d) == (s0, t0, d0) else a.gx_nh3_t[s0, t0, d0]  # first hour: start level
        return a.gx_nh3_t[s_, t, d] == previous + (
            _nh3_to_tank_tph(a, (s_, t, d), mapping) - a.gx_withdrawal_tph[s_, t, d]) * d  # (in - out) x 1 h
    m.gx_nh3_balance = Constraint(m.continuity_set, rule=balance)  # one balance per hour on every path
    end = int(value(m.end_time_index))  # last hour
    m.gx_nh3_cyclic = Constraint(  # every scenario path ends at its start level, so all NH3 made is shipped
        m.scenario, rule=lambda a, s_: a.gx_nh3_t[s_, end, 1] == a.gx_nh3_initial_t)

    # Aldren et al. (2025) Eqs 28-29, off by default (0): the tank never falls below a
    # fraction of its capacity (buffer against shipping delays), and holds at least this
    # many days of the installed trains' maximum output.
    store = cfg["nh3_storage"]  # NH3 tank settings
    floor_fraction = float(store.get("min_level_fraction", 0.0))  # minimum level as a share of tank size (0 = off)
    if floor_fraction > 0:  # rule switched on
        m.gx_tank_floor = Constraint(  # level >= floor x tank size, every hour
            m.full_set, rule=lambda a, s_, t, d: a.gx_nh3_t[s_, t, d] >= floor_fraction * a.gx_tank_t)
        m.gx_tank_initial_floor = Constraint(expr=m.gx_nh3_initial_t >= floor_fraction * m.gx_tank_t)  # and at the start
    min_days = float(store.get("min_capacity_days", 0.0))  # minimum tank size in days of output (0 = off)
    if min_days > 0:  # rule switched on
        m.gx_tank_min_size = Constraint(  # tank size >= days x 24 h x trains x 114 t/h x 0.95
            expr=m.gx_tank_t >= min_days * 24 * m.gx_trains
            * m.single_train_throughput_limit[VECTOR] * m.vector_fugitive_efficiency[VECTOR])

    if s["loading_faster_than_production"]:  # on in the base case
        m.gx_loading_faster_than_production = Constraint(  # berth loading rate >= the trains' full output
            expr=m.gx_loading_tph >= m.gx_trains
            * m.single_train_throughput_limit[VECTOR] * m.vector_fugitive_efficiency[VECTOR])


def _add_output(m, cfg: Config) -> None:
    loss = cfg["ship_loading"]["loss_fraction"]  # share of NH3 lost during loading (0.5 %)
    m.gx_annual_nh3_t = Expression(  # NH3 delivered to ships per year, t
        expr=(1.0 - loss) * _annual(m, lambda p: m.gx_withdrawal_tph[p]))  # = expected annual loading x 0.995
    m.gx_annual_h2eq_kg = Expression(expr=m.gx_annual_nh3_t * 1000.0 * H2_KG_PER_KG_NH3)  # x 1000 kg/t x 3/17 kg H2 per kg NH3
    m.gx_annual_h2_produced_kg = Expression(  # hydrogen made by the electrolyser per year, kg (used for water cost)
        expr=1000.0 * _annual(m, lambda p: m.energy_gH2_flux[p] / m.hydrogen_LHV))  # GJ/h / 120 GJ/t = t/h; x 1000 = kg
    m.gx_annual_electrolyser_mwh = Expression(  # electricity used by the electrolyser per year, MWh (for stack wear)
        expr=_annual(m, lambda p: m.energy_electrolysers[p[0], p[1], p[2], ELECTROLYSER]) / GJ_PER_MWH)
    # Keeps the Dinkelbach denominator positive; it is not a demand.
    m.gx_positive_output = Constraint(expr=m.gx_annual_h2eq_kg >= 1.0)  # at least 1 kg a year, so cost / output is defined


def _add_costs(m, site: Site, cfg: Config) -> None:
    """Annual cost of every asset between the hexagon and the ship, in EUR."""
    crf, usd = cfg.crf, cfg.eur_per_usd  # capital recovery factor (6 %, 20 y = 0.0872) and EUR per USD
    wind, solar, ely = cfg["wind"], cfg["solar"], cfg["electrolyser"]  # config sections, shortened
    store, comp, cell = cfg["h2_storage"], cfg["compressor"], cfg["fuel_cell"]
    syn, tank, tx = cfg["nh3_synthesis"], cfg["nh3_storage"], cfg["transmission"]
    train_tph = float(value(m.single_train_throughput_limit[VECTOR]))  # train size, 114 t/h

    # Pattern for most items: (CRF x CAPEX per unit + fixed O&M per unit per year) x size.
    # CRF x CAPEX turns a one-off investment into an equal annual payment over the lifetime.
    cost = {
        "wind": (crf * wind["capex_eur_per_mw"] + wind["fixed_om_eur_per_mw_year"]) * m.gx_wind_mw,  # per MW of wind
        "solar": (crf * solar["capex_eur_per_mw"] + solar["fixed_om_eur_per_mw_year"])  # per MW of solar
                 * m.capacity_solar,
        "transmission": (site.line_km * (cfg.crf_infrastructure * tx["capex_eur_per_km"]  # km x (CRF over 50 y x EUR/km
                                         + tx["fixed_om_eur_per_km_year"])  # + O&M per km)
                         + cfg.crf_infrastructure * tx.get("capex_eur_per_circuit", 0.0))  # + optional per-circuit cost (0)
                        * m.gx_line_circuits,  # x number of circuits
        "electrolyser": (crf * ely["capex_eur_per_mw"] + ely["fixed_om_eur_per_mw_year"])  # per MW of electrolyser
                        * m.gx_electrolyser_mw,
        # Geo-X rule: a fraction of CAPEX every stack lifetime, counted here in
        # full-load-equivalent hours so that the term stays linear.
        "stack_replacement": (ely["stack_replacement_fraction"] * ely["capex_eur_per_mw"]  # 20 % of CAPEX per MW ...
                              / ely["stack_lifetime_hours"]) * m.gx_annual_electrolyser_mwh,  # ... / 80,000 h, x MWh used a year
        # Cost per t-H2/h of throughput (compressor_throughput_limit in h2_plan).
        "compressor": (capital_recovery_factor(cfg["financial"]["discount_rate"],  # CRF over the compressor's 15-year life
                                               comp["lifetime_years"])
                       * comp["capex_musd_per_tph"] + comp["fixed_om_musd_per_tph_year"])  # x MUSD per t/h + O&M
                      * 1e6 * usd * m.compressor_throughput,  # MUSD -> EUR, x peak H2 flow in t/h
        "h2_storage": (crf * store["capex_eur_per_mwh"] + store["fixed_om_eur_per_mwh_year"])  # per MWh of buffer
                      * m.capacity_gH2_storage / GJ_PER_MWH,  # buffer size GJ -> MWh
        "fuel_cell": (capital_recovery_factor(cfg["financial"]["discount_rate"],  # CRF over the fuel cell's 10-year life
                                              cell["lifetime_years"])
                      * cell["capex_musd_per_mw"] + cell["fixed_om_musd_per_mw_year"])  # x MUSD per MW + O&M
                     * 1e6 * usd * m.gx_fuel_cell_mw,  # MUSD -> EUR, x fuel cell MW
        "nh3_synthesis": (crf * syn["capex_musd_per_tph"] + syn["fixed_om_musd_per_tph_year"])  # MUSD per t/h of train size
                         * 1e6 * usd * train_tph * m.gx_trains,  # MUSD -> EUR, x 114 t/h x number of trains
        "nh3_storage": (crf * tank["capex_musd_per_kt"] + tank["fixed_om_musd_per_kt_year"])  # MUSD per kt of tank
                       * 1e6 * usd / 1000.0 * m.gx_tank_t,  # MUSD -> EUR, per kt -> per t, x tank size in t
        # terminal investment per berth (jetty, loading arms, pipelines)
        "port": site.port_fixed_cost_eur * m.gx_berths,  # annualised IEA terminal cost of the chosen port x berths
        # per tonne loaded onto ships (handling: pumping, terminal staff, dues), on the
        # tonnes withdrawn from the tank before the loading loss; 0 = off
        "loading": cfg["ship_loading"].get("handling_cost_usd_per_t", 0.0) * usd  # EUR per t loaded ...
                   * _annual(m, lambda p: m.gx_withdrawal_tph[p]),  # ... x tonnes loaded a year
        # per unit of output, both 0 = off (sources in config): NH3 synthesis per tonne
        # made (catalyst, consumables; taken as the tonnes withdrawn, equal to the tonnes
        # made over each cyclic path) and wind per MWh available before curtailment
        "variable_om": syn.get("variable_om_eur_per_t", 0.0)  # EUR per t NH3 ...
                       * _annual(m, lambda p: m.gx_withdrawal_tph[p])  # ... x tonnes a year
                       + wind.get("variable_om_eur_per_mwh", 0.0)  # + EUR per MWh of wind ...
                       * _annual(m, lambda p: m.capacity_number_turbines * m.turbine_power[p]  # ... x wind generated a year
                                 * m.turbine_efficiency) / GJ_PER_MWH,  # (GJ -> MWh)
        "water": cfg["water"]["cost_eur_per_kg_h2"] * m.gx_annual_h2_produced_kg,  # Geo-X water cost per kg H2 x kg made
    }
    if set(cost) != set(COST_COMPONENTS):  # safety check: no item missing or extra
        raise RuntimeError("Cost components and COST_COMPONENTS disagree")
    for name in COST_COMPONENTS:  # each item
        setattr(m, f"gx_cost_{name}", Expression(expr=cost[name]))  # stored as m.gx_cost_wind etc. (read by results.py)
    m.gx_annual_cost = Expression(  # total annual cost, EUR/yr
        expr=sum(getattr(m, f"gx_cost_{name}") for name in COST_COMPONENTS))


def _add_objective(m, cfg: Config) -> None:
    """Dinkelbach sub-problem: minimise cost - lambda * output."""
    m.gx_lambda = Param(initialize=cfg["dinkelbach"]["lambda_initial_eur_per_kg"], mutable=True)  # current LCOH guess (starts at 10 EUR/kg; solve.py updates it)
    m.gx_objective = Objective(  # minimise annual cost - guess x annual output, in million EUR
        expr=(m.gx_annual_cost - m.gx_lambda * m.gx_annual_h2eq_kg) / 1e6, sense=minimize)  # reaches 0 when the guess equals the true minimum LCOH
