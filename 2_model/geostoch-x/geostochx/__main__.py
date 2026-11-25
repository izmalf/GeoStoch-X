"""Command line: python -m geostochx <command>   (run from the geostoch-x folder)

    sites     list feasible hexagons with their port and line inputs
    weather   generate missing weather profiles (Geo-X environment)
    select    rank sites into the run order and write the shortlist
    run       build and solve sites (StochasticModel environment)
    paths     wait-and-see: deterministic runs on every path of the stochastic tree
    map       collect reports into a table, GeoJSON and LCOH map
"""
# A typical run:  python -m geostochx --seed 3 --tag x --set tree.sampling=random run --sites config/shortlist_rule_30.csv
# Options before the command (--seed, --set, --tag ...) change the config; options after it belong to the command.
from __future__ import annotations  # allows newer type-hint syntax

import argparse  # reads the command-line options
import time  # measure run times

import pandas as pd  # tables and CSV files

from .config import load_config  # reads geostoch_x.yaml


def _selection(cfg):  # all feasible sites in run order, with their selection group
    from .sites import capacity_factors, load_site_table, select_sites
    table = load_site_table(cfg)  # feasible hexagons with ports and lines
    return select_sites(cfg, table, capacity_factors(cfg, table))  # grouped and ordered


def _resolve_sites(cfg, spec: str) -> pd.DataFrame:  # turn the --sites text into a list of site rows
    order = _selection(cfg)  # all sites in run order
    if spec == "all":  # every feasible hexagon
        return order
    if spec == "shortlist":  # the 30 sites of the three selection groups
        return order[order["selection_group"] != "remaining"]
    if spec.endswith(".csv"):  # a CSV file with an h3_index column
        ids = pd.read_csv(spec, dtype=str)["h3_index"].str.strip().tolist()
    else:  # comma-separated hexagon IDs
        ids = [s.strip() for s in spec.split(",") if s.strip()]
    unknown = [s for s in ids if s not in set(order["h3_index"])]  # IDs that are not feasible sites
    if unknown:
        raise SystemExit(f"Not feasible Geo-X sites: {unknown}")
    return order[order["h3_index"].isin(ids)]  # the requested sites, in run order


def _part(sites: pd.DataFrame, part: str | None) -> pd.DataFrame:
    """--part i/n: every n-th site from the i-th, so n processes share one list."""
    if not part:  # no --part: all sites
        return sites
    index, count = (int(x) for x in part.split("/"))  # "2/3" -> 2, 3
    if not 1 <= index <= count:
        raise SystemExit("--part must be i/n with 1 <= i <= n")
    return sites.iloc[index - 1::count]  # rows i-1, i-1+n, i-1+2n, ...


CLAIM_STALE_S = 6 * 3600   # longer than any site's time budget (4 h)


def _claim(folder) -> bool:
    """Create folder/.claim atomically; False if another process holds it.

    Lets several `run` processes share one site list: each solves the next
    unclaimed site. A claim older than CLAIM_STALE_S is from a process that
    was stopped, and is taken over.
    """
    import os  # low-level file operations
    folder.mkdir(parents=True, exist_ok=True)  # make sure the site folder exists
    lock = folder / ".claim"  # the claim file
    try:
        os.close(os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY))  # create it; fails if it already exists
        return True  # we created it: this process owns the site
    except FileExistsError:  # another process created it first
        try:
            if time.time() - lock.stat().st_mtime > CLAIM_STALE_S:  # older than 6 h: its process has died
                lock.touch()  # take it over
                return True
        except FileNotFoundError:  # it was deleted while we looked
            return _claim(folder)  # try again
        return False  # someone else is working on it


def _current_status(cfg, report_path):
    """Status of a report written by the current model version, else None."""
    import json
    report = json.loads(report_path.read_text(encoding="utf-8"))  # read report.json
    return report.get("status") if report.get("model_version") == cfg.model_version else None  # old versions count as missing


def cmd_sites(cfg, args):  # "sites": write the table of feasible hexagons
    from .sites import load_site_table
    table = load_site_table(cfg)  # hexagons with ports and lines
    out = cfg.path("results_dir") / "summary" / "site_inputs.csv"  # output file
    out.parent.mkdir(parents=True, exist_ok=True)
    table.to_csv(out, index=False)  # write it
    print(f"{len(table)} feasible hexagons; ports: {table['port_id'].value_counts().to_dict()}")  # summary
    print(f"Wrote {out}")


def _weather_file(cfg, key, given):  # path of the cutout or hexagon file
    from .config import ROOT
    if given:  # given on the command line
        return given
    path = cfg["weather"][key].format(year=cfg.weather_year)  # from the config, with the year filled in
    return str((ROOT / path).resolve())  # as a full path


