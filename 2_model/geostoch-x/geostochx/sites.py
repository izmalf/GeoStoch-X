"""Geo-X site table, port assignment, transmission inputs and site selection."""
from __future__ import annotations  # allows newer type-hint syntax

import math  # sin, cos, radians for the distance formula
from dataclasses import dataclass, asdict  # a simple record type, and conversion of it to a dict
from pathlib import Path  # file-path handling

import pandas as pd  # tables (CSV files)

from .config import Config  # the settings object

WIND_SUFFIX = "_wind_4MW_GJh.csv"      # GJ/h from one turbine, 8760 hourly rows
SOLAR_SUFFIX = "_solar_1MW_Cameron.csv"  # kW from 1 MW of PV, 8760 hourly rows


@dataclass(frozen=True)  # a fixed record: fields cannot be changed after it is made
class Site:  # everything the model needs to know about one hexagon
    site_id: str  # H3 hexagon index (e.g. 84cf157ffffffff)
    latitude: float  # centre of the hexagon, degrees
    longitude: float  # centre of the hexagon, degrees
    geox_rank: float  # the hexagon's rank in Geo-X (1 = cheapest)
    wind_max_mw: float  # most wind Geo-X allows on the hexagon's available land, MW
    solar_max_mw: float  # most solar Geo-X allows, MW
    port_id: str  # export port the hexagon is connected to
    line_km: float  # length of the transmission line (straight distance x route factor)
    line_loss_fraction: float  # share of power lost on the line
    port_fixed_cost_eur: float  # annual cost of one berth at that port, EUR/yr

    def as_dict(self) -> dict:  # the record as a dictionary (written into report.json)
        return asdict(self)


def haversine_km(lat1, lon1, lat2, lon2) -> float:  # straight-line distance over the Earth's surface
    p1, p2 = math.radians(lat1), math.radians(lat2)  # latitudes in radians
    dp, dl = math.radians(lat2 - lat1), math.radians(lon2 - lon1)  # differences in latitude and longitude
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2  # haversine formula
    return 2 * 6371.0 * math.asin(math.sqrt(a))  # x Earth radius 6371 km = distance in km


def load_site_table(cfg: Config) -> pd.DataFrame:
    """Feasible Geo-X hexagons with the nearest port and line inputs attached."""
    df = pd.read_csv(cfg.path("sites_csv"), dtype={"h3_index": str})  # Geo-X hexagon table (data/geox_sites.csv)
    required = ["h3_index", "feasible", "geox_rank", "wind_max_MW", "solar_max_MW",  # columns the model needs
                "latitude", "longitude"]
    missing = [c for c in required if c not in df.columns]  # any of them absent?
    if missing:
        raise KeyError(f"Site table is missing columns: {missing}")
    df["h3_index"] = df["h3_index"].str.strip()  # remove stray spaces from the IDs
    df = df[df["feasible"].astype(str).str.strip().str.lower() == "true"]  # keep only hexagons Geo-X marks feasible
    df = df.dropna(subset=required).drop_duplicates("h3_index").copy()  # drop rows with gaps and duplicate IDs

    ports = pd.read_csv(cfg.path("ports_csv"))  # candidate export ports (config/ports.csv)
    # Terminal investment (million USD) -> annual EUR per berth, on the plant's cost basis.
    pt = cfg["port_terminal"]  # port settings
    annual_share = cfg.crf + pt["fixed_om_fraction_per_year"]  # share of investment paid per year: CRF + 3 % O&M
    port_cost = (ports.set_index("port_id")["terminal_investment_musd"]  # IEA investment per port, MUSD
                 * pt.get("investment_factor", 1.0) * 1e6 * cfg.eur_per_usd * annual_share)  # x factor x 1e6 x EUR/USD x share = EUR/yr
    tx = cfg["transmission"]  # line settings
    rows = []  # one result row per hexagon
    for r in df.itertuples():  # each hexagon
        options = []  # one option per port
        for p in ports.itertuples():  # each port
            km = haversine_km(r.latitude, r.longitude, p.latitude, p.longitude)  # straight distance
            line_km = km * tx["route_factor"]  # x 1.25, because lines do not run straight
            loss = min(tx["max_loss_fraction"], tx["loss_fraction_per_1000km"] * line_km / 1000.0)  # 5 % per 1000 km, at most 20 %
            options.append((port_annual_cost(cfg, float(port_cost[p.port_id]), line_km, loss),  # annual cost of using this port,
                            p.port_id, km, line_km, loss))  # and its details
        # cheapest port for one berth and one circuit; with equal terminal
        # costs this is the nearest port
        _, port_id, km, line_km, loss = min(options)  # option with the lowest annual cost
        rows.append((port_id, km, line_km, loss, float(port_cost[port_id])))  # keep its details
    extra = pd.DataFrame(rows, index=df.index, columns=[  # the port details as new columns
        "port_id", "port_distance_km", "line_km", "line_loss_fraction", "port_fixed_cost_eur"])
    df = df.join(extra)  # add them to the hexagon table
    return df.sort_values("geox_rank").reset_index(drop=True)  # sorted by Geo-X rank


