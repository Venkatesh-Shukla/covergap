"""Stage 1 tests for covergap.data.towers."""

import gzip

import numpy as np
import pandas as pd
import pytest

from covergap.config import TowersCfg
from covergap.data.towers import (
    SITE_COLUMNS,
    build_sites,
    cluster_sites,
    filter_cells,
    read_opencellid,
    sites_from_clusters,
    synthetic_sites,
)
from covergap.grid import Grid

BBOX = (77.0, 31.0, 77.2, 31.2)


@pytest.fixture(scope="module")
def grid():
    return Grid(BBOX, 200)


# --- T1 filter_cells -------------------------------------------------------
def test_filter_cells_worked_example():
    df = pd.DataFrame({
        "radio": ["LTE", "LTE", "GSM", "LTE", "LTE"],
        "lon": [77.05, 77.10, 77.10, 76.50, 77.199],
        "lat": [31.05, 31.10, 31.10, 31.10, 31.199],
    })
    out = filter_cells(df, BBOX, "LTE")
    assert len(out) == 3
    assert out.index.tolist() == [0, 1, 2]
    assert set(out.radio) == {"LTE"}


# --- T2 cluster_sites ------------------------------------------------------
def test_cluster_sites_worked_example():
    x = np.array([0.0, 100.0, 250.0, 1000.0])
    labels = cluster_sites(x, np.zeros(4), 300)
    assert labels.tolist() == [0, 0, 0, 1]
    assert labels.dtype == np.int64


def test_cluster_sites_chain():
    x = np.array([0.0, 250.0, 500.0, 750.0])
    assert cluster_sites(x, np.zeros(4), 300).tolist() == [0, 0, 0, 0]


def test_cluster_sites_first_appearance_order_and_2d():
    x = np.array([5000.0, 0.0, 5100.0, 50.0, 9000.0])
    y = np.array([0.0, 0.0, 100.0, 50.0, 9000.0])
    assert cluster_sites(x, y, 300).tolist() == [0, 1, 0, 1, 2]


def test_cluster_sites_empty_and_single():
    assert cluster_sites(np.array([]), np.array([]), 300).tolist() == []
    assert cluster_sites(np.array([1.0]), np.array([1.0]), 300).tolist() == [0]


def test_cluster_sites_many_points_fast():
    rng = np.random.default_rng(1)
    x, y = rng.uniform(0, 50_000, (2, 20_000))
    labels = cluster_sites(x, y, 300)
    assert labels.shape == (20_000,) and labels.max() < 20_000


# --- T3 sites_from_clusters ------------------------------------------------
def test_sites_from_clusters_worked_example(grid):
    x0, y0 = grid.x_min + 5000, grid.y_min + 5000
    cells = pd.DataFrame({"x_m": [x0, x0 + 100, x0 + 3000], "y_m": [y0, y0, y0]})
    sites = sites_from_clusters(cells, np.array([0, 0, 1]), grid)
    assert list(sites.columns) == SITE_COLUMNS
    assert len(sites) == 2
    s0 = sites.set_index("site_id").loc[0]
    assert s0.x_m == pytest.approx(x0 + 50) and s0.n_cells == 2
    assert s0.source == "opencellid"
    lon, lat = grid._to_lonlat.transform(x0 + 50, y0)
    assert (s0.lon, s0.lat) == pytest.approx((lon, lat))


# --- T4 synthetic_sites ----------------------------------------------------
@pytest.fixture(scope="module")
def pop(grid):
    rng = np.random.default_rng(3)
    p = rng.gamma(0.3, 50, size=grid.shape).astype(np.float32)
    p[:, : grid.nx // 2] = 0                                   # west half is empty
    return p


def test_synthetic_sites_count_columns_seed(grid, pop):
    a = synthetic_sites(grid, pop, 25, 2.0, seed=42)
    b = synthetic_sites(grid, pop, 25, 2.0, seed=42)
    assert len(a) == 25 and list(a.columns) == SITE_COLUMNS
    assert (a.source == "synthetic").all() and a.site_id.tolist() == list(range(25))
    pd.testing.assert_frame_equal(a, b)
    assert not a.equals(synthetic_sites(grid, pop, 25, 2.0, seed=7))


def test_synthetic_sites_spacing_and_population(grid, pop):
    s = synthetic_sites(grid, pop, 25, 2.0, seed=42)
    xy = s[["x_m", "y_m"]].to_numpy()
    d = np.hypot(*(xy[:, None, :] - xy[None, :, :]).transpose(2, 0, 1))
    np.fill_diagonal(d, np.inf)
    assert d.min() >= 2000
    i, j = grid.xy_to_index(s.x_m.to_numpy(), s.y_m.to_numpy())
    assert grid.in_bounds(i, j).all()
    assert (pop[i, j] > 0).all(), "towers only where people live"


def test_synthetic_sites_impossible_spacing_returns_fewer(grid, pop):
    s = synthetic_sites(grid, pop, 500, 8.0, seed=42)        # half of a ~19 km box at 8 km
    assert 0 < len(s) < 500


# --- claude: I/O + glue ----------------------------------------------------
def test_read_opencellid_headerless_gz(tmp_path):
    rows = "LTE,404,10,1,11,0,77.05,31.05,1000,5,1,0,0,0\nGSM,405,20,1,12,0,77.1,31.1,1000,5,1,0,0,0\n"
    p = tmp_path / "404.csv.gz"
    with gzip.open(p, "wt") as f:
        f.write(rows)
    df = read_opencellid([p])
    assert len(df) == 2 and df.radio.tolist() == ["LTE", "GSM"]


def test_build_sites_falls_back_to_synthetic(tmp_path, grid, pop):
    s = build_sites(grid, pop, tmp_path, TowersCfg(n_synthetic=10), seed=1)
    assert len(s) == 10 and (s.source == "synthetic").all()


def test_build_sites_uses_opencellid_when_present(tmp_path, grid, pop):
    rows = ("LTE,404,10,1,11,0,77.050,31.050,1000,5,1,0,0,0\n"
            "LTE,404,10,1,12,0,77.0505,31.0502,1000,5,1,0,0,0\n"   # ~50 m away -> same site
            "LTE,404,10,1,13,0,77.150,31.150,1000,5,1,0,0,0\n")
    with gzip.open(tmp_path / "404.csv.gz", "wt") as f:
        f.write(rows)
    s = build_sites(grid, pop, tmp_path, TowersCfg(), seed=1)
    assert len(s) == 2 and sorted(s.n_cells.tolist()) == [1, 2]


def test_read_opencellid_accepts_kaggle_headers(tmp_path):
    # claude: the Kaggle India mirror renames lon -> long, net -> mnc, samples -> sample
    from covergap.data.towers import read_opencellid

    p = tmp_path / "404.csv"
    p.write_text("radio,mcc,mnc,lac,cid,changeable_0,long,lat,range,sample,changeable_1,created,"
                 "updated,avgsignal\nLTE,404,45,1,2,0,77.1,31.1,1000,3,1,0,0,0\n")
    df = read_opencellid([p])
    assert list(df.columns) == ["radio", "mcc", "net", "lon", "lat", "samples"]
    assert df.lon.iloc[0] == 77.1 and df.net.iloc[0] == 45
