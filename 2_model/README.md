# 2. Model

- `src/h2_plan`: StochasticModel, modified (`patches/h2_plan.patch`; reasons in `geostoch-x/docs/model_changes.md`)
- `geostoch-x/geostochx/model.py`: the export hub: line, buffer, trains, tank, ship calls, costs, objective
- `geostoch-x/geostochx/solve.py`: Dinkelbach loop and solution checks
- `geostoch-x/config/geostoch_x.yaml`: every number, with its source

## Solve one site (Gurobi, about 5 to 20 minutes)

```bash
cd 2_model/geostoch-x
python -m pytest tests
python -m geostochx --seed 101 --tag rnd2w run --sites 84cf157ffffffff
```

Expected: 4.964 EUR per kg H2-eq, 1,689 MW of wind, one ammonia train
(`results/sites/GX_84cf157ffffffff_STOCH3x3_rnd2w_seed101/report.json`). The tests need no solver.

## Solve everything (days)

Make the weather first (step 1.4), then:

```bash
python scripts/run_all.py --years 2023 2022 2021 --seeds 1 101 201
python scripts/run_all.py --part 1/3
python scripts/infeasible_proof_2w.py
python scripts/train_size_test.py
```

`--part 1/3` is one of three processes that share the sites. `infeasible_proof_2w.py` tests which unsolved sites are
infeasible; `train_size_test.py` compares trains of 57 and 114 t/h.

Seeds must be spaced: node n is drawn with seed + n (27 node numbers), so seeds 1, 2 and 3 share most of their weather.

`evpi.py`, `vss.py`, `paths.py` and `weeks.py` (clustered weeks) are kept because the command line refers to them; the
report does not use them.

## Tailor the model

Every number is in `geostoch-x/config/geostoch_x.yaml` (with its source) or `config/ports.csv`. Change it there, or for one
run with `--set section.key=value`, e.g. `python -m geostochx --set ship_loading.cargo_t=40000 run --sites 84cf157ffffffff`.

| What | Setting | Base value |
|---|---|---|
| Ship calls | `ship_loading.call_interval_h`, `call_start_h`, `loading_hours` | 168 h, hour 144, 24 h |
| Cargo, berths, loading loss | `ship_loading.cargo_t`, `max_berths`, `loss_fraction` | 50,000 t, 1, 0.5% |
| Loading at least as fast as the trains | `ship_loading.loading_faster_than_production` | true |
| Handling cost per tonne loaded | `ship_loading.handling_cost_usd_per_t` | 0 (off) |
| Ports: list, position, terminal investment | `config/ports.csv`; `port_terminal.fixed_om_fraction_per_year`, `investment_factor` | 4 ports, USD 90M, 3% |
| Value of line losses in port choice | `port_terminal.line_loss_value_eur_per_mwh` | 30 EUR/MWh |
| Trains: most, stops allowed, minimum stop | `nh3_synthesis.max_trains`, `allow_shutdown`, `min_down_time_h` | 5, false, 48 h |
| Train cost, synthesis O&M per tonne | `nh3_synthesis.capex_musd_per_tph`, `fixed_om_musd_per_tph_year`, `variable_om_eur_per_t` | 6.745, 0.1956, 0 |
| Train size, minimum load, ramps, ammonia loss, synthesis, compressor and fuel-cell efficiencies | StochasticModel `src/h2_plan/data/default/default.json` | 114 t/h, 40%, +10/-25%, 5%, 0.888, 0.995, 0.6 |
| Electrolyser: efficiency, cost, stacks, size cap | `electrolyser.efficiency_hhv`, `capex_eur_per_mw`, `fixed_om_eur_per_mw_year`, `stack_replacement_fraction`, `stack_lifetime_hours`, `max_mw` | 0.59, 1.25M, 37,500, 0.2, 80,000 h, none |
| Wind and solar costs, turbine size | `wind.*`, `solar.*` | Geo-X values |
| Buffer, compressor, fuel cell (on/off), tank | `h2_storage.*`, `compressor.*`, `fuel_cell.enabled` and costs, `nh3_storage.max_tank_t`, `min_level_fraction`, `min_capacity_days` | see file |
| Finance | `financial.discount_rate`, `plant_lifetime_years`, `infrastructure_lifetime_years`, `usd_per_eur_2023` | 6%, 20 y, 50 y, 1.0813 |
| Line | `transmission.route_factor`, `loss_fraction_per_1000km`, `max_loss_fraction`, `circuit_capacity_mw`, `max_circuits`, costs | 1.25, 5%, 20%, 4,000 MW, 4 |
| Water | `water.cost_eur_per_kg_h2` | 0.027 EUR/kg |
| Weather year, scenario tree | `--weather-year`, `--seed`, `tree.n_stages`, `n_stochastics`, `stage_duration_h`, `sampling` | 2023, 3, 3, 336 h, random |
| Solution | `dinkelbach.tolerance_eur_per_kg`, `max_iterations`, `max_seconds_per_site`; `solver.options` | 0.001, 30, 4 h |

Another country needs its own site table (step 1) and port list; the costs are general.
