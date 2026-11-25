# 1. Preprocessing

Turns open data into the site table and weather that the model reads. It uses Geo-X, which is not copied here: get it
at the commit we used and apply our patch. The outputs are already in this repository, so you can skip this step.
`$HERE` below is this folder.

## 1.1 Hexagons and land limits (Geo-X-data-prep)

```bash
git clone --recurse-submodules https://github.com/ClimateCompatibleGrowth/Geo-X-data-prep.git
cd Geo-X-data-prep && git checkout 1c0fb9d && git apply --ignore-whitespace $HERE/patches/geo-x-data-prep.patch
```

Follow that repository's README for Chile (code CL), H3 resolution 4 (`geo-x_inputs/Chile_config.yml` is the SPIDER
setting). We did not run the optional slope exclusion. Output: `geo-x_inputs/data/CL/hex_final_CL.geojson` (445 hexagons).

## 1.2 Geo-X run (2023)

```bash
git clone https://github.com/ClimateCompatibleGrowth/Geo-X.git
cd Geo-X && git checkout ca25b40 && git apply --ignore-whitespace $HERE/patches/geo-x.patch
cp -r $HERE/geo-x_inputs/parameters $HERE/geo-x_inputs/data .
snakemake -j 1 run_weather
snakemake -j 2 optimise_all
```

This needs a Copernicus CDS key and a solver (see Geo-X). Chile, hydrogen, constant demand of 110 kt H2 a year at
Mejillones, 6% and 20 years. Output: `geo-x_results/hex_total_cost_CL_2023_hydrogen.geojson`; 439 of 445 hexagons solve.
Geo-X's costs are used only for the run order and for the comparison in the report.

## 1.3 Site table

```bash
python export_geox_sites.py geo-x_results/hex_total_cost_CL_2023_hydrogen.geojson geox_sites.csv
```

Compare with `2_model/geostoch-x/data/geox_sites.csv`, which also keeps Geo-X's distances.

## 1.4 Weather profiles

In the Geo-X environment (atlite 0.3.0), from `2_model/geostoch-x`:

```bash
python -m geostochx weather --cutout <Geo-X>/cutouts/CL_2023.nc --hexagons <Geo-X>/data/CL/hex_final_CL.geojson
python -m geostochx --weather-year 2022 cutout
python -m geostochx --weather-year 2022 weather
```

`cutout` downloads ERA5 as Geo-X does; set its folders under `weather:` in `config/geostoch_x.yaml`. There are two files
per site and year: GJ/h of one 4 MW turbine, and kW of 1 MW of solar, for 8,760 hours (29 February dropped).
