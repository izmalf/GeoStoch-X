# GeoStoch-X

**Integrated Geospatial and Stochastic Optimisation of Green Hydrogen Export Hubs**

GeoStoch-X is an open-source modelling framework that integrates geospatial screening and multistage stochastic optimisation to investigate the combined effects of spatial heterogeneity and renewable generation uncertainty on hydrogen export costs, optimal system designs and candidate site rankings.

The framework combines site-specific renewable generation profiles and land constraints from [Geo-X](https://github.com/ClimateCompatibleGrowth/Geo-X) with an adapted stochastic optimisation model, [StochasticModel](https://github.com/cja119/stochasticmodel), incorporating electricity transmission, port-side electrolysis, hydrogen compression and storage, ammonia synthesis, terminal storage and vessel loading.

Using Chile as an illustrative case study, GeoStoch-X is designed to support national-scale assessments of renewable-powered hydrogen export hubs across different geographical regions.

## Chile case study: Key findings
GeoStoch-X was applied to 439 candidate H3 hexagons across Chile, with nine weather samples per site (random seeds 1, 101 and 201 for each of the 2021, 2022 and 2023 weather years), resulting in 3,951 optimisation problems.

Of the 439 candidate sites, 405 obtained solutions across all nine weather samples and were ranked by their mean levelised cost of hydrogen (LCOH).

| Metric | Result |
|---|---:|
| Candidate sites | 439 |
| Ranked sites | 405 |
| Weather samples per site | 9 |
| Total optimisation problems | 3,951 |
| Lowest export LCOH | EUR 5.04/kg H2-eq |
| Median export LCOH | EUR 11.85/kg H2-eq |
| Lowest solar-dominated LCOH | EUR 10.40/kg H2-eq |
| Median wind-dominated LCOH | EUR 6.66/kg H2-eq |
| Median solar-dominated LCOH | EUR 11.54/kg H2-eq |
| Rank correlation across weather samples | 0.91–0.99 |
| Rank correlation with Geo-X | 0.90 |

The results identify wind-dominated southern Chile as the most economically attractive region for green ammonia exports. Regional rankings remain relatively robust across weather samples, while the ordering of individual leading sites is sensitive to meteorological sampling.

Export costs are expressed on a hydrogen-equivalent mass basis (H2-eq), with the system boundary starting from renewable electricity generation to ammonia vessel loading, excluding maritime transport and importer-side operations.

## Modelling workflow

GeoStoch-X comprises three computational stages:

| Step | Directory | Purpose |
|---|---|---|
| 1. Geospatial preprocessing | [1_preprocessing](1_preprocessing/README.md) | Generate candidate hexagons, land-based capacity limits and renewable generation profiles |
| 2. Multistage stochastic optimisation | [2_model](2_model/README.md) | Optimise equipment capacities and hourly operations for each site and weather sample |
| 3. Spatial post-processing | This page | Aggregate results, rank candidate sites and reproduce tables and figures |

## Installations

### Requirements
- Conda
- Python environment specified in `environment.yml`
- A valid [Gurobi licence](https://www.gurobi.com/academia/) for Stage 2 only

Create and activate the computational environment from the repository root:
```bash
conda env create -f environment.yml
conda activate geostochx
pip install --no-deps -e .
```

## Reproduce the research results

### Stage 1: Geospatial preprocessing

See [1_preprocessing](1_preprocessing/README.md) for instructions on rebuilding the geospatial inputs or applying the framework to another country or weather year.

### Stage 2: Stochastic optimisation

See [2_model](2_model/README.md) for instructions on solving individual sites and reproducing the optimisation runs.

### Stage 3: Rebuilding tables and figures

The reported tables and figures can be reconstructed from the existing results within minutes, without requiring a Gurobi licence.

From the repository root, run:

```bash
cd 2_model/geostoch-x
python scripts/run_bundle.py
python scripts/lcoh_bridge.py
python scripts/lcoh_aldren_costs.py
python scripts/final_results.py --runs 2021:1,101,201 2022:1,101,201 2023:1,101,201
python scripts/final_ridge_flowsheet.py --runs 2021:1,101,201 2022:1,101,201 2023:1,101,201
python scripts/fig_tree.py
```

General outputs are stored in: `2_model/geostoch-x/results/summary/final`.

The versions used in the research report are in: `results/final`.

### Research outputs - TO UPDATE
| Report item | Description | Output file(s) |
|---|---|---|
| Figure 1 | GeoStoch-X modelling framework | `fig_concept.png` |
| Figure 2 | Export hub configuration and system boundary | `fig_flowsheet.png` |
| Figure 3 | Multistage stochastic scenario tree | `fig_tree.png` |
| Figure 4 | Spatial distribution of export costs | `fig_map.png`, `sites.csv` |
| Figure 5 | Component-level LCOH breakdown | `fig_costs.png` |
| Figure 6 | LCOH variability across weather samples | `fig_ridge.png` |
| Figure 7 | Comparison with deterministic Geo-X results | `fig_geox.png` |
| Figure 8 | Cost sensitivity and repricing | `fig_bridge.png`, `lcoh_bridge.csv`, `lcoh_aldren_costs.csv` |
| Table 6 | Optimal system designs at the ten lowest-cost sites | `top10.csv` |
| Numerical results | Additional statistics reported in the text | `numbers.json` |
| Infeasibility analysis | Assessment of unsuccessful optimisation runs | `infeasible_proof_2w.csv` |
| Synthesis capacity | Ammonia synthesis train sizing analysis | `train_size_test.csv` |

## Research contributions

GeoStoch-X builds upon the geospatial modelling capabilities of Geo-X and the multistage stochastic optimisation architecture of StochasticModel.

The principal adaptations and extensions include:

- Integration of site-specific renewable generation profiles and land-based capacity constraints.
- Geographical port assignment and electricity transmission modelling.
- Extension of stochastic weather stages from 168 to 336 hours.
- Modification of the weather scenario-generation procedure.
- Adaptation of compressor sizing and storage inventory constraints.
- Integration of ammonia terminal storage and periodic vessel loading.
- National-scale assessment of export costs and optimal system configurations.
- Analysis of site-ranking sensitivity across weather samples.

For transparency and reproducibility, the inherited components and model modifications are documented separately:

| Documentation | Description |
|---|---|
| [NOTICE.md](NOTICE.md) | Software attribution and licensing |
| [model_changes.md](2_model/geostoch-x/docs/model_changes.md) | Model modifications and methodological rationale |
| [references.md](2_model/geostoch-x/docs/references.md) | Sources of modelling parameters and assumptions |
| `1_preprocessing/patches` | Modifications to geospatial preprocessing |
| `2_model/patches` | Modifications to the parent optimisation model |

## Parent framework and references

- **Geo-X:** Sanchez-Lopez et al. (2026). SoftwareX, 34, 102712.
- **GeoH2:** Halloran et al. (2024). MethodsX, 12, 102660.
- **Multistage stochastic optimisation:** Aldren, Shah and Hawkes (2025). Systems and Control Transactions, 4, 863–868.
- **Hydrogen export system formulation:** Aldren, Shah and Hawkes (2025). Cell Reports Sustainability, 2, 100342.
- **Fractional optimisation:** Dinkelbach (1967). Management Science, 13, 492–498.

Detailed parameter references are provided in [references.md](2_model/geostoch-x/docs/references.md).

## Assumptions and limitations

The baseline configuration adopts the following modelling assumptions:

| Category | Assumption or limitation |
|---|---|
| Renewable generation | Onshore wind and solar only |
| Wind resource assessment | ERA5-derived profiles without explicit wind farm wake losses |
| Land availability | Steep slopes and protected areas are not excluded |
| Electricity supply | Islanded operation without grid imports or battery storage |
| Weather uncertainty | Four 336-hour stages per scenario path, spanning eight weeks |
| Ammonia synthesis | Continuous operation subject to minimum throughput and ramping constraints |
| Port infrastructure | Predetermined port assignment and weekly vessel-loading schedule |
| Economic assumptions | Fixed technology costs under baseline assumptions |
| Export boundary | Renewable generation to vessel loading |
| Investment uncertainty | Equipment capacities are optimised independently for each weather sample |

The framework is intended for national-scale techno-economic screening rather than detailed site engineering or investment appraisal. Further site-specific assessment is required before identifying individual locations for development.

Mean system designs summarise independently optimised weather samples and have not themselves been optimised or validated as fixed designs across all samples.

Further discussion of the modelling assumptions, limitations and future research directions is provided in the research report.

## Authors

Izmal Farroukh and Zhongyi Ho, Department of Chemical Engineering, Imperial College London, United Kingdom.

## Licence

GeoStoch-X is distributed under the MIT licence. Attribution and licensing information for inherited software components is provided in [NOTICE.md](NOTICE.md).