def cmd_cutout(cfg, args):  # "cutout": download ERA5 weather for a year
    from .weather import prepare_cutout
    out = _weather_file(cfg, "cutout", args.out)  # where to save it
    print(f"ERA5 cutout for {cfg.weather_year} -> {out}")
    prepare_cutout(cfg.weather_year, _weather_file(cfg, "hexagons", args.hexagons), out,  # download
                   args.tmpdir or f"{out}.tmp")


def cmd_weather(cfg, args):  # "weather": write hourly wind and solar files from the cutout
    from .weather import generate_weather
    ids = None if args.sites == "all" else [s.strip() for s in args.sites.split(",")]  # which sites
    generate_weather(cfg, _weather_file(cfg, "cutout", args.cutout), ids,  # generate the missing files
                     _weather_file(cfg, "hexagons", args.hexagons), args.batch_size)


def cmd_select(cfg, args):  # "select": write the run order and selection groups
    order = _selection(cfg)  # sites in run order
    out = cfg.path("results_dir") / "summary" / "site_run_order.csv"  # output file
    out.parent.mkdir(parents=True, exist_ok=True)
    order.to_csv(out, index=False)  # write it
    print(order["selection_group"].value_counts().to_string())  # sites per group
    missing = int((~order["weather_available"]).sum())  # sites without weather files
    if missing:
        print(f"{missing} sites have no weather files yet; strong-solar and strong-wind "
              "groups only consider sites with weather.")
    print(f"Wrote {out}")


def cmd_run(cfg, args):  # "run": build and solve each site
    import json
    from .sites import site_from_row
    from .solve import run_site, site_folder
    sites = _part(_resolve_sites(cfg, args.sites), args.part)  # the sites this process may solve
    if args.reverse:
        sites = sites.iloc[::-1]     # from the end: another machine can share the year
    budget = args.max_hours * 3600 if args.max_hours else None  # optional time budget, seconds
    started, durations, counts = time.time(), [], {}  # clock, site times, outcome counts
    for position, (_, row) in enumerate(sites.iterrows(), 1):  # each site, numbered from 1
        site = site_from_row(row)  # as a Site record
        report_path = site_folder(cfg, site.site_id) / "report.json"  # its report
        if report_path.exists() and not args.force:  # already run (and no --force)
            previous = _current_status(cfg, report_path)  # its status with the current model version
            if previous == "solved" or (previous == "built" and args.build_only):  # nothing to do
                counts["skipped"] = counts.get("skipped", 0) + 1
                continue
        if not row["weather_available"]:  # no weather files
            counts["no_weather"] = counts.get("no_weather", 0) + 1
            continue
        if budget and durations:  # a time budget is set
            average = sum(durations) / len(durations)  # mean time per site so far
            if time.time() - started + average > budget:  # the next site would overrun
                print(f"Stopping: time budget reached after {position - 1} of {len(sites)} sites.")
                break
        folder = report_path.parent  # the site's results folder
        if not _claim(folder):  # another process is solving it
            counts["claimed_elsewhere"] = counts.get("claimed_elsewhere", 0) + 1
            continue
        if report_path.exists() and not args.force and _current_status(  # solved by another process
                cfg, report_path) == "solved":  # while this one was busy
            (folder / ".claim").unlink(missing_ok=True)   # solved while we waited
            counts["skipped"] = counts.get("skipped", 0) + 1
            continue
        print(f"[{position}/{len(sites)}] {site.site_id} ({row['selection_group']}, "  # progress line
              f"{site.port_id}, {cfg.mode_label()})", flush=True)
        tick = time.time()  # start this site's clock
        try:
            report = run_site(site, cfg, build_only=args.build_only,  # build, solve, check, report (solve.py)
                              save_dispatch=args.dispatch)
        finally:
            (folder / ".claim").unlink(missing_ok=True)  # release the claim, even after an error
        durations.append(time.time() - tick)  # this site's time
        counts[report["status"]] = counts.get(report["status"], 0) + 1  # count the outcome
        if report["status"] == "solved":
            print(f"  -> {report['lcoh_eur_per_kg_h2eq']:.3f} EUR/kg H2-eq "
                  f"in {durations[-1] / 60:.1f} min")
        elif report["status"] == "failed":
            print(f"  -> FAILED: {report['error']}")
    print("Done:", counts)  # summary of outcomes
    if durations:  # rough estimate for all hexagons
        average = sum(durations) / len(durations)
        print(f"Average {average / 60:.1f} min per site; all {len(_selection(cfg))} feasible "
              f"hexagons would take about {average * len(_selection(cfg)) / 3600:.1f} h.")


