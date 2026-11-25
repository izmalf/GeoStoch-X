"""Configuration loading and the derived constants every module shares."""
from __future__ import annotations  # lets type hints such as "str | Path" work on older Python

from pathlib import Path  # file-path handling

import yaml  # reads the YAML config file into Python dictionaries

ROOT = Path(__file__).resolve().parent.parent  # the geostoch-x folder (this file is geostoch-x/geostochx/config.py)
DEFAULT_CONFIG = ROOT / "config" / "geostoch_x.yaml"  # the config used when no other is given

H2_LHV_GJ_PER_T = 120.0          # StochasticModel energy basis for hydrogen
GJ_PER_MWH = 3.6  # 1 MWh = 3.6 GJ (so 1 MW = 3.6 GJ/h)
H2_KG_PER_KG_NH3 = 3.0 / 17.0    # hydrogen content of ammonia, no cracking
HOURS_PER_YEAR = 8760.0  # 365 days x 24 h

REQUIRED_SECTIONS = (  # top-level sections the YAML file must contain
    "paths", "financial", "tree", "wind", "solar", "electrolyser", "h2_storage",
    "compressor", "fuel_cell", "nh3_synthesis", "nh3_storage", "ship_loading", "port_terminal",
    "transmission", "water", "dinkelbach", "solver", "selection", "weather",
)


def capital_recovery_factor(rate: float, years: float) -> float:
    # CRF = r (1+r)^n / ((1+r)^n - 1): the share of an investment paid each year so that
    # equal annual payments over n years repay it at interest rate r (6 %, 20 y -> 0.0872)
    if rate < 0 or years <= 0:  # reject impossible inputs
        raise ValueError("Discount rate must be >= 0 and lifetime > 0")
    if rate == 0:  # no interest: simply spread the cost evenly
        return 1.0 / years
    growth = (1.0 + rate) ** years  # (1 + r)^n
    return rate * growth / (growth - 1.0)  # the CRF formula


class Config(dict):
    """The YAML file as a dictionary, plus resolved paths and derived values."""

    def path(self, key: str) -> Path:
        value = Path(self["paths"][key])  # the path written in the config (e.g. inputs/weather)
        value = value if value.is_absolute() else ROOT / value  # relative paths start from the geostoch-x folder
        if key == "weather_dir" and self.year_suffix() and not self["paths"].get("weather_dir_fixed"):  # a non-base weather year
            value = value / str(self.weather_year)     # other years: inputs/weather/<year>
        return value  # the full path

    @property
    def crf(self) -> float:  # CRF for plant assets (6 %, 20 years)
        f = self["financial"]  # financial section
        return capital_recovery_factor(f["discount_rate"], f["plant_lifetime_years"])

    @property
    def crf_infrastructure(self) -> float:  # CRF for the transmission line (6 %, 50 years)
        f = self["financial"]  # financial section
        return capital_recovery_factor(
            f["infrastructure_discount_rate"], f["infrastructure_lifetime_years"]
        )

    @property
    def eur_per_usd(self) -> float:  # converts USD costs to EUR (2023 average rate)
        return 1.0 / self["financial"]["usd_per_eur_2023"]  # 1 / 1.081 = 0.925 EUR per USD

    @property
    def electrolyser_efficiency_lhv(self) -> float:
        """Geo-X HHV efficiency expressed on StochasticModel's 120 MJ/kg basis,
        so that electricity use per kg of hydrogen is unchanged."""
        e = self["electrolyser"]  # electrolyser section
        # electricity per kg = 39.4 kWh / 0.59 = 66.8 kWh; the same use with h2_plan's
        # 120 GJ/t energy basis needs 0.59 x 120 / (39.4 x 3.6) = 0.499
        return e["efficiency_hhv"] * H2_LHV_GJ_PER_T / (e["h2_hhv_kwh_per_kg"] * GJ_PER_MWH)

    @property
    def horizon_h(self) -> int:  # hours along one scenario path
        t = self["tree"]  # tree section
        return (t["n_stages"] + 1) * t["stage_duration_h"]  # (3 branchings + the root stage) x 168 h = 672 h

    @property
    def n_scenarios(self) -> int:  # number of complete paths (leaves) in the tree
        t = self["tree"]  # tree section
        return t["n_stochastics"] ** t["n_stages"]  # 3^3 = 27

    def mode_label(self) -> str:  # the run name used in result folder names
        t = self["tree"]  # tree section
        if t["n_stochastics"] == 1:  # deterministic run (one path)
            reset = self["h2_storage"].get("reset_every_h")  # optional buffer-reset switch
            return f"DET{t['n_stages'] + 1}x{t['stage_duration_h']}h" + (  # e.g. DET52x168h (the full year)
                f"_reset{reset}h" if reset else "") + self.year_suffix() + self.tag()  # + _reset168h, _wy2019, _tag
        suffix = "rep" if t.get("sampling") == "representative" else ""  # "rep" for the clustered tree, "" for random
        if suffix and t.get("week_representative", "medoid") == "mean":  # clustered tree with mean-matched weeks
            suffix = "repmean"
        return f"STOCH{t['n_stages']}x{t['n_stochastics']}{suffix}" + self.year_suffix() + self.tag()  # e.g. STOCH3x3repmean

    def tag(self) -> str:
        """'_<tag>' for a sensitivity run (--tag), so its results stay separate."""
        tag = self.get("run_tag")  # set by --tag on the command line
        return f"_{tag}" if tag else ""  # e.g. "_vom"

    @property
    def model_version(self) -> int:  # written into every report; results from older versions are re-solved
        return int(self.get("model_version", 0))

    @property
    def weather_year(self) -> int:  # the weather year being run
        w = self["weather"]  # weather section
        return int(w.get("year") or w["base_year"])  # --weather-year if given, otherwise 2023

    def year_suffix(self) -> str:
        """'' for the base weather year, '_wy<year>' for any other year."""
        return "" if self.weather_year == int(self["weather"]["base_year"]) \
            else f"_wy{self.weather_year}"  # e.g. "_wy2019"


