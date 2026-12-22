"""Build any district on a server that has no data/raw.  # claude: network + file I/O glue

The website (Streamlit Community Cloud) ships only deploy_data/:
  districts.csv         ADM2 names and bounding boxes (scripts/export_deploy.py --cloud-data)
  india_pop_500m.tif    WorldPop 2020, 100 m block-summed to 500 m
and reads elevation straight from the public Copernicus GLO-30 COGs on AWS over HTTP
(range requests through GDAL /vsicurl/, using the COG overviews closest to the grid).
Towers come from deploy_data/india_lte_cells.csv.gz (OpenCelliD India LTE cells, clustered
into sites like the desktop pipeline); synthetic ones only where no cells exist. Every model
step is the same code as the desktop pipeline (s01_build_layers): only where the rasters come
from differs.
"""

from __future__ import annotations

import math
import os
from collections.abc import Callable
from pathlib import Path

import numpy as np
import pandas as pd

from covergap.config import DEPLOY_DIR, BBox, Config, load_params, region_slug
from covergap.data.dem import DEM_DTYPE, fill_nodata
from covergap.data.layers import save_layers
from covergap.data.population import check_total, clean_counts, reproject_sum, total_inside_grid
from covergap.data.towers import cluster_sites, sites_from_clusters, synthetic_sites
from covergap.grid import Grid
from covergap.region import buffered_bbox, dem_tiles, region_epsg, tile_url

DISTRICTS_FILE = DEPLOY_DIR / "districts.csv"
POP_FILE = DEPLOY_DIR / "india_pop_500m.tif"
CELLS_FILE = DEPLOY_DIR / "india_lte_cells.csv.gz"
MAX_CELLS = 1_500_000      # keeps memory and build time sane on a 1-2 core free server
RES_STEP_M = 50.0          # coarser grids for big districts go up in 50 m steps
SYNTH_AREA_KM2 = 8100.0    # buffered area that gets towers.n_synthetic sites (Shimla-like)

GDAL_ENV = {
    "GDAL_DISABLE_READDIR_ON_OPEN": "EMPTY_DIR",   # no directory listing on S3
    "CPL_VSIL_CURL_ALLOWED_EXTENSIONS": ".tif",
    "GDAL_HTTP_MULTIRANGE": "YES",
    "GDAL_HTTP_MERGE_CONSECUTIVE_RANGES": "YES",
    "VSI_CACHE": "TRUE",
    "GDAL_HTTP_MAX_RETRY": "3",
    "GDAL_HTTP_RETRY_DELAY": "1",
}

Log = Callable[[str], None]


def districts() -> pd.DataFrame:
    """The shipped district table: name, label (unique), bbox columns, centroid lon/lat."""
    return pd.read_csv(DISTRICTS_FILE)


def cloud_ready() -> bool:
    return DISTRICTS_FILE.exists() and POP_FILE.exists()


def pick_resolution(bbox: BBox, base_res_m: float, max_cells: int = MAX_CELLS) -> float:
    """base_res_m, or the next 50 m step that keeps the buffered grid under max_cells."""
    w_km, h_km = _km_size(bbox)
    cells = (w_km * 1000 / base_res_m) * (h_km * 1000 / base_res_m)
    if cells <= max_cells:
        return float(base_res_m)
    res = base_res_m * math.sqrt(cells / max_cells)
    return float(math.ceil(res / RES_STEP_M) * RES_STEP_M)


def _km_size(bbox: BBox) -> tuple[float, float]:
    lon0, lat0, lon1, lat1 = bbox
    mid = math.radians((lat0 + lat1) / 2)
    return (lon1 - lon0) * 111.32 * math.cos(mid), (lat1 - lat0) * 110.57


def grid_lonlat_bounds(grid: Grid, pad_deg: float = 0.0) -> BBox:
    lon, lat = grid._to_lonlat.transform(
        [grid.x_min, grid.x_min, grid.x_max, grid.x_max],
        [grid.y_min, grid.y_max, grid.y_min, grid.y_max])
    return (min(lon) - pad_deg, min(lat) - pad_deg, max(lon) + pad_deg, max(lat) + pad_deg)


