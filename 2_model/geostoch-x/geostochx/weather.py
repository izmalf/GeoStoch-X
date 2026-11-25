"""Hourly wind and solar profiles for Geo-X hexagons, from the Geo-X ERA5 cutout.

Run this in the Geo-X environment (it needs atlite and geopandas). Output per
hexagon, in the format StochasticModel reads:

    <h3>_wind_4MW_GJh.csv        GJ/h from one turbine
    <h3>_solar_1MW_Cameron.csv   kW from 1 MW of PV
"""
from __future__ import annotations  # allows newer type-hint syntax

from pathlib import Path  # file-path handling

import pandas as pd  # tables and CSV files

from .config import Config, GJ_PER_MWH  # settings object; 3.6 GJ per MWh
from .sites import SOLAR_SUFFIX, WIND_SUFFIX, has_weather, load_site_table  # file names and the site table

TURBINE = "NREL_ReferenceTurbine_2020ATB_4MW"   # Geo-X config.yaml
PANEL = "CSi"  # crystalline-silicon PV panel model in atlite (as in Geo-X)
HOURS = 8760  # hours in a (non-leap) year


def hexagon_shapes(site_ids, hexagons_file=None):
    """Hexagon polygons, from a Geo-X GeoJSON if given, otherwise from H3."""
    import geopandas as gpd  # geographic tables

    if hexagons_file:  # use the Geo-X hexagon file
        shapes = gpd.read_file(hexagons_file)  # read it
        if "h3_index" not in shapes.columns:  # must have the hexagon IDs
            raise KeyError(f"{hexagons_file} has no h3_index column")
        shapes = shapes.to_crs(4326) if shapes.crs and shapes.crs.to_epsg() != 4326 else shapes  # use latitude/longitude
        shapes = shapes.set_index(shapes["h3_index"].astype(str))[["geometry"]]  # index by hexagon ID, keep the shapes
        missing = [s for s in site_ids if s not in shapes.index]  # requested hexagons not in the file?
        if missing:
            raise KeyError(f"{len(missing)} sites are absent from {hexagons_file}: {missing[:5]}")
        return shapes.loc[list(site_ids)]  # the requested shapes
    import h3  # otherwise draw each hexagon from its H3 ID
    from shapely.geometry import Polygon  # polygon type

    polygons = [Polygon([(lon, lat) for lat, lon in h3.cell_to_boundary(s)]) for s in site_ids]  # six corners per hexagon
    return gpd.GeoDataFrame(geometry=polygons, index=pd.Index(site_ids, name="h3_index"),  # as a geographic table
                            crs="EPSG:4326")


def prepare_cutout(year: int, hexagons_file, out_file, tmpdir) -> None:
    """Download one year of ERA5 into an atlite cutout, as Geo-X does.

    Same steps as Geo-X src/prep/get_weather_data.py (rule get_weather_data):
    the bounding box of the Geo-X hexagons, module era5, 1 January to
    31 December, monthly CDS requests. Needs a CDS API key (~/.cdsapirc).
    """
    import logging  # progress messages

    import atlite  # weather-to-power conversion library used by Geo-X
    import geopandas as gpd  # geographic tables

    logging.basicConfig(level=logging.INFO)  # show atlite's progress
    hexagons = gpd.read_file(hexagons_file)  # all Geo-X hexagons
    if hexagons.crs is None:  # no coordinate system stated
        hexagons = hexagons.set_crs(epsg=4326)  # assume latitude/longitude
    elif hexagons.crs.to_epsg() != 4326:  # another system
        hexagons = hexagons.to_crs(epsg=4326)  # convert to latitude/longitude
    bounds = hexagons.geometry.bounds  # each hexagon's bounding box
    min_lon, min_lat = bounds[["minx", "miny"]].min()  # south-west corner of all hexagons
    max_lon, max_lat = bounds[["maxx", "maxy"]].max()  # north-east corner
    Path(out_file).parent.mkdir(parents=True, exist_ok=True)  # create the output folder
    Path(tmpdir).mkdir(parents=True, exist_ok=True)  # and the temporary download folder
    cutout = atlite.Cutout(path=str(out_file), module="era5",  # an ERA5 cutout covering
                           x=slice(min_lon, max_lon), y=slice(min_lat, max_lat),  # that box
                           time=slice(f"{year}-01-01", f"{year}-12-31"))  # for that year
    cutout.prepare(tmpdir=str(tmpdir), monthly_requests=True)  # download it, one month per request