def load_config(path: str | Path | None = None, deterministic: bool = False,
                seed: int | None = None, full_year: bool = False,
                weather_year: int | None = None) -> Config:
    """Read the YAML config.

    deterministic: one scenario over the same horizon (the tree's first path).
    seed: overrides tree.random_seed (which weeks of the year are sampled).
    full_year: one scenario covering every whole stage that fits in 8760 h
    (52 weeks with 168 h stages), so no weeks are sampled at random.
    """
    cfg = Config(yaml.safe_load(Path(path or DEFAULT_CONFIG).read_text(encoding="utf-8")))  # read the YAML file
    missing = [s for s in REQUIRED_SECTIONS if s not in cfg]  # any required section absent?
    if missing:
        raise KeyError(f"Config is missing sections: {missing}")
    if deterministic or full_year:  # one path only
        cfg["tree"] = {**cfg["tree"], "n_stochastics": 1}  # one branch per stage
    if full_year:  # the whole year as one path
        stages = int(HOURS_PER_YEAR // cfg["tree"]["stage_duration_h"])  # 8760 // 168 = 52 weeks
        cfg["tree"] = {**cfg["tree"], "n_stages": stages - 1}  # 51 stages after the first = 52 weeks
    if seed is not None:  # --seed given
        cfg["tree"] = {**cfg["tree"], "random_seed": int(seed)}  # use it for the random week choice
    if weather_year is not None:  # --weather-year given
        cfg["weather"] = {**cfg["weather"], "year": int(weather_year)}  # use that year's profiles
    validate(cfg)  # check the settings make sense
    return cfg  # the finished config


def validate(cfg: Config) -> None:  # stops with a clear message if a setting is impossible
    t, s = cfg["tree"], cfg["ship_loading"]  # tree and ship-loading sections
    if t["n_stages"] < 0 or t["n_stochastics"] < 1 or t["stage_duration_h"] < 1:  # tree must make sense
        raise ValueError("Invalid scenario-tree settings")
    if s["call_interval_h"] > cfg.horizon_h:  # at least one ship call per path
        raise ValueError("Ship-call interval is longer than the modelled horizon")
    if cfg.horizon_h % s["call_interval_h"] != 0:  # whole number of ship calls per path
        raise ValueError("Modelled horizon must be a whole number of ship-call intervals")
    if not 0 <= s["call_start_h"] < s["call_interval_h"]:  # loading must start inside the week
        raise ValueError("call_start_h must lie inside the call interval")
    if s["loading_hours"] < 1 or s["call_start_h"] + s["loading_hours"] > s["call_interval_h"]:  # and end inside it
        raise ValueError("Loading window must fit inside one call interval")
    if s["cargo_t"] <= 0 or s["max_berths"] < 1:  # ships must carry something; at least one berth
        raise ValueError("ship_loading.cargo_t must be positive and max_berths at least 1")
    if cfg["compressor"]["lifetime_years"] <= 0:  # lifetime needed for its CRF
        raise ValueError("Compressor lifetime must be positive")
    if not 0 <= s["loss_fraction"] < 1:  # loading loss must be a share below 100 %
        raise ValueError("Loading loss fraction must be in [0, 1)")
    if t.get("sampling", "random") not in ("random", "representative"):  # only two tree methods exist
        raise ValueError("tree.sampling must be 'random' or 'representative'")
    if cfg["nh3_synthesis"]["max_trains"] < 1:  # at least one train possible
        raise ValueError("max_trains must be at least 1")
    if not 0 <= cfg["nh3_synthesis"]["min_down_time_h"] < cfg.horizon_h:  # down time must fit in the horizon
        raise ValueError("min_down_time_h must be between 0 and the modelled horizon")
    if cfg["dinkelbach"]["max_seconds_per_site"] <= 0:  # time budget must be positive
        raise ValueError("max_seconds_per_site must be positive")
    if cfg["fuel_cell"]["lifetime_years"] <= 0:  # lifetime needed for its CRF
        raise ValueError("Fuel-cell lifetime must be positive")
    if cfg["port_terminal"]["fixed_om_fraction_per_year"] < 0:  # O&M cannot be negative
        raise ValueError("Port O&M fraction cannot be negative")
    if (cfg["solver"].get("options") or {}).get("TimeLimit", 1) <= 0:  # Gurobi time limit must be positive
        raise ValueError("Solver TimeLimit must be positive")
    if cfg["dinkelbach"]["lambda_initial_eur_per_kg"] <= 0:  # first LCOH guess must be positive
        raise ValueError("Initial Dinkelbach multiplier must be positive")
