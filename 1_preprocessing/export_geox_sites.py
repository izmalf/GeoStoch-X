"""Geo-X result -> site table of GeoStoch-X (compare with 2_model/geostoch-x/data/geox_sites.csv).

    python export_geox_sites.py geo-x_results/hex_total_cost_CL_2023_hydrogen.geojson geox_sites.csv

Costs are in EUR, as in Geo-X. Rank 1 = lowest delivered cost to Mejillones (Geo-X boundary). wind = 4 MW turbines,
solar = 1 MW units that fit on the land left after exclusions.
"""
import sys
import geopandas as gpd
import pandas as pd

SRC, DST = sys.argv[1:3]
PORT = "Mejillones_Angamos"
g = gpd.read_file(SRC)
g = g.to_crs(4326) if g.crs is not None and g.crs.to_epsg() != 4326 else g


def num(column):
    return pd.to_numeric(g[column], errors="coerce")


prod, low = num(f"{PORT} production cost"), num(f"{PORT} lowest cost")
pt = g.geometry.representative_point()
t = pd.DataFrame({"h3_index": g.h3_index.astype(str), "country": "CL",
                  "feasible": prod.gt(0) & low.gt(0) & prod.lt(float("inf")) & low.lt(float("inf")),
                  "geox_production_lcoh_eur_per_kgH2": prod, "geox_lowest_delivered_cost_to_mejillones_eur_per_kgH2": low,
                  "wind_max_MW": num("wind") * 4.0, "solar_max_MW": num("solar") * 1.0, "longitude": pt.x, "latitude": pt.y})
ok = t[t.feasible].sort_values(["geox_lowest_delivered_cost_to_mejillones_eur_per_kgH2", "h3_index"], kind="mergesort")
t["geox_rank"] = pd.Series(range(1, len(ok) + 1), index=ok.index, dtype="Int64")
t.sort_values("geox_rank", na_position="last").to_csv(DST, index=False)
print(len(t), "hexagons,", int(t.feasible.sum()), "feasible")
