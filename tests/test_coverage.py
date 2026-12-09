"""Stage 4: coverage engine."""

import numpy as np
import pytest

from covergap.config import RadioCfg
from covergap.grid import Grid
from covergap.propagation.coverage import (
    best_server,
    cached_windows,
    compute_windows,
    covered_mask,
    eirp_dbm,
    gap_stats,
    max_path_loss_db,
    rx_power_dbm,
)

BBOX = (77.0, 31.0, 77.2, 31.2)


@pytest.fixture(scope="module")
def grid():
    return Grid(BBOX, 200)


def test_rx_power_and_budget():
    r = RadioCfg()
    assert eirp_dbm(r) == 57
    assert rx_power_dbm(120.0, r) == pytest.approx(-63.0 - 27.78, abs=0.01)
    assert max_path_loss_db(r) == pytest.approx(129.22, abs=0.01)
    assert max_path_loss_db(RadioCfg(n_resource_blocks=100)) == pytest.approx(126.21, abs=0.01)
    assert rx_power_dbm(np.inf, r) == -np.inf


def test_best_server_and_gaps(grid):
    r = RadioCfg(max_radius_km=3.0, hata_env="urban")
    dem = np.zeros(grid.shape)
    x = np.array([grid.x_min + 4000, grid.x_min + 15000])
    y = np.array([grid.y_max - 4000, grid.y_max - 15000])
    w = compute_windows("hata", dem, grid, x, y, r)
    best = best_server(w, grid, r)
    assert best.shape == grid.shape
    assert np.isinf(best).sum() > 0                   # far corner unreached
    one = best_server(w, grid, r, subset=[0])
    assert np.all(best >= one)
    cov = covered_mask(best, r.threshold_dbm)
    pop = np.ones(grid.shape)
    s = gap_stats(cov, pop, grid)
    assert s["pop_covered"] + s["pop_uncovered"] == pytest.approx(pop.sum())
    assert 0 < s["pop_covered_share"] < 1
    assert s["area_km2"] == pytest.approx(grid.ny * grid.nx * 0.04)


def test_terrain_shadow_reduces_coverage(grid):
    r = RadioCfg(max_radius_km=6.0)
    X, _ = grid.cell_centers()
    x0, y0 = grid.x_min + 10_100, grid.y_max - 10_100
    flat = np.full(grid.shape, 1000.0)
    ridge = flat.copy()
    ridge[np.abs(X - (x0 + 1500)) < 200] = 1500.0
    def cov(dem):
        return covered_mask(best_server(compute_windows("terrain", dem, grid, [x0], [y0], r), grid, r), -100)

    cov_flat, cov_ridge = cov(flat), cov(ridge)
    assert cov_ridge.sum() < cov_flat.sum()


def test_cache_roundtrip(tmp_path, grid):
    r = RadioCfg(max_radius_km=2.0)
    dem = np.full(grid.shape, 300.0)
    x, y = [grid.x_min + 3000, grid.x_min + 9000], [grid.y_max - 3000, grid.y_max - 5000]
    a = cached_windows(tmp_path, "terrain", dem, grid, x, y, r)
    b = cached_windows(tmp_path, "terrain", dem, grid, x, y, r)
    assert len(list(tmp_path.glob("*.npz"))) == 1
    assert np.array_equal(a.bounds, b.bounds)
    for p, q in zip(a.pl, b.pl, strict=True):
        assert np.array_equal(p, q)
