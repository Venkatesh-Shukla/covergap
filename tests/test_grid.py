"""Stage 0 tests for covergap.grid."""

import numpy as np
import pytest

from covergap.grid import Grid

SHIMLA_BBOX = (76.85, 30.85, 77.50, 31.40)
RES = 200

# Reference values for the Shimla grid at 200 m (see Grid.__init__ docstring).
EXP_XMIN = 675800.0
EXP_YMAX = 3476800.0
EXP_NX = 317
EXP_NY = 312


@pytest.fixture(scope="module")
def grid():
    return Grid(SHIMLA_BBOX, RES)


def test_grid_epsg_and_size(grid):
    assert grid.epsg == 32643
    assert grid.res_m == RES
    assert (grid.nx, grid.ny) == (EXP_NX, EXP_NY)
    assert isinstance(grid.nx, int) and isinstance(grid.ny, int)
    assert grid.shape == (EXP_NY, EXP_NX)


def test_grid_is_snapped(grid):
    assert grid.x_min == pytest.approx(EXP_XMIN)
    assert grid.y_max == pytest.approx(EXP_YMAX)
    for v in (grid.x_min, grid.x_max, grid.y_min, grid.y_max):
        assert v % RES == pytest.approx(0) or v % RES == pytest.approx(RES)
    assert grid.x_max - grid.x_min == pytest.approx(grid.nx * RES)
    assert grid.y_max - grid.y_min == pytest.approx(grid.ny * RES)


def test_grid_covers_all_four_corners(grid):
    lo0, la0, lo1, la1 = SHIMLA_BBOX
    for lon, lat in [(lo0, la0), (lo0, la1), (lo1, la0), (lo1, la1)]:
        i, j = grid.to_index(lon, lat)
        assert grid.in_bounds(i, j), (lon, lat, i, j)


def test_cell_centers_shape_and_orientation(grid):
    X, Y = grid.cell_centers()
    assert X.shape == Y.shape == (grid.ny, grid.nx)
    assert X[0, 0] == pytest.approx(grid.x_min + RES / 2)
    assert Y[0, 0] == pytest.approx(grid.y_max - RES / 2)
    assert np.allclose(np.diff(X, axis=1), RES)    # east along columns
    assert np.allclose(np.diff(Y, axis=0), -RES)   # south along rows


def test_round_trip_within_half_cell(grid):
    rng = np.random.default_rng(0)
    lon = rng.uniform(SHIMLA_BBOX[0], SHIMLA_BBOX[2], 500)
    lat = rng.uniform(SHIMLA_BBOX[1], SHIMLA_BBOX[3], 500)
    i, j = grid.to_index(lon, lat)
    assert i.shape == lon.shape and np.issubdtype(i.dtype, np.integer)
    assert grid.in_bounds(i, j).all()
    lon2, lat2 = grid.to_lonlat(i, j)
    x1, y1 = grid._to_utm.transform(lon, lat)
    x2, y2 = grid._to_utm.transform(lon2, lat2)
    assert np.all(np.abs(x1 - x2) <= RES / 2 + 1e-6)
    assert np.all(np.abs(y1 - y2) <= RES / 2 + 1e-6)


def test_to_index_scalar_and_outside(grid):
    i, j = grid.to_index(77.17, 31.10)       # Shimla town
    assert grid.in_bounds(i, j)
    i, j = grid.to_index(70.0, 25.0)         # far outside
    assert not grid.in_bounds(i, j)


def test_simple_helpers(grid):
    assert grid.cell_area_km2 == pytest.approx(0.04)
    assert grid.crs == "EPSG:32643"


def test_affine_corners(grid):
    A = grid.affine
    assert A @ (0, 0) == pytest.approx((grid.x_min, grid.y_max))
    assert A @ (grid.nx, grid.ny) == pytest.approx((grid.x_max, grid.y_min))


def test_in_bounds_vectorised(grid):
    i = np.array([0, -1, grid.ny - 1, grid.ny, 5])
    j = np.array([0, 0, grid.nx - 1, 0, grid.nx])
    assert grid.in_bounds(i, j).tolist() == [True, False, True, False, False]


def test_xy_to_index(grid):
    i, j = grid.xy_to_index(grid.x_min + 250, grid.y_max - 450)
    assert (int(i), int(j)) == (2, 1)
    i, j = grid.xy_to_index(grid.x_min - 1, grid.y_max + 1)   # just outside NW corner
    assert (int(i), int(j)) == (-1, -1)


def test_from_config():
    from covergap.config import build_config

    cfg = build_config({"region": {"name": "S", "bbox": list(SHIMLA_BBOX)},
                        "grid": {"resolution_m": 500}})
    g = Grid.from_config(cfg)
    assert g.res_m == 500 and g.epsg == 32643
    assert Grid.from_config(cfg, resolution_m=1000).res_m == 1000


def test_bbox_mask_buffered_grid():
    from covergap.region import buffered_bbox

    big = Grid(buffered_bbox(SHIMLA_BBOX, 15), 1000)
    m = big.bbox_mask(SHIMLA_BBOX)
    assert 0 < m.sum() < m.size                # inner box is a strict subset