def cmd_paths(cfg, args):  # "paths": wait-and-see runs (paths.py)
    from .paths import run_paths
    from .sites import site_from_row
    for _, row in _resolve_sites(cfg, args.sites).iterrows():  # each requested site
        site = site_from_row(row)
        print(f"{site.site_id}: deterministic run on each of {cfg.n_scenarios} tree paths "
              f"(seed {cfg['tree']['random_seed']})")
        report = run_paths(site, cfg)  # solve all 27 paths
        if report["status"] == "solved":
            line = f"  -> wait-and-see {report['lcoh_eur_per_kg_h2eq']:.3f} EUR/kg H2-eq"
            if "evpi_eur_per_kg_h2eq" in report:  # stochastic result available too
                line += (f", stochastic {report['stochastic_lcoh_eur_per_kg_h2eq']:.3f}, "
                         f"EVPI {report['evpi_eur_per_kg_h2eq']:.3f}")
            print(line)
        else:
            print(f"  -> {report['n_solved']} of {report['n_paths']} paths solved")


def cmd_vss(cfg, args):  # "vss": value of the stochastic solution (vss.py)
    from .sites import site_from_row
    from .vss import run_vss, vss_folder
    import json
    for _, row in _part(_resolve_sites(cfg, args.sites), args.part).iterrows():  # each site for this process
        site = site_from_row(row)
        done = vss_folder(cfg, site.site_id) / "report.json"  # existing VSS report
        if done.exists() and not args.force and _current_status(  # already done with this model version
                cfg, done) in ("solved", "infeasible"):
            continue  # skip
        print(f"{site.site_id}: full-year deterministic design on the stochastic tree")
        r = run_vss(site, cfg)  # run it
        if r["status"] == "solved":
            print(f"  -> fixed design {r['lcoh_eur_per_kg_h2eq']:.3f}, stochastic "
                  f"{r['stochastic_lcoh_eur_per_kg_h2eq']:.3f}, VSS "
                  f"{r['vss_eur_per_kg_h2eq']:.3f} EUR/kg ({r['vss_percent']:.1f}%)", flush=True)
        else:
            print(f"  -> {r['status']}: {r.get('error', '')}", flush=True)


def cmd_map(cfg, args):  # "map": collect reports into a table, GeoJSON and map
    from .results import collect, write_outputs
    from .sites import load_site_table
    mode = cfg.mode_label()  # which run to collect
    table = collect(cfg, mode)  # one row per site
    if table.empty:
        raise SystemExit(f"No site reports found for mode {mode}")
    paths = write_outputs(cfg, table, load_site_table(cfg), mode)  # write CSV, GeoJSON, PNG
    solved = table[table["status"] == "solved"]
    print(f"{len(solved)} solved, {len(table) - len(solved)} failed or build-only.")
    if len(solved):  # show the 10 cheapest
        print(solved[["geostochx_rank", "site_id", "port_id", "lcoh_eur_per_kg_h2eq"]]
              .head(10).to_string(index=False))
    for name, path in paths.items():
        print(f"Wrote {name}: {path}")


def _override(cfg, item: str) -> None:
    """--set section.key=value (value parsed as YAML: numbers, true/false, null)."""
    import yaml
    path, sep, raw = item.partition("=")  # "wind.variable_om_eur_per_mwh=2.5" -> path, "=", "2.5"
    keys = path.strip().split(".")  # ["wind", "variable_om_eur_per_mwh"]
    if not sep or len(keys) < 2:  # must be section.key=value
        raise SystemExit(f"--set expects section.key=value, got {item!r}")
    node = cfg  # start at the top of the config
    for key in keys[:-1]:  # walk down the sections
        if not isinstance(node.get(key), dict):  # section must exist
            raise SystemExit(f"--set: unknown config section {path!r}")
        node[key] = dict(node[key])  # copy it, so the change stays in this run's config
        node = node[key]
    if keys[-1] not in node:  # the key must already exist (catches typos)
        raise SystemExit(f"--set: unknown config key {path!r}")
    node[keys[-1]] = yaml.safe_load(raw)  # set the new value ("2.5" -> 2.5, "true" -> True)