def port_annual_cost(cfg: Config, terminal_eur: float, line_km: float, loss: float) -> float:
    """Annual cost of reaching one port: terminal (one berth), one line circuit
    and the value of the power lost on a fully used circuit. Used only to
    choose the port; the model then sizes berths and circuits."""
    tx, pt = cfg["transmission"], cfg["port_terminal"]  # line and port settings
    line = (line_km * (cfg.crf_infrastructure * tx["capex_eur_per_km"] + tx["fixed_om_eur_per_km_year"])  # annual line cost per circuit
            + cfg.crf_infrastructure * tx.get("capex_eur_per_circuit", 0.0))  # + optional per-circuit cost (0)
    lost_mwh = loss * tx["circuit_capacity_mw"] * 8760.0  # energy lost a year if one 4000 MW circuit ran full
    return terminal_eur + line + lost_mwh * pt.get("line_loss_value_eur_per_mwh", 0.0)  # terminal + line + losses x 30 EUR/MWh


def site_from_row(row) -> Site:  # turn one row of the hexagon table into a Site record
    return Site(
        site_id=str(row["h3_index"]), latitude=float(row["latitude"]),
        longitude=float(row["longitude"]), geox_rank=float(row["geox_rank"]),
        wind_max_mw=float(row["wind_max_MW"]), solar_max_mw=float(row["solar_max_MW"]),
        port_id=str(row["port_id"]), line_km=float(row["line_km"]),
        line_loss_fraction=float(row["line_loss_fraction"]),
        port_fixed_cost_eur=float(row["port_fixed_cost_eur"]),
    )


def weather_files(cfg: Config, site_id: str) -> tuple[Path, Path]:  # where a hexagon's weather files are
    folder = cfg.path("weather_dir")  # inputs/weather (or inputs/weather/<year>)
    return folder / f"{site_id}{WIND_SUFFIX}", folder / f"{site_id}{SOLAR_SUFFIX}"  # (wind file, solar file)


def has_weather(cfg: Config, site_id: str) -> bool:  # True if both weather files exist
    return all(p.is_file() for p in weather_files(cfg, site_id))


def capacity_factors(cfg: Config, table: pd.DataFrame) -> pd.DataFrame:
    """Mean wind and solar capacity factor of every site that has weather files."""
    rating_gjh = cfg["wind"]["turbine_rating_mw"] * 3.6  # a 4 MW turbine at full power = 14.4 GJ/h
    out = []  # one row per site
    for site_id in table["h3_index"]:  # each hexagon
        if not has_weather(cfg, site_id):  # no weather files yet
            continue  # skip it
        wind, solar = weather_files(cfg, site_id)  # its two files
        out.append({
            "h3_index": site_id,
            "wind_cf": pd.read_csv(wind)["value"].mean() / rating_gjh,  # mean output / full output
            "solar_cf": pd.read_csv(solar)["value"].mean() / 1000.0,  # mean kW per MW / 1000 kW
        })
    return pd.DataFrame(out, columns=["h3_index", "wind_cf", "solar_cf"])  # as a table


def select_sites(cfg: Config, table: pd.DataFrame, cf: pd.DataFrame) -> pd.DataFrame:
    """Run order: Geo-X top sites, strongest solar, strongest wind, then the rest.

    The first three groups are the guaranteed shortlist. Only sites that can host
    the technology (non-zero Geo-X ceiling) count as strong solar or strong wind.
    """
    sel = cfg["selection"]  # how many sites per group (10 each)
    df = table.merge(cf, on="h3_index", how="left")  # add capacity factors to the hexagon table
    df["selection_group"] = "remaining"  # every site starts in "remaining"
    top = df.nsmallest(sel["top_geox_rank"], "geox_rank").index  # the 10 best Geo-X ranks
    df.loc[top, "selection_group"] = "geox_top"  # mark them
    for column, ceiling, group, n in (  # then the two weather groups:
        ("solar_cf", "solar_max_MW", "strong_solar", sel["strong_solar"]),  # 10 highest solar capacity factors
        ("wind_cf", "wind_max_MW", "strong_wind", sel["strong_wind"]),  # 10 highest wind capacity factors
    ):
        pool = df[(df["selection_group"] == "remaining") & (df[ceiling] > 0)]  # not yet chosen, and can host it
        picks = pool.dropna(subset=[column]).nlargest(n, column).index  # the n strongest
        df.loc[picks, "selection_group"] = group  # mark them
    order = {"geox_top": 0, "strong_solar": 1, "strong_wind": 2, "remaining": 3}  # group run order
    df["run_order_group"] = df["selection_group"].map(order)  # temporary sort column
    df = df.sort_values(["run_order_group", "geox_rank"]).drop(columns="run_order_group")  # by group, then Geo-X rank
    df["weather_available"] = [has_weather(cfg, s) for s in df["h3_index"]]  # whether each can be run yet
    return df.reset_index(drop=True)  # the ordered site list
