"""Stage 3: knife-edge terrain model on synthetic terrains."""

import numpy as np
import pytest

from covergap.config import RadioCfg
from covergap.grid import Grid
from covergap.propagation.pathloss import fspl_db
from covergap.propagation.terrain import (
    diffraction_db,
    earth_bulge_m,
    effective_tx_height_m,
    knife_edge_db,
    los_clear,
    plane_earth_db,
    sample_profile,
    terrain_loss_db,
    terrain_window_numba,
    terrain_window_numpy,
    terrain_window_python,
)

BBOX = (77.0, 31.0, 77.2, 31.2)


@pytest.fixture(scope="module")
def grid():
    return Grid(BBOX, 200)


def radio(**kw):
    base = dict(clutter_loss_db=0.0, max_radius_km=4.0, profile_step_m=100.0)
    base.update(kw)
    return RadioCfg(**base)


def test_knife_edge_values():
    assert knife_edge_db(0.0) == pytest.approx(6.0, abs=0.05)
    assert knife_edge_db(-1.0) == 0.0
    assert knife_edge_db(-0.77) == pytest.approx(0.0, abs=0.1)
    assert knife_edge_db(2.4) == pytest.approx(6.9 + 20 * np.log10(np.hypot(2.3, 1) + 2.3))
    assert np.all(np.diff(knife_edge_db(np.linspace(-0.7, 5, 50))) > 0)


def test_earth_bulge():
    assert earth_bulge_m(10e3, 10e3) == pytest.approx(5.89, abs=0.01)


def test_flat_terrain_has_no_diffraction(grid):
    dem = np.full(grid.shape, 500.0)
    tx = (grid.x_min + 5000, grid.y_min + 5000)
    rx = (tx[0] + 2000, tx[1])
    d, z = sample_profile(dem, grid, tx, rx, 100)
    assert len(d) == 21 and d[-1] == pytest.approx(2000)
    assert los_clear(d, z, 30, 1.5)
    # only the last 100 m before a 1.5 m receiver brushes the Fresnel zone (v ~ -0.74)
    assert diffraction_db(d, z, 30, 1.5, 900) < 0.5
    no_gr = terrain_loss_db(dem, grid, tx, rx, 30, 1.5, 900, 4 / 3, 100, 10.0, ground_reflection=False)
    assert no_gr == pytest.approx(fspl_db(2.0, 900) + 10.0, abs=0.5)
    # over flat ground beyond the breakpoint the plane-earth floor governs: 132.0 - 29.5 - 3.5 = 99.0
    total = terrain_loss_db(dem, grid, tx, rx, 30, 1.5, 900, 4 / 3, 100, 10.0)
    assert total == pytest.approx(99.0 + 10.0, abs=0.05)


def test_plane_earth_and_effective_height():
    assert plane_earth_db(10_000, 30, 1.5) == pytest.approx(126.94, abs=0.01)
    assert effective_tx_height_m(2000, 30, 1200) == 830           # hilltop above a valley
    assert effective_tx_height_m(1000, 30, 1500) == 30            # receiver above the mast: floor
    # a hilltop mast 800 m above the receiver: free space wins, plane earth is far lower
    assert plane_earth_db(10_000, 830, 1.5) < fspl_db(10.0, 900)


def test_ridge_adds_clear_loss(grid):
    X, _ = grid.cell_centers()
    tx = (grid.x_min + 5100, grid.y_min + 5100)
    rx = (tx[0] + 4000, tx[1])
    dem = np.full(grid.shape, 500.0)
    dem[np.abs(X - (tx[0] + 2000)) < 150] = 700.0           # 200 m ridge midway
    d, z = sample_profile(dem, grid, tx, rx, 100)
    assert not los_clear(d, z, 30, 1.5)
    assert diffraction_db(d, z, 30, 1.5, 900) > 25.0


def test_three_implementations_agree(grid):
    rng = np.random.default_rng(0)
    yy, xx = np.mgrid[0:grid.ny, 0:grid.nx]
    dem = 800 + 150 * np.sin(xx / 7.0) * np.cos(yy / 5.0) + rng.normal(0, 5, grid.shape)
    x, y = grid.x_min + 9_030.0, grid.y_max - 11_170.0
    r = radio(max_radius_km=2.0)
    b1, a = terrain_window_numba(dem, grid, x, y, r)
    b2, b = terrain_window_numpy(dem, grid, x, y, r)
    b3, c = terrain_window_python(dem, grid, x, y, r)
    assert b1 == b2 == b3
    fin = np.isfinite(a)
    assert fin.sum() > 300 and np.array_equal(fin, np.isfinite(b)) and np.array_equal(fin, np.isfinite(c))
    np.testing.assert_allclose(a[fin], b[fin], atol=1e-6)
    np.testing.assert_allclose(a[fin], c[fin], atol=1e-6)


def test_window_matches_single_path(grid):
    rng = np.random.default_rng(1)
    dem = 600 + rng.normal(0, 40, grid.shape)
    x, y = grid.x_min + 8_000.0, grid.y_max - 8_000.0
    r = radio(max_radius_km=3.0, clutter_loss_db=5.0)
    (i0, _, j0, _), pl = terrain_window_numba(dem, grid, x, y, r)
    for (a, b) in [(3, 20), (15, 15), (25, 7)]:
        i, j = i0 + a, j0 + b
        rx = (grid.x_min + (j + 0.5) * grid.res_m, grid.y_max - (i + 0.5) * grid.res_m)
        ref = terrain_loss_db(dem, grid, (x, y), rx, 30, 1.5, 900, 4 / 3, 100, 5.0)
        assert pl[a, b] == pytest.approx(ref, abs=1e-6)
