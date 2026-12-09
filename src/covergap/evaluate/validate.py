"""Experiment 6 and the Phase 2 hook: score predicted coverage against Ookla tiles.

Ookla Open Data lists zoom-16 web-mercator tiles (~520 m in Shimla) in which phones ran
speed tests in a quarter. A tested tile had a working mobile data link: a POSITIVE.
A tile with no tests may simply have nobody there: a WEAK NEGATIVE. So the two numbers
are reported separately, never folded into one accuracy (CLAUDE.md section 8):

    tested_recall     share of tested tiles that the model predicts as covered (higher = better)
    empty_pred_share  share of empty, POPULATED tiles predicted as covered (lower = better,
                      but only weakly meaningful)

A tile counts as predicted covered when any grid cell in the 3 x 3 block around its centre
(about the tile's footprint at 200 m) meets the RSRP threshold.

score_against_ookla(region, params) is the stable entry point Phase 2 calls.
"""

from __future__ import annotations

import math
from pathlib import Path

import numpy as np
import pandas as pd

from covergap.config import Config, load_params, region_dir
from covergap.grid import Grid

ZOOM = 16
OOKLA_COLUMNS = ["quadkey", "tile_x", "tile_y", "avg_d_kbps", "tests", "devices"]


# ---------------------------------------------------------------------------
# claude: file I/O
# ---------------------------------------------------------------------------
def find_ookla_file(raw_dir: Path) -> Path | None:
    files = sorted((Path(raw_dir) / "ookla").glob("*_performance_mobile_tiles.parquet"))
    return files[-1] if files else None


def read_ookla_bbox(path: Path, bbox) -> pd.DataFrame:
    """Rows of an Ookla mobile-tiles parquet whose tile centre lies in the lon/lat bbox."""
    import pyarrow.dataset as ds

    lon0, lat0, lon1, lat1 = bbox
    f = ((ds.field("tile_x") >= lon0) & (ds.field("tile_x") <= lon1)
         & (ds.field("tile_y") >= lat0) & (ds.field("tile_y") <= lat1))
    return ds.dataset(path).to_table(columns=OOKLA_COLUMNS, filter=f).to_pandas()


def region_tiles(cfg: Config) -> pd.DataFrame:
    """Ookla tiles of the region's study bbox, cut once from the India-wide file and cached."""
    import hashlib

    key = hashlib.sha1(repr(tuple(round(v, 5) for v in cfg.region.bbox)).encode()).hexdigest()[:8]
    out = region_dir(cfg) / f"ookla_tiles_{key}.parquet"
    if out.exists():
        return pd.read_parquet(out)
    src = find_ookla_file(cfg.paths.raw_dir)
    if src is None:
        raise FileNotFoundError("No Ookla file in data/raw/ookla (see README: Ookla Open Data)")
    df = read_ookla_bbox(src, cfg.region.bbox)
    df.attrs["source"] = src.name
    out.parent.mkdir(parents=True, exist_ok=True)
    df.to_parquet(out, index=False)
    return df


# ---------------------------------------------------------------------------
# tile maths
# ---------------------------------------------------------------------------
def lonlat_to_tile(lon, lat, zoom: int = ZOOM) -> tuple[np.ndarray, np.ndarray]:
    """Web-mercator (slippy map) tile indices of points."""
    n = 2 ** zoom
    lon = np.asarray(lon, dtype=np.float64)
    lat_r = np.radians(np.asarray(lat, dtype=np.float64))
    tx = np.floor((lon + 180.0) / 360.0 * n).astype(np.int64)
    ty = np.floor((1.0 - np.arcsinh(np.tan(lat_r)) / math.pi) / 2.0 * n).astype(np.int64)
    return tx, ty


def tile_center(tx, ty, zoom: int = ZOOM) -> tuple[np.ndarray, np.ndarray]:
    """lon/lat of the centre of tiles (tx, ty)."""
    n = 2 ** zoom
    tx = np.asarray(tx, dtype=np.float64) + 0.5
    ty = np.asarray(ty, dtype=np.float64) + 0.5
    lon = tx / n * 360.0 - 180.0
    lat = np.degrees(np.arctan(np.sinh(math.pi * (1 - 2 * ty / n))))
    return lon, lat


