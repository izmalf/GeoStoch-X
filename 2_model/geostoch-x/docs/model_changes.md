# Changes relative to the parent models

## Changes inside `src/h2_plan` (StochasticModel core)

Relative to the last upstream commit, ef041f0 (4 June 2025), compared as code (comments and line endings ignored) on 25 Nov 2026.

| File | Change | Reason | Used by GeoStoch-X? |
|---|---|---|---|
| `opt/vars/param.py` | Solar read from `<h3>_solar_1MW_Cameron.csv` next to the wind file instead of `CoastalChile_Solar.csv` | Site-specific solar | yes |
| `opt/vars/param.py` | Wind clustering off | Hourly operating points | yes |
| `opt/vars/param.py` | `WEATHER_OVERRIDE` hook | Clustered-tree tests | no (final runs use random weeks) |
| `opt/vars/param.py` | Replacement in year j discounted j times, was j - 1 | Year 0 counted twice | no (own costs) |
| `opt/vars/param.py` | NH3 train CAPEX and O&M linear in size, was size^(2/3); LH2 keeps 2/3 | Our assumption. Upstream the 21.82 MUSD figure is per (t NH3/h)^(2/3): 513 MUSD per 114 t/h train | no (IEA cost used) |
| `opt/funcs/ineq.py`, `opt/vars/vars.py`, `data/solution/main.py`, `opt/utils.py` | Compressor sized by peak hydrogen flow (`compressor_throughput`), was electricity demand divided by the H2 LHV | Cost is per t/h of hydrogen; old size about 13 times too small | yes |
| `opt/funcs/ineq.py`, `algs`, `data`, `opt/utils.py` | 8760 / (end index + 1), was 8760 / end index | Hours run from 0 | no (own scaling, same rule) |
| `opt/core.py`, `algs/*.py` | One cache folder; weather file passed through; Gurobi options; time limit passed | Parallel runs, missing files | build only |
| `algs/pareto.py`, `algs/sensitivity.py`, `opt/utils.py`, `data/solution/main.py` | Bug fixes in plots and result tables | Crashes, wrong axis labels | no |

Geo-X (commit ca25b40, 15 June 2026), the copy whose 2023 run is the source of `data/geox_sites.csv`: `config.yaml` (Chile, hydrogen,
wind and solar only), `Snakefile` (any four-digit weather year), `environment.yaml`, `parameters/basic_h2_plant/generators.csv` (hydro,
geothermal and nuclear removed), `src/main/plant_optimization.py` (an infeasible hexagon is recorded as missing with its solve status instead of
stopping the run), `src/main/costs_by_component.py` (UTF-8 output), new `parameters/CL`.
Geo-X-data-prep (commit 1c0fb9d): Natural Earth 50 m borders, `predicate=` for `op=`, UTF-8, environment; slope exclusion not run.
PyStochOpt: used unmodified apart from comments. Our source equals upstream commit 7988b5f (17 April 2025; also b2eb60e and 35223ba)
with comments ignored. The latest upstream commit (1343aa4, 30 April 2025) differs only when no weather folder is given (it then looks in
meteor_py's data folder) and in an information message; we always give the folder. Checked 25 Nov 2026 by building both and comparing grid,
weather sampling, leaf counts and shifted grids for 4 trees x 6 seeds (1, 2, 3, 101, 201, 42) with the installed package: all 24 identical.

## What GeoStoch-X switches off or replaces on the built instance (`geostochx/model.py`)

| Native component | Treatment |
|---|---|
| Objective, NPV, CAPEX and OPEX equations | Replaced by annual EUR costs and the cost-per-kg objective |
| Electrical energy balance | Replaced: generation at the hexagon, line with losses and an integer number of 4 GW circuits, loads at the port |
| Electrolyser size limit | Per-site bound (deliverable power at the port) instead of a fixed 3,000 MW cap |
| H2 storage balance and start/end link | Replaced by a balance with a free recurring starting level |
| NH3 storage and shipping equations | Replaced by the NH3 tank, ship-call windows, cargo per berth and an integer number of berths |
| Fixed number of NH3 trains | Replaced by an integer design variable |
| NH3 ramp-up and ramp-down rules | Replaced: every built train runs in every hour and the limit on rises scales with the number of trains; an option (`allow_shutdown: true`, off in all runs) lets trains stop and restart (see below) |
| Fuel cell | Kept (native equations), costed in annual EUR; can be switched off in the config |
| Grid import, PEM and SOFC electrolysers, LH2 | Switched off |

### Keeping the NH3 trains running

A train draws electricity whenever it is on (about 37 MW at minimum load), and
wind and solar fall below that in calm hours. The H2 buffer stores hydrogen,
not power, so by itself it cannot keep a train on. Two options are available:

* `nh3_synthesis.allow_shutdown: false` (default) - every installed train is on
  in every hour, between minimum and full load. The fuel cell burns buffered
  hydrogen to supply the trains' electricity in calm hours. The active-train
  count then equals the design train count, so the only integer left in the
  model is the number of trains and it solves much faster.
* `allow_shutdown: true` - trains may stop and restart under the rules below;
  the fuel cell remains available.

If a site cannot keep one train at minimum load through its calm periods at any
cost, the no-shutdown model is infeasible and the site is reported as failed.

### NH3 train stop and restart (allow_shutdown: true)

A train draws electricity whenever it is on (about 37 MW at minimum load), and
the hub has no electricity storage: the fuel cell and grid are switched off and
the H2 buffer stores hydrogen, not power. The native ramp-down rule does not let
a running train stop, so with it a train could only be started after the last
calm hour of the horizon (LCOH above 1,000 EUR/kg on the test site). The native
ramp-up rule also needs four spare trains to start one.

Both are replaced in `_add_train_design`. With N = active trains, f = NH3 make
(t/h) and S = train size:

    f[t] - f[t-1] <= ramp_up   * S * N[t-1] + load * S * (N[t] - N[t-1])
    f[t-1] - f[t] <= ramp_down * S * N[t]   + load * S * (N[t-1] - N[t])

`load = max(minimum throughput, ramp limit)`: a train starts at minimum load and
must be back at minimum load before it stops. `ramp_up`, `ramp_down` and the
minimum throughput are the `h2_plan` values (0.1, 0.25 and 0.4 per hour).

A train that stops stays off for `nh3_synthesis.min_down_time_h` (48 h, an
assumption: sources say a cold start takes up to several days but give no
single value). With w[t] >= N[t-1] - N[t] the trains stopped in hour t:

    sum of w over the last min_down_time_h hours  <=  trains - N[t]

taken along the scenario path. Not modelled: start-up cost and start-up time.

## Parameters taken from Geo-X instead of StochasticModel

Wind, solar, electrolyser and H2 storage CAPEX; electrolyser efficiency
(0.59 HHV, converted to the 120 MJ/kg basis so electricity per kg is unchanged);
stack replacement; discount rate and lifetime.
