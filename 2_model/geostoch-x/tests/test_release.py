"""Checks without a solver.  python -m pytest tests   (from 2_model/geostoch-x)"""
import math

import pytest

from geostochx.config import load_config
from geostochx.model import COST_COMPONENTS, in_loading_window
from geostochx.sites import load_site_table


@pytest.fixture(scope="module")
def cfg():
    return load_config()


def test_config_is_the_reports(cfg):
    t = cfg["tree"]
    assert (t["sampling"], t["stage_duration_h"], t["n_stages"], t["n_stochastics"]) == ("random", 336, 3, 3)
    assert math.isclose(cfg.crf, 0.0871845569768514, rel_tol=1e-12)


def test_electricity_per_kg_is_66_8_kwh(cfg):
    assert math.isclose(120 / 3.6 / cfg.electrolyser_efficiency_lhv, 39.4 / 0.59, rel_tol=1e-12)


def test_439_sites_and_the_nearest_port(cfg):
    t = load_site_table(cfg).set_index("h3_index")
    assert len(t) == 439
    assert t.loc["84cf157ffffffff", "port_id"] == "PORT_PTA"


def test_one_ship_call_of_24_hours_a_week(cfg):
    assert sum(in_loading_window(h, cfg) for h in range(168)) == 24


def test_cost_items():
    assert len(set(COST_COMPONENTS)) == 14
