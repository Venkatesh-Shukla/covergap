"""DEM layer: mosaic Copernicus GLO-30 tiles, reproject onto the grid, fill holes.

Stage 1. `# claude:` = file I/O and glue; TODO(you) = the raster logic.

Copernicus GLO-30 is a SURFACE model (treetops, rooftops), in metres above the
EGM2008 geoid, in EPSG:4326 at 1 arc-second (~30 m). Nodata is rare (sea, voids).
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import scipy

from covergap.grid import Grid

DEM_DTYPE = np.float32


# ---------------------------------------------------------------------------
# claude: file I/O
# ---------------------------------------------------------------------------
def find_tile_files(dem_dir: Path, names: list[str]) -> list[Path]:
    """Paths of the tiles that exist on disk. Raises if none of them do."""
    paths = [Path(dem_dir) / f"{n}.tif" for n in names]
    found = [p for p in paths if p.exists()]
    missing = [p.name for p in paths if not p.exists()]
    if not found:
        raise FileNotFoundError(f"No DEM tiles in {dem_dir}; run scripts/s00_download_data.py "
                                f"--download dem. Wanted: {names}")
    if missing:
        print(f"  ! DEM tiles missing (sea or not downloaded): {missing}")
    return found


def mosaic_tiles(paths: list[Path]):
    """Merge tiles into one array.

    Returns:
        (array float32 of shape (rows, cols), affine transform, crs, nodata) with nodata
        cells already set to NaN.
    """
    import rasterio
    from rasterio.merge import merge

    srcs = [rasterio.open(p) for p in paths]
    try:
        nodata = srcs[0].nodata
        arr, transform = merge(srcs, nodata=nodata)
        crs = srcs[0].crs
    finally:
        for s in srcs:
            s.close()
    arr = arr[0].astype(DEM_DTYPE)
    if nodata is not None:
        arr[arr == nodata] = np.nan
    return arr, transform, crs, np.nan


# ---------------------------------------------------------------------------
# TODO(you) #D1  (~15 min)
# ---------------------------------------------------------------------------
def reproject_to_grid(src: np.ndarray, src_transform, src_crs, grid: Grid) -> np.ndarray:
    """Resample a source raster onto `grid` with BILINEAR interpolation.

    Args:
        src: float array (rows, cols), NaN = nodata.
        src_transform, src_crs: georeferencing of `src` (from mosaic_tiles).
        grid: target Grid (UTM).

    Returns:
        float32 array of shape grid.shape, NaN where the source has no data.

    # TODO(you):
    #   from rasterio.warp import reproject, Resampling
    #   dst = np.full(grid.shape, np.nan, dtype=DEM_DTYPE)
    #   reproject(source=src, destination=dst,
    #             src_transform=..., src_crs=..., src_nodata=np.nan,
    #             dst_transform=grid.affine, dst_crs=grid.crs, dst_nodata=np.nan,
    #             resampling=Resampling.bilinear)
    #   return dst
    # Why bilinear: elevation is a smooth field; nearest would add 30 m steps,
    #   and those steps would show up as fake knife edges in Stage 3.
    # Worked example (test): a source whose height is 1000 + 100 * (lon - 77) m gives
    #   a grid cell centred at lon 77.25 a height of 1025 m (within 1 m).
    """
    from rasterio.warp import reproject, Resampling
    dst = np.full(grid.shape, np.nan, dtype=DEM_DTYPE)
    reproject(source=src, destination=dst,
              src_transform=src_transform, src_crs=src_crs, src_nodata=np.nan,
              dst_transform=grid.affine, dst_crs=grid.crs, dst_nodata=np.nan,
              resampling=Resampling.bilinear)
    return dst


# ---------------------------------------------------------------------------
# TODO(you) #D2  (~15 min)
# ---------------------------------------------------------------------------
def fill_nodata(dem: np.ndarray) -> np.ndarray:
    """Replace every NaN with the value of the NEAREST valid cell. Returns a new array.

    Raises:
        ValueError: if every cell is NaN (nothing to fill from).

    # TODO(you):
    #   mask = np.isnan(dem)
    #   if no NaN -> return dem.copy();  if all NaN -> ValueError
    #   scipy.ndimage.distance_transform_edt(mask, return_distances=False, return_indices=True)
    #     returns `idx` of shape (2, ny, nx): for every cell, the (row, col) of the nearest
    #     cell where mask is False (i.e. the nearest VALID cell).
    #   filled = dem[idx[0], idx[1]]   (fancy indexing does the whole fill in one line)
    # Worked example (test):
    #   [[10, nan, nan, 40]] -> [[10, 10, 40, 40]]
    """

    mask = np.isnan(dem)
    if not np.any(mask):
        return dem.copy()
    if not np.any(~mask):
        raise ValueError("All cells are NaN")

    idx = scipy.ndimage.distance_transform_edt(mask, return_distances=False, return_indices=True)
    filled = dem[idx[0], idx[1]]
    return filled

# ---------------------------------------------------------------------------
# claude: glue
# ---------------------------------------------------------------------------
def build_dem(grid: Grid, dem_dir: Path) -> np.ndarray:
    """Full DEM pipeline for a grid: tiles under the grid -> mosaic -> reproject -> fill."""
    from covergap.region import dem_tiles

    lon, lat = grid._to_lonlat.transform(
        [grid.x_min, grid.x_min, grid.x_max, grid.x_max],
        [grid.y_min, grid.y_max, grid.y_min, grid.y_max])
    names = dem_tiles((min(lon), min(lat), max(lon), max(lat)))
    arr, transform, crs, _ = mosaic_tiles(find_tile_files(dem_dir, names))
    dem = reproject_to_grid(arr, transform, crs, grid)
    n_holes = int(np.isnan(dem).sum())
    if n_holes:
        print(f"  DEM: filling {n_holes} nodata cells ({100 * n_holes / dem.size:.2f}%)")
    return fill_nodata(dem)


__all__ = ["build_dem", "fill_nodata", "find_tile_files", "mosaic_tiles",
           "reproject_to_grid"]
