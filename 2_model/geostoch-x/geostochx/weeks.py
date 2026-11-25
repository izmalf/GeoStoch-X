"""Representative-week scenario tree, chosen with Ward's method.

PyStochOpt fills every node of the tree with a week that starts at a random
hour of the year. Which weeks are drawn then depends on the seed, and with few
effective weeks the LCOH moves by several percent from seed to seed (the root
week alone carries 1/(n_stages + 1) of the weight). Here the weeks are chosen
instead:

1. The year is cut into its 52 whole weeks (168 h stages).
2. Each week is described by its mean wind and solar capacity factors and by
   its lowest 72-hour mean output (calm spells size the H2 buffer and the
   fuel cell). Output combines wind and solar in proportion to the site's
   Geo-X ceilings. Features are standardised.
3. Ward's minimum-variance hierarchical clustering groups the weeks into one
   cluster per branch. Each branch is a real week of its cluster, with its
   real hourly variability (tree.week_representative: "mean", the week whose
   mean wind and solar are closest to the cluster's averages, or "medoid"),
   and its probability is the cluster's share of the year's weeks.
4. The worst week is the 168-hour window, starting at any hour, with the
   lowest mean output (deep calms often straddle calendar weeks). At the
   first branching stage it replaces one branch, with probability 1/52, and
   the other branches there cluster the remaining 51 weeks (the calendar week
   that overlaps the worst window most is left out). Every design therefore
   has to survive the year's deepest calm once, but no path repeats it: a
   path of three worst weeks in a row would be far beyond anything in the
   year's record.
5. The root week (known when the plant is designed): with "mean", the week
   that brings the tree's expected mean wind and solar, worst week included,
   closest to the year's; with "medoid", the medoid of all weeks.

Later stages branch into the Ward weeks of all 52 weeks. The tree does not
depend on the random seed.
"""
# Node numbering (the same as PyStochOpt): at stage k there are branches^k nodes,
# numbered 0 .. branches^k - 1. The children of node P are P x branches + b
# (b = 0, 1, 2), so node % branches is the branch a node took at its own stage,
# and node // branches is its parent.
from __future__ import annotations  # allows newer type-hint syntax

from dataclasses import dataclass  # simple record type

import numpy as np  # arrays
import pandas as pd  # reading CSV files; rolling means

from .config import Config  # the settings object
from .sites import Site, weather_files  # site record and weather file paths

CALM_WINDOW_H = 72  # length of the "calm spell" used to describe each week (3 days)


@dataclass
class WeekTree:  # the chosen weeks and their probabilities
    week_h: int  # hours per stage (168)
    root_start_h: int                    # first hour of each week in the annual profile
    stage_starts_h: list[list[int]]      # branches of stage 1, 2, ... (index stage - 1)
    stage_probabilities: list[list[float]]  # probability of each branch, same layout
    worst_start_h: int | None  # first hour of the worst week (None if switched off)
    wind: np.ndarray                     # annual profiles, as read from the weather files
    solar: np.ndarray
    year_mean_output_cf: float  # the year's mean output per MW of the site's mix (for checking)
    tree_mean_output_cf: float  # the tree's expected mean output (should be close to the year's)

    def as_dict(self) -> dict:  # summary written into report.json
        return {
            "sampling": "representative_ward",
            "root_start_h": self.root_start_h,
            "stage_starts_h": self.stage_starts_h,
            "stage_probabilities": self.stage_probabilities,
            "worst_start_h": self.worst_start_h,
            "year_mean_output_cf": self.year_mean_output_cf,
            "tree_mean_output_cf": self.tree_mean_output_cf,
        }


def uses_representative_weeks(cfg: Config) -> bool:  # True for the clustered tree
    return cfg["tree"]["n_stochastics"] > 1 and cfg["tree"].get("sampling") == "representative"  # stochastic and "representative"


def _output_cf(site: Site, cfg: Config, wind: np.ndarray, solar: np.ndarray) -> np.ndarray:
    """Hourly output per MW of the site's ceiling mix of wind and solar."""
    wind_cf = wind / (cfg["wind"]["turbine_rating_mw"] * 3.6)  # GJ/h per turbine / 14.4 GJ/h = wind capacity factor
    solar_cf = solar / 1000.0  # kW per MW / 1000 = solar capacity factor
    total = site.wind_max_mw + site.solar_max_mw  # the site's total renewable ceiling
    if total <= 0:  # nothing can be built
        raise ValueError("Site has no wind or solar ceiling")
    return (site.wind_max_mw * wind_cf + site.solar_max_mw * solar_cf) / total  # capacity factor of the ceiling mix


