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
