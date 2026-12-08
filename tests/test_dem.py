"""Stage 1 tests for covergap.data.dem."""

import numpy as np
import pytest
import rasterio
from rasterio.transform import from_origin

from covergap.data.dem import fill_nodata, mosaic_tiles, reproject_to_grid
from covergap.grid import Grid

PX = 1 / 3600  # 1 arc-second, like GLO-30


def ramp_source(lon0=76.9, lat1=31.1, n=900):
    """A synthetic 4326 'DEM' of n x n arc-seconds: height = 1000 + 100 * (lon - 77)."""
    transform = from_origin(lon0, lat1, PX, PX)
    lon_c = lon0 + (np.arange(n) + 0.5) * PX
    arr = np.tile(1000 + 100 * (lon_c - 77), (n, 1)).astype(np.float32)
    return arr, transform


def test_reproject_linear_ramp_is_exact():
    arr, transform = ramp_source()
    grid = Grid((76.95, 30.95, 77.05, 31.05), 200)          # well inside the source
    out = reproject_to_grid(arr, transform, "EPSG:4326", grid)
    assert out.shape == grid.shape and out.dtype == np.float32
    assert not np.isnan(out).any()
    X, Y = grid.cell_centers()
    lon, _ = grid._to_lonlat.transform(X, Y)
    assert np.allclose(out, 1000 + 100 * (lon - 77), atol=1.0)


def test_reproject_keeps_nan_outside_source():
    arr, transform = ramp_source(n=300)                       # covers only 76.9..76.983
    grid = Grid((76.95, 30.95, 77.05, 31.05), 200)
    out = reproject_to_grid(arr, transform, "EPSG:4326", grid)
    assert np.isnan(out).any() and (~np.isnan(out)).any()


def test_fill_nodata_worked_example():
    out = fill_nodata(np.array([[10, np.nan, np.nan, 40]], dtype=np.float32))
    assert out.tolist() == [[10, 10, 40, 40]]


def test_fill_nodata_2d_and_no_mutation():
    dem = np.array([[1, 1, 1], [1, np.nan, 1], [1, 1, 1]], dtype=np.float32)
    out = fill_nodata(dem)
    assert out[1, 1] == 1 and not np.isnan(out).any()
    assert np.isnan(dem[1, 1]), "fill_nodata must return a new array"


def test_fill_nodata_nothing_to_do_and_all_nan():
    dem = np.ones((2, 2), dtype=np.float32)
    assert np.array_equal(fill_nodata(dem), dem)
    with pytest.raises(ValueError):
        fill_nodata(np.full((2, 2), np.nan))


def test_mosaic_tiles_merges_two_tiles(tmp_path):
    """claude: I/O check on two tiny side-by-side GeoTIFFs."""
    paths = []
    for k, lon0 in enumerate((77.0, 77.01)):
        p = tmp_path / f"t{k}.tif"
        with rasterio.open(p, "w", driver="GTiff", height=36, width=36, count=1,
                           dtype="float32", crs="EPSG:4326", nodata=-32767,
                           transform=from_origin(lon0, 31.0, PX, PX)) as dst:
            a = np.full((36, 36), 100 * (k + 1), dtype=np.float32)
            a[0, 0] = -32767
            dst.write(a, 1)
        paths.append(p)
    arr, _, crs, _ = mosaic_tiles(paths)
    assert arr.shape == (36, 72)
    assert np.isnan(arr[0, 0]) and arr[5, 5] == 100 and arr[5, 40] == 200
