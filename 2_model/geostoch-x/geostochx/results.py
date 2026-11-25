"""Collect site reports into one table, a GeoJSON and the LCOH map."""
from __future__ import annotations  # allows newer type-hint syntax

import json  # read report.json files and write GeoJSON
from pathlib import Path  # file-path handling

import pandas as pd  # tables

from .config import Config  # the settings object

# One-hue sequential ramp, light = low cost, dark = high cost.
RAMP = ["#cde2fb", "#9ec5f4", "#6da7ec", "#3987e5", "#256abf", "#184f95", "#0d366b"]
SURFACE, INK, MUTED, NO_RESULT = "#fcfcfb", "#1a1a19", "#6b6b68", "#e4e3df"  # background, text, axis text, not-run grey
BEST = "#d95f02"  # outline colour for the cheapest hexagon


def collect(cfg: Config, mode: str | None = None) -> pd.DataFrame:
    """One row per solved or failed site for the given mode (default: config mode)."""
    mode = mode or cfg.mode_label()  # run name, e.g. STOCH3x3repmean
    rows = []  # one row per site
    for path in sorted((cfg.path("results_dir") / "sites").glob("*/report.json")):  # every site report
        report = json.loads(path.read_text(encoding="utf-8"))  # read it
        if report.get("mode") != mode or report.get("model_version") != cfg.model_version:  # other run or older model
            continue  # skip it
        for key in ("cost_breakdown_eur_per_kg_h2eq",):  # the per-kg cost breakdown (a nested dict)
            for name, amount in (report.get(key) or {}).items():  # each item
                report[f"eur_per_kg_{name}"] = amount  # becomes its own column, e.g. eur_per_kg_wind
        rows.append({k: v for k, v in report.items() if not isinstance(v, (dict, list))})  # keep the simple values
    table = pd.DataFrame(rows)  # all sites as a table
    if not table.empty and "lcoh_eur_per_kg_h2eq" in table:  # if any LCOH is present
        table = table.sort_values("lcoh_eur_per_kg_h2eq", na_position="last")  # cheapest first, failed last
        table.insert(0, "geostochx_rank", table["lcoh_eur_per_kg_h2eq"].rank(method="first"))  # rank 1 = cheapest
    return table.reset_index(drop=True)


def hexagon_ring(site_id: str) -> list[list[float]]:  # the hexagon's outline as [lon, lat] points
    import h3  # H3 hexagon library

    ring = [[lon, lat] for lat, lon in h3.cell_to_boundary(site_id)]  # six corners
    return ring + ring[:1]  # repeat the first corner to close the shape


def write_outputs(cfg: Config, table: pd.DataFrame, all_sites: pd.DataFrame, mode: str) -> dict:
    folder = cfg.path("results_dir") / "summary"  # results/summary
    folder.mkdir(parents=True, exist_ok=True)
    paths = {"csv": folder / f"lcoh_sites_{mode}.csv",  # the three output files
             "geojson": folder / f"lcoh_sites_{mode}.geojson",
             "map": folder / f"lcoh_map_{mode}.png"}
    table.to_csv(paths["csv"], index=False)  # 1. the table
    solved = table[table["status"] == "solved"].set_index("site_id") if not table.empty else table  # solved sites only
    features = []  # one map feature per hexagon
    for row in all_sites.itertuples():  # every feasible hexagon (run or not)
        properties = {"h3_index": row.h3_index, "geox_rank": row.geox_rank,  # basic details
                      "port_id": row.port_id, "status": "not_run"}
        if len(solved) and row.h3_index in solved.index:  # solved: add its results
            record = solved.loc[row.h3_index]
            properties.update({k: (None if pd.isna(v) else v) for k, v in record.items()  # numbers and text only
                               if isinstance(v, (int, float, str))})
        features.append({"type": "Feature", "properties": properties,  # a GeoJSON feature
                         "geometry": {"type": "Polygon",
                                      "coordinates": [hexagon_ring(row.h3_index)]}})
    paths["geojson"].write_text(  # 2. the GeoJSON (opens in QGIS)
        json.dumps({"type": "FeatureCollection", "features": features}), encoding="utf-8")
    draw_map(features, pd.read_csv(cfg.path("ports_csv")), paths["map"], mode)  # 3. the PNG map
    return paths


