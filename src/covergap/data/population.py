"""Population layer: WorldPop 2020 counts resampled onto the grid, total preserved.

Stage 1. `# claude:` = file I/O; TODO(you) = the resampling logic.

WorldPop rasters hold PEOPLE PER PIXEL (counts, not density), in EPSG:4326,
nodata = -99999. Because they are counts, resampling must SUM, never average:
averaging 4 pixels of 25 people would give 25, not 100.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np

from covergap.grid import Grid

POP_DTYPE = np.float32
TOTAL_TOLERANCE = 0.02  # plan: regional total may change by under 2 %


# ---------------------------------------------------------------------------
# claude: file I/O
# ---------------------------------------------------------------------------
def pick_population_file(pop_dir: Path) -> Path:
    """Prefer the 100 m constrained raster, else the 1 km one."""
    pop_dir = Path(pop_dir)
    for name in ("ind_ppp_2020_constrained.tif", "ind_ppp_2020_1km_Aggregated_UNadj.tif"):
        if (pop_dir / name).exists():
            return pop_dir / name
    raise FileNotFoundError(f"No WorldPop file in {pop_dir}; run s00_download_data.py --download pop100m")


def read_window(path: Path, grid: Grid, pad_deg: float = 0.02):
    """Read only the part of an India-wide raster that covers the grid (plus a small pad).

    Returns:
        (array float32 (rows, cols) with nodata as-is, affine transform, crs, nodata value)
    """
    import rasterio
    from rasterio.windows import from_bounds

    lon, lat = grid._to_lonlat.transform(
        [grid.x_min, grid.x_min, grid.x_max, grid.x_max],
        [grid.y_min, grid.y_max, grid.y_min, grid.y_max])
    with rasterio.open(path) as src:
        win = from_bounds(min(lon) - pad_deg, min(lat) - pad_deg,
                          max(lon) + pad_deg, max(lat) + pad_deg, src.transform)
        win = win.round_offsets().round_lengths()
        arr = src.read(1, window=win, boundless=True, fill_value=src.nodata).astype(POP_DTYPE)
        return arr, src.window_transform(win), src.crs, src.nodata


# ---------------------------------------------------------------------------
# TODO(you) #P1  (~15 min)
# ---------------------------------------------------------------------------
def clean_counts(pop: np.ndarray, nodata: float | None) -> np.ndarray:
    """Return a copy where nodata, NaN and negative values are 0 people.

    # TODO(you): copy as float32; set cells == nodata (if nodata is not None), NaN cells,
    #   and cells < 0 to 0.  Worked example: [[5, -99999], [nan, 2]] (nodata -99999)
    #   -> [[5, 0], [0, 2]]
    """
    data = pop.astype(POP_DTYPE, copy=True)
    if nodata is not None:
        data[data == nodata] = 0
    data[np.isnan(data)] = 0
    data[data < 0] = 0
    return data


def reproject_sum(pop: np.ndarray, src_transform, src_crs, grid: Grid) -> np.ndarray:
    """Resample a CLEAN count raster onto `grid`, preserving the total number of people.

    Returns:
        float32 array of shape grid.shape, people per grid cell, >= 0, no NaN.

    # TODO(you):
    #   Same rasterio.warp.reproject call as dem.reproject_to_grid, but
    #     resampling=Resampling.sum, src_nodata=None and a destination of zeros
    #   (pop is already clean, so 0 is a real value, not "missing").
    #   Afterwards clip tiny negatives from floating-point error: np.maximum(dst, 0).
    # Worked example: 4 source pixels of 25 people inside one 200 m cell -> 100 in that cell.
    """
    from rasterio.warp import Resampling, reproject

    dst = np.zeros(grid.shape, dtype=POP_DTYPE)
    reproject(source=pop.astype(POP_DTYPE), destination=dst,
              src_transform=src_transform, src_crs=src_crs, src_nodata=None,
              dst_transform=grid.affine, dst_crs=grid.crs, dst_nodata=None,
              resampling=Resampling.sum)
    return np.maximum(dst, 0)


# ---------------------------------------------------------------------------
# TODO(you) #P2  (~20 min)
# ---------------------------------------------------------------------------
def total_inside_grid(pop: np.ndarray, src_transform, grid: Grid) -> float:
    """Sum of the source pixels whose CENTRE falls inside the grid footprint.

    The source window is a lon/lat rectangle and the grid is a UTM rectangle, so they do
    not cover the same ground. This gives the fair "before" total to compare with the
    resampled grid total.

    # TODO(you):
    #   rows, cols = np.indices(pop.shape)
    #   pixel centres in lon/lat: lon, lat = src_transform @ (cols + 0.5, rows + 0.5)
    #     (rasterio's Affine takes (col, row) and broadcasts over arrays)
    #   x, y = grid._to_utm.transform(lon, lat);  i, j = grid.xy_to_index(x, y)
    #   return float(pop[grid.in_bounds(i, j)].sum())
    # Worked example (test): a source that lies entirely inside the grid -> pop.sum().
    """
    rows, cols = np.indices(pop.shape)
    lon, lat = src_transform * (cols + 0.5, rows + 0.5)
    x, y = grid._to_utm.transform(lon, lat)
    i, j = grid.xy_to_index(x, y)
    return float(pop[grid.in_bounds(i, j)].sum())


def check_total(before: float, after: float, tol: float = TOTAL_TOLERANCE) -> float:
    """Relative change |after - before| / before. Raise ValueError if it exceeds `tol`.

    # TODO(you): if before == 0, return 0.0 when after == 0, else raise ValueError.
    #   Worked example: check_total(1000, 1015) -> 0.015;  check_total(1000, 1030) -> ValueError
    """
    if before == 0:
        if after == 0:
            return 0.0
        raise ValueError(f"population total changed from 0 to {after}")
    change = abs(after - before) / before
    if change > tol:
        raise ValueError(f"population total changed by {100 * change:.2f}% (> {100 * tol:.0f}%): "
                         f"{before:,.0f} -> {after:,.0f}")
    return float(change)


# ---------------------------------------------------------------------------
# claude: glue
# ---------------------------------------------------------------------------
def build_population(grid: Grid, pop_dir: Path) -> tuple[np.ndarray, Path, float]:
    """Full pipeline. Returns (pop grid, file used, relative change of the total)."""
    path = pick_population_file(pop_dir)
    raw, transform, crs, nodata = read_window(path, grid)
    clean = clean_counts(raw, nodata)
    out = reproject_sum(clean, transform, crs, grid)
    before = total_inside_grid(clean, transform, grid)
    change = check_total(before, float(out.sum()))
    print(f"  population: {path.name}  total {before:,.0f} -> {out.sum():,.0f} ({100 * change:.2f}%)")
    return out, path, change