def remote_dem(grid: Grid, log: Log = print) -> np.ndarray:
    """Copernicus GLO-30 straight from AWS onto `grid` (bilinear), holes filled."""
    import rasterio
    from rasterio.enums import Resampling
    from rasterio.warp import reproject
    from rasterio.windows import from_bounds

    lon0, lat0, lon1, lat1 = grid_lonlat_bounds(grid, pad_deg=0.01)
    dem = np.full(grid.shape, np.nan, dtype=DEM_DTYPE)
    names = dem_tiles((lon0, lat0, lon1, lat1))
    with rasterio.Env(**GDAL_ENV):
        for n, name in enumerate(names, 1):
            log(f"elevation tile {n}/{len(names)}: {name.split('_10_')[1].replace('_00', '')}")
            try:
                src = rasterio.open(f"/vsicurl/{tile_url(name)}")
            except rasterio.errors.RasterioIOError:
                log("  (no tile: sea or outside the DEM)")
                continue
            with src:
                win = from_bounds(max(lon0, src.bounds.left), max(lat0, src.bounds.bottom),
                                  min(lon1, src.bounds.right), min(lat1, src.bounds.top),
                                  src.transform).round_offsets().round_lengths()
                if win.width <= 0 or win.height <= 0:
                    continue
                # read at about half the grid cell size: GDAL picks the matching overview
                px_m = abs(src.res[1]) * 110_570
                f = max(1, int(grid.res_m / 2 / px_m))
                out_shape = (max(1, win.height // f), max(1, win.width // f))
                arr = src.read(1, window=win, out_shape=out_shape,
                               resampling=Resampling.bilinear).astype(DEM_DTYPE)
                if src.nodata is not None:
                    arr[arr == src.nodata] = np.nan
                tr = src.window_transform(win) @ src.window_transform(win).scale(
                    win.width / out_shape[1], win.height / out_shape[0])
                part = np.full(grid.shape, np.nan, dtype=DEM_DTYPE)
                reproject(source=arr, destination=part, src_transform=tr, src_crs=src.crs,
                          src_nodata=np.nan, dst_transform=grid.affine, dst_crs=grid.crs,
                          dst_nodata=np.nan, resampling=Resampling.bilinear)
                take = np.isnan(dem) & ~np.isnan(part)
                dem[take] = part[take]
    if np.isnan(dem).all():
        raise RuntimeError("no elevation data could be read for this area")
    return fill_nodata(dem)


def shipped_population(grid: Grid) -> tuple[np.ndarray, float]:
    """People per grid cell from the shipped 500 m India raster, total preserved."""
    import rasterio
    from rasterio.windows import from_bounds

    lon0, lat0, lon1, lat1 = grid_lonlat_bounds(grid, pad_deg=0.02)
    with rasterio.open(POP_FILE) as src:
        win = from_bounds(lon0, lat0, lon1, lat1, src.transform).round_offsets().round_lengths()
        raw = src.read(1, window=win, boundless=True, fill_value=0).astype(np.float32)
        tr, crs = src.window_transform(win), src.crs
    clean = clean_counts(raw, None)
    pop = reproject_sum(clean, tr, crs, grid)
    # a 500 m source on a 200 m grid splits edge pixels: allow a slightly looser check
    change = check_total(total_inside_grid(clean, tr, grid), float(pop.sum()), tol=0.05)
    return pop, change


def real_sites(grid: Grid, cfg: Config) -> tuple[pd.DataFrame, str]:
    """OpenCelliD LTE cells inside the grid, clustered into sites (empty frame if none)."""
    if not CELLS_FILE.exists():
        return pd.DataFrame(), "synthetic"
    lon0, lat0, lon1, lat1 = grid_lonlat_bounds(grid)
    cells = pd.read_csv(CELLS_FILE)
    cells = cells[cells.lon.between(lon0, lon1) & cells.lat.between(lat0, lat1)]
    x, y = grid._to_utm.transform(cells.lon.to_numpy(), cells.lat.to_numpy())
    i, j = grid.xy_to_index(x, y)
    keep = grid.in_bounds(i, j)
    cells = cells.assign(x_m=x, y_m=y, radio=cfg.towers.radio)[keep].reset_index(drop=True)
    if cells.empty:
        return pd.DataFrame(), "synthetic"
    labels = cluster_sites(cells.x_m.to_numpy(), cells.y_m.to_numpy(), cfg.towers.cluster_radius_m)
    return sites_from_clusters(cells, labels, grid), "opencellid"


def build_district(label: str, out_root: Path = DEPLOY_DIR, log: Log = print) -> str:
    """Build the layers of one district (a districts.csv label) into out_root/<slug>/.

    Returns the region name to pass to load_params() / Scenario.load().
    """
    import yaml

    table = districts()
    row = table[table.label == label]
    if row.empty:
        raise KeyError(f"unknown district {label!r}")
    r = row.iloc[0]
    name = str(r["name"]) if label == r["name"] else label.split(" (")[0] + f" {r.lat:.1f}N"
    study: BBox = (float(r.lon_min), float(r.lat_min), float(r.lon_max), float(r.lat_max))

    base: Config = load_params()
    epsg = region_epsg(study, "auto")                      # UTM zone of the study centre
    big = buffered_bbox(study, base.radio.max_radius_km)
    res = pick_resolution(big, base.grid.resolution_m)
    grid = Grid(big, res, epsg)
    w_km, h_km = _km_size(study)
    log(f"{name}: {w_km:.0f} x {h_km:.0f} km district, grid {grid.ny} x {grid.nx} at {res:g} m "
        f"(EPSG:{epsg}, +{base.radio.max_radius_km:g} km buffer)")

    dem = remote_dem(grid, log)
    log(f"elevation {np.nanmin(dem):,.0f} to {np.nanmax(dem):,.0f} m")
    pop, change = shipped_population(grid)
    log(f"population {pop.sum():,.0f} in the buffered area (total kept within {100 * change:.1f}%)")
    sites, source = real_sites(grid, base)
    if len(sites):
        log(f"{len(sites)} tower sites from OpenCelliD LTE cells")
    else:
        # same site density as the prebuilt districts (n_synthetic per ~90 x 90 km buffered area)
        area_km2 = grid.nx * grid.ny * res**2 / 1e6
        n_sites = int(np.clip(round(base.towers.n_synthetic * area_km2 / SYNTH_AREA_KM2),
                              base.towers.n_synthetic, 4 * base.towers.n_synthetic))
        sites = synthetic_sites(grid, pop, n_sites, base.towers.synthetic_min_spacing_km,
                                base.placement.seed)
        source = "synthetic"
        log(f"no OpenCelliD cells here: {len(sites)} synthetic tower sites placed where people live")

    out_dir = Path(out_root) / region_slug(name)
    meta = {"region": name, "config_file": "config.yaml", "pop_file": POP_FILE.name,
            "pop_total_change": change, "towers_source": source, "n_sites": len(sites),
            "dem_source": "Copernicus GLO-30 (AWS COG, remote)", "built_on": "server"}
    save_layers(out_dir, grid, study, dem, pop, sites, meta)
    rec = {"region": {"name": name, "district": str(r["name"]), "bbox": list(study), "crs": "auto"},
           "grid": {"resolution_m": res}}
    (out_dir / "region.yaml").write_text(yaml.safe_dump(rec, sort_keys=False), encoding="utf-8")
    return name


def is_cloud() -> bool:
    """True when the raw data folder is absent (the deployed website) or forced by env."""
    from covergap.config import PROJECT_ROOT

    return os.environ.get("COVERGAP_CLOUD") == "1" or not (PROJECT_ROOT / "data" / "raw" / "pop").exists()


__all__ = ["build_district", "cloud_ready", "districts", "is_cloud", "pick_resolution",
           "remote_dem", "shipped_population"]