def _per_unit(data_array, site_ids):
    """atlite result -> DataFrame with one column per hexagon.

    In leap years 29 February is dropped, so every year has 8760 hours and
    the same 52 weeks.
    """
    other = [dim for dim in data_array.dims if dim != "time"]  # the non-time dimension (the hexagons)
    if len(other) != 1:  # expect exactly one
        raise RuntimeError(f"Unexpected atlite dimensions: {data_array.dims}")
    times = pd.DatetimeIndex(data_array["time"].values)  # the timestamps
    data_array = data_array.isel(time=~((times.month == 2) & (times.day == 29)))  # drop 29 February
    values = data_array.transpose("time", other[0]).to_numpy().astype(float)  # hours x hexagons array
    if values.shape != (HOURS, len(site_ids)):  # must be 8760 rows, one column per hexagon
        raise RuntimeError(f"Expected {(HOURS, len(site_ids))} values, got {values.shape}")
    return pd.DataFrame(values, columns=list(site_ids))  # as a table


def generate_weather(cfg: Config, cutout_file, site_ids=None, hexagons_file=None,
                     batch_size: int = 40) -> list[str]:
    """Write profiles for every listed site that does not have them yet."""
    import atlite  # weather-to-power library

    table = load_site_table(cfg)  # all feasible hexagons
    wanted = list(site_ids) if site_ids is not None else list(table["h3_index"])  # requested sites, or all
    todo = [s for s in wanted if not has_weather(cfg, s)]  # those without files yet
    folder = cfg.path("weather_dir")  # where the files go
    folder.mkdir(parents=True, exist_ok=True)
    print(f"{len(wanted) - len(todo)} sites already have weather; generating {len(todo)}.")
    if not todo:  # nothing to do
        return []
    cutout = atlite.Cutout(str(cutout_file))  # open the ERA5 cutout
    layout = cutout.uniform_layout()  # equal capacity in every weather cell (gives per-unit output)
    rating_mw = cfg["wind"]["turbine_rating_mw"]  # 4 MW
    done = []  # sites written
    for start in range(0, len(todo), batch_size):  # 40 sites at a time (limits memory)
        batch = todo[start:start + batch_size]  # this batch
        shapes = hexagon_shapes(batch, hexagons_file)  # their polygons
        wind = _per_unit(cutout.wind(turbine=TURBINE, layout=layout, shapes=shapes,  # wind output per unit of capacity,
                                     per_unit=True), batch)  # averaged over each hexagon
        solar = _per_unit(cutout.pv(panel=PANEL, orientation="latitude_optimal", layout=layout,  # PV output per unit,
                                    shapes=shapes, per_unit=True), batch)  # panels tilted at the optimal angle for the latitude
        for site_id in batch:  # each hexagon
            profiles = {
                WIND_SUFFIX: wind[site_id] * rating_mw * GJ_PER_MWH,  # per unit x 4 MW x 3.6 = GJ/h from one turbine
                SOLAR_SUFFIX: solar[site_id] * 1000.0,  # per unit x 1000 = kW from 1 MW of PV
            }
            for suffix, series in profiles.items():  # wind, then solar
                if series.isna().any() or series.min() < -1e-9:  # no gaps or negative values allowed
                    raise RuntimeError(f"{site_id}: invalid values in {suffix} profile")
                pd.DataFrame({"time": range(HOURS), "value": series.clip(lower=0).to_numpy()}  # columns time, value
                             ).to_csv(folder / f"{site_id}{suffix}", index=False)  # write the file
            done.append(site_id)
        print(f"  {len(done)}/{len(todo)} written")  # progress
    return done
