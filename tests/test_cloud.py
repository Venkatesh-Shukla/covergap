"""Tests for the server-side district builder (covergap.cloud)."""  # claude: tests

import numpy as np
import pytest

from covergap import cloud
from covergap.grid import Grid


def test_pick_resolution_keeps_base_for_small_districts():
    # ~60 x 60 km -> 90k cells at 200 m, well under the cap
    assert cloud.pick_resolution((77.0, 31.0, 77.62, 31.54), 200.0) == 200.0


def test_pick_resolution_coarsens_big_districts_in_50m_steps():
    big = (68.0, 22.5, 71.9, 24.7)  # Kutch-sized box, ~400 x 240 km
    res = cloud.pick_resolution(big, 200.0)
    assert res > 200.0 and res % 50 == 0
    w, h = cloud._km_size(big)
    assert (w * 1000 / res) * (h * 1000 / res) <= cloud.MAX_CELLS


def test_district_table_is_unique_and_valid():
    if not cloud.DISTRICTS_FILE.exists():
        pytest.skip("deploy_data/districts.csv not exported")
    df = cloud.districts()
    assert len(df) > 700
    assert df.label.is_unique
    assert (df.lon_min < df.lon_max).all() and (df.lat_min < df.lat_max).all()
    assert df.lon.between(68, 98).all() and df.lat.between(6, 38).all()


def test_shipped_population_preserves_total():
    if not cloud.POP_FILE.exists():
        pytest.skip("deploy_data/india_pop_500m.tif not exported")
    grid = Grid((77.0, 31.0, 77.3, 31.25), 200.0)
    pop, change = cloud.shipped_population(grid)
    assert pop.shape == grid.shape
    assert np.all(pop >= 0) and pop.sum() > 1000
    assert change < 0.05