def all_tiles(bbox, zoom: int = ZOOM) -> tuple[np.ndarray, np.ndarray]:
    """(tx, ty) of every tile whose centre lies in the bbox."""
    lon0, lat0, lon1, lat1 = bbox
    x0, y1 = lonlat_to_tile(lon0, lat0, zoom)
    x1, y0 = lonlat_to_tile(lon1, lat1, zoom)
    tx, ty = np.meshgrid(np.arange(x0, x1 + 1), np.arange(y0, y1 + 1))
    lon, lat = tile_center(tx, ty, zoom)
    keep = (lon >= lon0) & (lon <= lon1) & (lat >= lat0) & (lat <= lat1)
    return tx[keep], ty[keep]


def block_max(covered: np.ndarray, size: int = 3) -> np.ndarray:
    """True where any cell of the size x size block around a cell is True."""
    from scipy.ndimage import maximum_filter

    return maximum_filter(covered.astype(np.uint8), size=size, mode="constant") > 0


def score_tiles(covered: np.ndarray, pop: np.ndarray, grid: Grid, tiles: pd.DataFrame, bbox) -> dict:
    """tested_recall, empty_pred_share and counts for one coverage map."""
    cov3 = block_max(covered)
    pop3 = block_max(pop > 0)

    def lookup(arr, lon, lat):
        i, j = grid.to_index(lon, lat)
        ok = grid.in_bounds(i, j)
        out = np.zeros(len(np.atleast_1d(lon)), dtype=bool)
        out[ok] = arr[i[ok], j[ok]]
        return out, ok

    t_cov, t_ok = lookup(cov3, tiles.tile_x.to_numpy(), tiles.tile_y.to_numpy())
    tx, ty = all_tiles(bbox)
    tested = set(zip(*lonlat_to_tile(tiles.tile_x.to_numpy(), tiles.tile_y.to_numpy()), strict=True))
    empty = np.array([(a, b) not in tested for a, b in zip(tx, ty, strict=True)], dtype=bool)
    elon, elat = tile_center(tx[empty], ty[empty])
    e_cov, e_ok = lookup(cov3, elon, elat)
    e_pop, _ = lookup(pop3, elon, elat)
    sel = e_ok & e_pop
    n_t = int(t_ok.sum())
    return {
        "n_tested_tiles": n_t,
        "tested_recall": float(t_cov[t_ok].mean()) if n_t else float("nan"),
        "n_empty_populated_tiles": int(sel.sum()),
        "empty_pred_share": float(e_cov[sel].mean()) if sel.any() else float("nan"),
        "n_tiles": int(len(tx)),
    }


# ---------------------------------------------------------------------------
# the Phase 2 hook
# ---------------------------------------------------------------------------
def score_against_ookla(region: str | None = None, params: Config | dict | None = None) -> dict:
    """Score the EXISTING network's predicted coverage for `region` against Ookla tiles.

    Args:
        region: region name; its layers must exist (scripts/s01_build_layers.py).
        params: None -> load_params(region); a dict -> merged over load_params(region)
                (e.g. {"radio": {"clutter_loss_db": 6}}); a Config -> used as is.
    Returns:
        dict with tested_recall, empty_pred_share, n_tested_tiles, n_empty_populated_tiles,
        n_tiles, model, params_file.
    """
    from covergap.pipeline import Scenario

    if isinstance(params, Config):
        cfg = params
    else:
        cfg = load_params(region, overrides=params if isinstance(params, dict) else None)
    sc = Scenario.load(cfg)
    covered = sc.existing_covered(cfg.model)
    tiles = region_tiles(cfg)
    out = score_tiles(covered, sc.pop, sc.grid, tiles, cfg.region.bbox)
    out.update(model=cfg.model, params_file=str(cfg.source_file), region=cfg.region.name)
    return out