def _medoid(members: list[int], features: np.ndarray) -> int:  # the most typical week of a cluster
    sub = features[members]  # features of the cluster's weeks
    distances = np.sqrt(((sub[:, None, :] - sub[None, :, :]) ** 2).sum(axis=2)).sum(axis=1)  # each week's total distance to the others
    return members[int(np.argmin(distances))]  # the week with the smallest total distance


def _mean_matching(members: list[int], features: np.ndarray) -> int:
    """Week whose mean wind and solar are closest to the cluster's averages.

    The cluster averages, weighted by cluster size, add up to the year's
    averages, so picking these weeks keeps the tree's expected wind and solar
    close to the year's (a medoid can sit well away from the cluster mean).
    """
    sub = features[members][:, :2]  # only mean wind and mean solar (not the calm feature)
    distances = ((sub - sub.mean(axis=0)) ** 2).sum(axis=1)  # squared distance of each week from the cluster average
    return members[int(np.argmin(distances))]  # the closest week


def _matching_root(wind: np.ndarray, solar: np.ndarray, week_h: int, n_weeks: int,
                   stage_starts: list[list[int]], stage_probabilities: list[list[float]]) -> int:
    """Root week that brings the tree's mean wind and solar closest to the year's.

    The root carries 1 / (n_stages + 1) of the tree's weight, so with the
    branch weeks fixed it can correct most of the gap between the tree's
    expected wind and solar and the year's (relative errors, squared).
    """
    stages = len(stage_starts)  # number of branching stages (3)
    targets = []  # one entry for wind, one for solar
    for series in (wind, solar):  # each resource
        year = series[:n_weeks * week_h].mean()  # the year's mean over the 52 whole weeks
        branch = sum(sum(p * series[s:s + week_h].mean() for p, s in zip(ps, ss))  # expected mean of each branching stage,
                     for ss, ps in zip(stage_starts, stage_probabilities))  # summed over the stages
        targets.append((series, year, branch))

    def error(w):  # how far the tree's mean is from the year's if week w is the root
        total = 0.0
        for series, year, branch in targets:  # wind, then solar
            if year > 0:  # skip a resource the site does not have
                tree = (series[w * week_h:(w + 1) * week_h].mean() + branch) / (stages + 1)  # tree mean = (root + stages) / 4
                total += (tree / year - 1.0) ** 2  # squared relative error
        return total
    return min(range(n_weeks), key=error)  # the week with the smallest error


def _representative(members: list[int], features: np.ndarray, how: str) -> int:  # pick a cluster's week by the chosen rule
    if how == "medoid":
        return _medoid(members, features)
    if how == "mean":
        return _mean_matching(members, features)
    raise ValueError(f"tree.week_representative must be 'medoid' or 'mean', not {how!r}")


def _ward_branches(weeks: list[int], n_clusters: int, features: np.ndarray,
                   calm: np.ndarray, week_h: int, n_weeks: int, how: str = "medoid"):
    """Representative start hour and probability of each Ward cluster, calmest first."""
    from scipy.cluster.hierarchy import fcluster, linkage  # hierarchical clustering

    if n_clusters == 1:  # one branch: all weeks form one cluster
        clusters = [weeks]
    else:
        labels = fcluster(linkage(features[weeks], method="ward"), n_clusters,  # Ward clustering, cut into n clusters;
                          criterion="maxclust")  # labels[i] = cluster of week i
        clusters = [[weeks[i] for i in np.flatnonzero(labels == c)] for c in sorted(set(labels))]  # list of weeks per cluster
    if len(clusters) != n_clusters:  # Ward could not make enough clusters
        raise RuntimeError("Ward clustering returned fewer clusters than branches")
    clusters.sort(key=lambda c: calm[c].mean())  # order clusters from calmest to windiest (so branch 0 is the calm one)
    return ([_representative(c, features, how) * week_h for c in clusters],  # start hour of each cluster's chosen week
            [len(c) / n_weeks for c in clusters])  # probability = weeks in the cluster / 52


