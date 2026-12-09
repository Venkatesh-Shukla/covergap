"""Candidate tower sites: local high points inside the study area, spaced apart.

Operators put rural masts on hilltops and ridges, because height buys line of sight.
A cell is a local high point when it is the highest cell within `peak_window_m`.
Peaks are then taken from highest to lowest, keeping only those at least
`min_spacing_m` from every peak already taken and from every existing site.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
from scipy.ndimage import maximum_filter

from covergap.grid import Grid

CANDIDATE_COLUMNS = ["cand_id", "i", "j", "x_m", "y_m", "lon", "lat", "elev_m"]


def local_peaks(dem: np.ndarray, window_cells: int) -> np.ndarray:
    """Boolean mask of cells equal to the maximum of their (w x w) neighbourhood."""
    w = max(int(window_cells), 1) | 1          # odd size
    return dem >= maximum_filter(dem, size=w, mode="nearest")


def spaced_pick(x: np.ndarray, y: np.ndarray, order: np.ndarray, min_spacing_m: float, n_max: int,
                blocked_xy: np.ndarray | None = None) -> list[int]:
    """Walk `order`; accept a point if it is >= min_spacing_m from all accepted / blocked points."""
    from scipy.spatial import cKDTree

    blocked = cKDTree(blocked_xy) if blocked_xy is not None and len(blocked_xy) else None
    acc: list[int] = []
    ax = np.empty(n_max)
    ay = np.empty(n_max)
    d2min = min_spacing_m ** 2
    for k in order:
        if blocked is not None and blocked.query([x[k], y[k]])[0] < min_spacing_m:
            continue
        m = len(acc)
        if m and np.min((ax[:m] - x[k]) ** 2 + (ay[:m] - y[k]) ** 2) < d2min:
            continue
        ax[m], ay[m] = x[k], y[k]
        acc.append(int(k))
        if len(acc) == n_max:
            break
    return acc


def candidate_sites(dem: np.ndarray, grid: Grid, study_mask: np.ndarray, existing_xy: np.ndarray,
                    n_max: int, peak_window_m: float, min_spacing_m: float) -> pd.DataFrame:
    """Up to n_max candidate sites (CANDIDATE_COLUMNS), highest first, ids 0..n-1."""
    peaks = local_peaks(dem, round(peak_window_m / grid.res_m)) & study_mask
    ii, jj = np.nonzero(peaks)
    X, Y = grid.cell_centers()
    x, y, z = X[ii, jj], Y[ii, jj], dem[ii, jj]
    order = np.argsort(-z, kind="stable")
    keep = spaced_pick(x, y, order, min_spacing_m, n_max, existing_xy)
    ii, jj, x, y, z = ii[keep], jj[keep], x[keep], y[keep], z[keep]
    lon, lat = grid._to_lonlat.transform(x, y)
    return pd.DataFrame({"cand_id": np.arange(len(keep)), "i": ii, "j": jj, "x_m": x, "y_m": y,
                         "lon": lon, "lat": lat, "elev_m": z})[CANDIDATE_COLUMNS]