def main(argv=None):  # entry point: read the options and run the command
    parser = argparse.ArgumentParser(prog="python -m geostochx", description=__doc__,  # the option reader
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    # options that apply to every command (written before the command name):
    parser.add_argument("--config", help="YAML file (default: config/geostoch_x.yaml)")
    parser.add_argument("--deterministic", action="store_true",
                        help="one scenario over the same horizon (n_stochastics = 1)")
    parser.add_argument("--full-year", action="store_true",
                        help="one scenario covering 52 weeks: no random week sampling")
    parser.add_argument("--seed", type=int, help="override tree.random_seed")
    parser.add_argument("--h2-reset-h", type=int,
                        help="deterministic runs: H2 buffer returns to its start level every "
                             "this many hours (168 with --full-year: no seasonal storage)")
    parser.add_argument("--week-rep", choices=["medoid", "mean"],
                        help="override tree.week_representative")
    parser.add_argument("--weather-year", type=int,
                        help="weather year other than weather.base_year (own profiles and results)")
    parser.add_argument("--set", action="append", default=[], metavar="SECTION.KEY=VALUE",
                        help="override a config value, e.g. transmission.route_factor=1.5 "
                             "(repeatable; use with --tag)")
    parser.add_argument("--solver", help="Pyomo solver name (default: solver.name in the config). "
                                         "gurobi_direct uses the gurobipy package in-process, "
                                         "e.g. on Kaggle where there is no Gurobi shell")
    parser.add_argument("--tag", help="label for a sensitivity run: appended to the mode, so "
                                      "its results do not overwrite the base runs")
    sub = parser.add_subparsers(dest="command", required=True)  # the commands, each with its own options:
    sub.add_parser("sites")  # sites: no options
    cutout = sub.add_parser("cutout")  # cutout and its options
    cutout.add_argument("--out", help="cutout file (default: weather.cutout in the config)")
    cutout.add_argument("--hexagons", help="Geo-X hexagon GeoJSON (default: weather.hexagons)")
    cutout.add_argument("--tmpdir", help="folder for the monthly CDS downloads")
    weather = sub.add_parser("weather")  # weather and its options
    weather.add_argument("--cutout", help="Geo-X cutout (default: weather.cutout in the config)")
    weather.add_argument("--hexagons", help="Geo-X hexagon GeoJSON with an h3_index column")
    weather.add_argument("--sites", default="all", help="'all' or comma-separated H3 ids")
    weather.add_argument("--batch-size", type=int, default=40)
    sub.add_parser("select")  # select: no options
    run = sub.add_parser("run")  # run and its options
    run.add_argument("--sites", default="shortlist",
                     help="'shortlist', 'all', a CSV with an h3_index column, or H3 ids")
    run.add_argument("--max-hours", type=float, help="stop starting new sites after this long")
    run.add_argument("--build-only", action="store_true", help="build and check, do not solve")
    run.add_argument("--dispatch", action="store_true", help="also save hourly dispatch")
    run.add_argument("--force", action="store_true", help="re-run sites that already solved")
    run.add_argument("--part", help="i/n: solve every n-th site starting at the i-th, so n "
                                    "processes can share one site list")
    run.add_argument("--threads", type=int, help="Gurobi threads per sub-problem")
    run.add_argument("--reverse", action="store_true",
                     help="solve the list from the end (e.g. on Kaggle while the laptop "
                          "works from the start; merge with scripts/merge_kaggle.py)")
    paths = sub.add_parser("paths")  # paths and its options
    paths.add_argument("--sites", required=True,
                       help="'shortlist', 'all', a CSV with an h3_index column, or H3 ids")
    vss = sub.add_parser("vss")  # vss and its options
    vss.add_argument("--sites", required=True,
                     help="'shortlist', 'all', a CSV with an h3_index column, or H3 ids")
    vss.add_argument("--threads", type=int, help="Gurobi threads per sub-problem")
    vss.add_argument("--part", help="i/n: share the site list between n processes")
    vss.add_argument("--force", action="store_true", help="re-run finished sites")
    sub.add_parser("map")  # map: no options
    args = parser.parse_args(argv)  # read the command line
    cfg = load_config(args.config, deterministic=args.deterministic,  # load the config with the global options
                      seed=args.seed, full_year=args.full_year,
                      weather_year=args.weather_year)
    if args.h2_reset_h:  # --h2-reset-h
        cfg["h2_storage"]["reset_every_h"] = args.h2_reset_h
    if args.week_rep:  # --week-rep
        cfg["tree"]["week_representative"] = args.week_rep
    if getattr(args, "threads", None):  # --threads (run and vss only)
        cfg["solver"]["options"]["Threads"] = args.threads
    if args.solver:  # --solver
        cfg["solver"]["name"] = args.solver   # same model and tolerances: results are comparable
    if args.set and not args.tag:  # a changed config needs its own result names
        raise SystemExit("--set changes the results: give the run a --tag")
    for item in args.set:  # each --set
        _override(cfg, item)
    if args.tag:  # --tag
        cfg["run_tag"] = args.tag  # added to the run name, e.g. STOCH3x3repmean_vom
    if args.set or args.tag:  # check the changed config
        from .config import validate
        validate(cfg)
    {"sites": cmd_sites, "cutout": cmd_cutout, "weather": cmd_weather, "select": cmd_select,  # pick the function
     "run": cmd_run, "paths": cmd_paths, "vss": cmd_vss, "map": cmd_map}[args.command](cfg, args)  # for the command, run it


if __name__ == "__main__":  # when started as python -m geostochx
    main()