def draw_map(features: list[dict], ports: pd.DataFrame, path: Path, mode: str) -> None:
    import matplotlib  # plotting
    matplotlib.use("Agg")  # draw to a file, no window
    import matplotlib.pyplot as plt
    from matplotlib.collections import PolyCollection  # many polygons drawn at once
    from matplotlib.colors import LinearSegmentedColormap, Normalize  # colour scale

    done = [f for f in features if f["properties"].get("lcoh_eur_per_kg_h2eq") is not None]  # hexagons with an LCOH
    rest = [f for f in features if f not in done]  # hexagons without
    ring = lambda f: f["geometry"]["coordinates"][0]  # a feature's outline
    xs = [x for f in features for x, _ in ring(f)]  # all longitudes
    ys = [y for f in features for _, y in ring(f)]  # all latitudes
    height = 11.0  # figure height, inches
    width = max(4.2, height * (max(xs) - min(xs)) / (max(ys) - min(ys)) * 0.8 + 2.4)  # width from the map's shape
    fig, ax = plt.subplots(figsize=(width, height), facecolor=SURFACE)  # new figure
    ax.set_facecolor(SURFACE)
    ax.add_collection(PolyCollection([ring(f) for f in rest], facecolors=NO_RESULT,  # unrun hexagons in grey
                                     edgecolors=SURFACE, linewidths=0.4))
    if done:  # some hexagons solved
        values = [f["properties"]["lcoh_eur_per_kg_h2eq"] for f in done]  # their LCOH
        cmap = LinearSegmentedColormap.from_list("lcoh", RAMP)  # light-to-dark blue scale
        norm = Normalize(min(values), max(values) if max(values) > min(values) else min(values) + 1)  # cheapest = light
        shapes = PolyCollection([ring(f) for f in done], array=values, cmap=cmap, norm=norm,  # coloured hexagons
                                edgecolors=SURFACE, linewidths=0.4)
        ax.add_collection(shapes)
        bar = fig.colorbar(shapes, ax=ax, fraction=0.05, pad=0.03, shrink=0.5)  # colour key
        bar.set_label("Cost of hydrogen loaded as NH3 (EUR per kg H2)", color=INK)
        bar.outline.set_visible(False)
        best = min(done, key=lambda f: f["properties"]["lcoh_eur_per_kg_h2eq"])  # cheapest hexagon
        ax.add_collection(PolyCollection([ring(best)], facecolors="none", edgecolors=BEST,  # outlined in orange
                                         linewidths=1.8))
        bx = sum(x for x, _ in ring(best)[:-1]) / 6  # its centre (mean of the six corners)
        by = sum(y for _, y in ring(best)[:-1]) / 6
        ax.annotate(f"Lowest: {min(values):.2f}", (bx, by), xytext=(14, 14),  # label with its LCOH
                    textcoords="offset points", color=INK, fontsize=9,
                    arrowprops={"arrowstyle": "-", "color": BEST, "lw": 1})
    for port in ports.itertuples():  # each port
        ax.plot(port.longitude, port.latitude, marker="^", color=INK, markersize=8,  # a triangle marker
                markeredgecolor=SURFACE, markeredgewidth=1.2, linestyle="none")
        ax.annotate(port.port_name.replace("_", " "), (port.longitude, port.latitude),  # and its name
                    xytext=(8, -3), textcoords="offset points", color=INK, fontsize=9)
    ax.set_xlim(min(xs) - 0.5, max(xs) + 4.5)  # map extent (extra room on the right for port names)
    ax.set_ylim(min(ys) - 0.5, max(ys) + 0.5)
    ax.set_aspect(1.25)  # stretch so Chile's shape looks right at its latitude
    ax.set_title(f"GeoStoch-X export-hub cost by hexagon ({mode})\n"
                 f"{len(done)} of {len(features)} feasible hexagons solved; grey = not run",
                 loc="left", color=INK, fontsize=11)
    ax.tick_params(colors=MUTED, labelsize=8, length=0)  # quiet axis labels
    ax.set_xlabel("Longitude", color=MUTED, fontsize=8)
    ax.set_ylabel("Latitude", color=MUTED, fontsize=8)
    for spine in ax.spines.values():  # no box around the map
        spine.set_visible(False)
    fig.savefig(path, dpi=200, bbox_inches="tight", facecolor=SURFACE)  # save the PNG
    plt.close(fig)  # free the memory
