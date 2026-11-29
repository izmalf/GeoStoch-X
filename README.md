# GeoStoch-X

Where in Chile is green ammonia cheapest to load onto a ship? GeoStoch-X takes candidate sites from
[Geo-X](https://github.com/ClimateCompatibleGrowth/Geo-X) and solves an hourly model of an ammonia export hub at each
one, built on the multistage stochastic model [StochasticModel](https://github.com/cja119/stochasticmodel).

Results: 439 hexagons, each solved on nine weather samples (seeds 1, 101 and 201 of each of 2021, 2022 and 2023);
405 sites have a solution in all nine and are ranked by their mean levelised cost of hydrogen (LCOH).

## Steps

| Step | Folder | Needed if you want to |
|---|---|---|
| 1. Preprocessing: hexagons, land limits, weather | [1_preprocessing](1_preprocessing/README.md) | rebuild the sites, or use another country or year |
| 2. Model: solve a site | [2_model](2_model/README.md) | solve sites again |
| 3. Post-processing: tables and figures | this page | rebuild the report's tables and figures |

You can start at any step: the outputs of the step before are included (weather for two sites only, because the full
set is about 700 MB).

## Install

Needs conda, and a [Gurobi licence](https://www.gurobi.com/academia/) for step 2.

```bash
conda env create -f environment.yml
conda activate geostochx
pip install --no-deps -e .
```

## Step 3: rebuild the tables and figures (minutes, no Gurobi licence)

```bash
cd 2_model/geostoch-x
python scripts/run_bundle.py
python scripts/lcoh_bridge.py
python scripts/lcoh_aldren_costs.py
python scripts/final_results.py --runs 2021:1,101,201 2022:1,101,201 2023:1,101,201
python scripts/final_ridge_flowsheet.py --runs 2021:1,101,201 2022:1,101,201 2023:1,101,201
python scripts/fig_tree.py
```

Output: `2_model/geostoch-x/results/summary/final`. The versions used in the report are in `results/final`.

| In the report | File |
|---|---|
| Figure 1, concept (drawn by hand, no script) | `fig_concept.png` |
| Figure 2, flowsheet | `fig_flowsheet.png` |
| Figure 3, weather tree | `fig_tree.png` |
| Figure 4, map | `fig_map.png`, `sites.csv` |
| Figure 5, cost components | `fig_costs.png` |
| Figure 6, spread over samples | `fig_ridge.png` |
| Figure 7, against Geo-X | `fig_geox.png` |
| Figure 8, repricing | `fig_bridge.png`, `lcoh_bridge.csv`, `lcoh_aldren_costs.csv` |
| Table 6, ten cheapest sites; numbers in the text | `top10.csv`, `numbers.json` |
| Sites that cannot run | `infeasible_proof_2w.csv` |
| Train size | `train_size_test.csv` |

## What is taken and what is new

[NOTICE.md](NOTICE.md) says whose each part is. Every change to StochasticModel and Geo-X, with its reason, is in
[model_changes.md](2_model/geostoch-x/docs/model_changes.md); the patches are in `2_model/patches` and
`1_preprocessing/patches`. For what is entirely theirs, read the sources:

- Geo-X: Sanchez-Lopez et al. (2026), SoftwareX 34, 102712. GeoH2: Halloran et al. (2024), MethodsX 12, 102660.
- StochasticModel, its tree and its use of the Dinkelbach algorithm: Aldren, Shah and Hawkes (2025), Syst. Control Trans. 4, 863-868.
- Plant equations: Aldren, Shah and Hawkes (2025), Cell Rep. Sustain. 2, 100342.
- Dinkelbach (1967), Manage. Sci. 13, 492-498.

Sources of every parameter: [references.md](2_model/geostoch-x/docs/references.md).

## Known limits

Steep slopes and protected areas are not excluded; ERA5 wind without wakes; costs are fixed; a weather path is eight
weeks; no battery or grid; trains never stop. See the report.

## Authors

Izmal Farroukh and Zhongyi Ho, Department of Chemical Engineering, Imperial College London. MIT licence.
