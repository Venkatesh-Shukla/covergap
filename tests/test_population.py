"""Stage 1 tests for covergap.data.population."""

import numpy as np
import pytest
from rasterio.transform import from_origin

from covergap.data.population import check_total, clean_counts, reproject_sum, total_inside_grid
from covergap.grid import Grid

PX = 3 / 3600  # 3 arc-seconds (~90 m), like WorldPop 100 m


def test_clean_counts_worked_example():
    out = clean_counts(np.array([[5, -99999], [np.nan, 2]], dtype=np.float32), -99999)
    assert out.tolist() == [[5, 0], [0, 2]]
    assert out.dtype == np.float32


def test_clean_counts_negative_and_none_nodata():
    raw = np.array([[-3.0, 4.0]])
    assert clean_counts(raw, None).tolist() == [[0, 4]]
    assert raw[0, 0] == -3.0, "must return a copy"


@pytest.fixture(scope="module")
def pop_case():
    """Random counts on a ~0.2 deg source; a 200 m grid well inside it."""
    rng = np.random.default_rng(0)
    n = 240
    pop = rng.gamma(0.5, 20, size=(n, n)).astype(np.float32)
    pop[rng.random((n, n)) < 0.4] = 0                       # empty land
    transform = from_origin(76.9, 31.1, PX, PX)
    grid = Grid((76.94, 30.94, 77.06, 31.06), 200)
    return pop, transform, grid


def test_reproject_sum_preserves_total(pop_case):
    pop, transform, grid = pop_case
    out = reproject_sum(pop, transform, "EPSG:4326", grid)
    assert out.shape == grid.shape and out.dtype == np.float32
    assert (out >= 0).all() and not np.isnan(out).any()
    before = total_inside_grid(pop, transform, grid)
    assert out.sum() == pytest.approx(before, rel=0.02)


def test_reproject_sum_is_a_sum_not_a_mean(pop_case):
    _, transform, grid = pop_case
    ones = np.ones((240, 240), dtype=np.float32)              # 1 person per ~80 x 90 m pixel
    out = reproject_sum(ones, transform, "EPSG:4326", grid)
    # a 200 m cell holds ~ 40000 / (80 * 92.6) ~ 5.4 such pixels -> ~5.4 people, not ~1
    assert 4.5 < np.median(out) < 6.5


def test_total_inside_grid_whole_source_inside():
    pop = np.full((10, 10), 3.0, dtype=np.float32)
    transform = from_origin(77.0, 31.0, PX, PX)               # tiny source ~ 900 m wide
    grid = Grid((76.98, 30.97, 77.03, 31.02), 200)
    assert total_inside_grid(pop, transform, grid) == pytest.approx(300.0)


def test_total_inside_grid_partial():
    pop = np.ones((100, 100), dtype=np.float32)
    transform = from_origin(77.0, 31.0, PX, PX)               # source spans 77.0..77.083
    grid = Grid((77.04, 30.92, 77.2, 31.0), 200)              # covers only its east part
    t = total_inside_grid(pop, transform, grid)
    assert 0 < t < pop.sum()


def test_check_total():
    assert check_total(1000, 1015) == pytest.approx(0.015)
    assert check_total(1000, 985) == pytest.approx(0.015)
    with pytest.raises(ValueError):
        check_total(1000, 1030)
    assert check_total(0, 0) == 0.0
    with pytest.raises(ValueError):
        check_total(0, 5)