def build_week_tree(site: Site, cfg: Config) -> WeekTree:  # choose every week of the clustered tree
    tree = cfg["tree"]  # tree settings
    week_h = tree["stage_duration_h"]  # 168
    branches, stages = tree["n_stochastics"], tree["n_stages"]  # 3, 3
    wind_file, solar_file = weather_files(cfg, site.site_id)  # this site's weather files
    wind = pd.read_csv(wind_file)["value"].to_numpy(dtype=float)  # 8760 hourly wind values
    solar = pd.read_csv(solar_file)["value"].to_numpy(dtype=float)  # 8760 hourly solar values
    n_weeks = min(len(wind), len(solar)) // week_h  # whole weeks in the year: 8760 // 168 = 52
    output = _output_cf(site, cfg, wind, solar)  # hourly output of the site's mix

    rows = []  # three features per week
    for w in range(n_weeks):  # each week
        hours = slice(w * week_h, (w + 1) * week_h)  # its hours
        calm = pd.Series(output[hours]).rolling(CALM_WINDOW_H).mean().min()  # lowest 72 h mean output in the week
        rows.append((wind[hours].mean(), solar[hours].mean(), calm))  # (mean wind, mean solar, calm)
    raw = np.array(rows)  # 52 x 3 table
    spread = raw.std(axis=0)  # standard deviation of each feature
    features = (raw - raw.mean(axis=0)) / np.where(spread > 0, spread, 1.0)  # standardise: mean 0, std 1 (equal weight)
    all_weeks = list(range(n_weeks))  # weeks 0 .. 51

    how = tree.get("week_representative", "medoid")  # "mean" in the config
    later = _ward_branches(all_weeks, branches, features, raw[:, 2], week_h, n_weeks, how)  # branches for stages 2 and 3
    first = later  # stage 1 is the same unless the worst week is added
    worst = None
    if tree.get("include_worst_week", True):  # worst week switched on
        if branches < 2:  # needs a branch to replace
            raise ValueError("include_worst_week needs at least two branches")
        weekly = pd.Series(output[:n_weeks * week_h]).rolling(week_h).mean()  # mean output of every 168 h window
        worst = int(weekly.idxmin()) - week_h + 1  # start hour of the lowest window
        overlap = [max(0, min(worst + week_h, (w + 1) * week_h) - max(worst, w * week_h))  # hours each calendar week
                   for w in all_weeks]  # shares with the worst window
        rest = [w for w in all_weeks if w != int(np.argmax(overlap))]  # all weeks except the one overlapping it most
        starts, probabilities = _ward_branches(rest, branches - 1, features, raw[:, 2],  # cluster the other 51 weeks
                                               week_h, n_weeks, how)  # into 2 branches
        first = ([worst] + starts, [1 / n_weeks] + probabilities)  # stage 1 = worst week (p = 1/52) + 2 clusters
    stage_starts = [first[0]] + [later[0]] * (stages - 1)  # week start hours for stages 1, 2, 3
    stage_probabilities = [first[1]] + [later[1]] * (stages - 1)  # their probabilities
    if how == "mean":  # choose the root to match the year's mean wind and solar
        root = _matching_root(wind, solar, week_h, n_weeks, stage_starts,
                              stage_probabilities) * week_h
    else:  # or the most typical week
        root = _medoid(all_weeks, features) * week_h

    def week_mean(start):  # mean output of the week starting at this hour
        return output[start:start + week_h].mean()
    tree_mean = (week_mean(root) + sum(  # the tree's expected mean output: (root +
        sum(p * week_mean(s) for p, s in zip(ps, ss))  # probability-weighted branch weeks of each stage)
        for ss, ps in zip(stage_starts, stage_probabilities))) / (stages + 1)  # / 4 stages
    return WeekTree(week_h, int(root), [[int(s) for s in ss] for ss in stage_starts],  # the finished tree
                    stage_probabilities, worst, wind, solar,
                    float(output[:n_weeks * week_h].mean()), float(tree_mean))


def node_start(tree: WeekTree, node: int, stage: int, branches: int) -> int:
    """First hour, in the annual profile, of the week that fills a tree node.

    Children of node P at the next stage are P * branches + b, so the branch a
    node took at its own stage is node % branches.
    """
    if stage == 0:  # the root
        return tree.root_start_h
    return tree.stage_starts_h[stage - 1][node % branches]  # the week of the branch this node took


def node_probability(tree: WeekTree, node: int, stage: int, branches: int) -> float:  # probability of reaching a node
    probability = 1.0  # the root is certain
    for k in range(stage, 0, -1):  # walk back up the tree, stage by stage
        probability *= tree.stage_probabilities[k - 1][node % branches]  # x probability of the branch taken at stage k
        node //= branches  # move to the parent node
    return probability


def node_weather(tree: WeekTree, grid: list, branches: int) -> tuple[dict, dict]:
    """Wind and solar for every (node, hour, 1) index of the PyStochOpt grid."""
    wind, solar = {}, {}  # (node, hour, 1) -> value
    for s, t, d in grid:  # each operating point
        stage, hour = divmod(t, tree.week_h)  # its stage and hour within the stage
        start = node_start(tree, s, stage, branches)  # first hour of the node's week in the year
        wind[(s, t, d)] = float(tree.wind[start + hour])  # that hour's wind
        solar[(s, t, d)] = float(tree.solar[start + hour])  # and solar
    return wind, solar


def path_probability(tree: WeekTree, path: int, stages: int, branches: int) -> float:  # probability of a full path
    return node_probability(tree, path, stages, branches)  # = probability of its final (leaf) node
