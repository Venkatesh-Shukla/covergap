"""Coverage engine: per-tower path-loss windows -> received power -> best server -> gaps.

A "window" is the square of cells within max_radius_km of a tower; cells of the square
outside the circle get +inf loss (-inf received power). Path-loss windows depend only on
geometry and model parameters, NOT on transmit power or threshold, so they are computed
once per (model, site) and cached; thresholds and powers are cheap to change afterwards.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass
from pathlib import Path

import numpy as np

from covergap.config import RadioCfg
from covergap.grid import Grid
from covergap.propagation.pathloss import empirical_db
from covergap.propagation.terrain import frac_index, terrain_window_numba, window_bounds

MODELS = ("hata", "terrain")


@dataclass
class Windows:
    """Path loss of N transmitters, each on its own window of the grid."""
    bounds: np.ndarray          # (N, 4) int: i0, i1, j0, j1
    pl: list[np.ndarray]        # N float32 arrays, dB (inf outside the radius)
    model: str

    def __len__(self) -> int:
        return len(self.pl)


def hata_window(grid: Grid, x_m: float, y_m: float, radio: RadioCfg, bounds=None):
    """Terrain-blind Hata/COST-231 loss over the tower's window (inf beyond max_radius)."""
    radius_m = radio.max_radius_km * 1000.0
    i0, i1, j0, j1 = b = bounds or window_bounds(grid, x_m, y_m, radius_m)
    fi, fj = frac_index(grid, x_m, y_m)
    ii, jj = np.mgrid[i0:i1, j0:j1]
    d_m = grid.res_m * np.hypot(ii - fi, jj - fj)
    pl = empirical_db(d_m / 1000.0, radio.freq_mhz, radio.tower_height_m, radio.rx_height_m,
                      radio.hata_env, warn=False)
    return b, np.where(d_m <= radius_m, pl, np.inf)


def path_loss_window(model: str, dem: np.ndarray, grid: Grid, x_m: float, y_m: float,
                     radio: RadioCfg):
    if model == "hata":
        return hata_window(grid, x_m, y_m, radio)
    if model == "terrain":
        return terrain_window_numba(dem, grid, x_m, y_m, radio)
    raise ValueError(f"unknown model {model!r}; use one of {MODELS}")


def compute_windows(model: str, dem: np.ndarray, grid: Grid, x_m, y_m, radio: RadioCfg) -> Windows:
    bounds, pls = [], []
    for x, y in zip(np.asarray(x_m, float), np.asarray(y_m, float), strict=True):
        b, pl = path_loss_window(model, dem, grid, x, y, radio)
        bounds.append(b)
        pls.append(pl.astype(np.float32))
    return Windows(np.asarray(bounds, dtype=np.int64).reshape(-1, 4), pls, model)


def _cache_key(model, grid, x_m, y_m, radio, dem) -> str:
    rel = {k: v for k, v in asdict(radio).items()
           if k not in ("tx_power_dbm", "tx_gain_dbi", "cable_loss_db", "rx_gain_dbi",
                        "threshold_dbm")}
    h = hashlib.sha1()
    h.update(json.dumps([model, grid.epsg, grid.res_m, grid.x_min, grid.y_max, grid.nx, grid.ny,
                         rel], sort_keys=True).encode())
    h.update(np.round(np.asarray(x_m, float), 2).tobytes())
    h.update(np.round(np.asarray(y_m, float), 2).tobytes())
    h.update(np.asarray(dem[::17, ::17], np.float32).tobytes())
    return h.hexdigest()[:16]


def cached_windows(cache_dir: Path | None, model: str, dem, grid, x_m, y_m, radio) -> Windows:
    """compute_windows with an .npz cache keyed by everything that changes path loss.  # claude: I/O"""
    if cache_dir is None:
        return compute_windows(model, dem, grid, x_m, y_m, radio)
    cache_dir = Path(cache_dir)
    path = cache_dir / f"pl_{model}_{_cache_key(model, grid, x_m, y_m, radio, dem)}.npz"
    if path.exists():
        z = np.load(path)
        b = z["bounds"]
        flat, sizes = z["flat"], (b[:, 1] - b[:, 0]) * (b[:, 3] - b[:, 2])
        offs = np.concatenate([[0], np.cumsum(sizes)])
        pls = [flat[offs[k]:offs[k + 1]].reshape(b[k, 1] - b[k, 0], b[k, 3] - b[k, 2])
               for k in range(len(b))]
        return Windows(b, pls, model)
    w = compute_windows(model, dem, grid, x_m, y_m, radio)
    cache_dir.mkdir(parents=True, exist_ok=True)
    flat = np.concatenate([p.ravel() for p in w.pl]) if len(w) else np.zeros(0, np.float32)
    np.savez(path, bounds=w.bounds, flat=flat)
    return w


# ---------------------------------------------------------------------------
# received power, best server, gaps
# ---------------------------------------------------------------------------
def eirp_dbm(radio: RadioCfg) -> float:
    """P_tx + G_tx - L_cable (43 + 17 - 3 = 57 dBm by default), total over the carrier."""
    return radio.tx_power_dbm + radio.tx_gain_dbi - radio.cable_loss_db


def re_share_db(radio: RadioCfg) -> float:
    """10 log10(12 N_RB): power of ONE resource element relative to the whole carrier.

    10 MHz LTE: 50 RB x 12 subcarriers = 600 -> 27.8 dB.
    """
    return 10.0 * np.log10(12 * radio.n_resource_blocks)


def rx_power_dbm(pl_db, radio: RadioCfg) -> np.ndarray:
    """RSRP = P_tx - 10 log10(12 N_RB) + G_tx - L_cable + G_rx - PL  (dBm). inf loss -> -inf.

    The coverage threshold (radio.threshold_dbm) is an RSRP, the quantity phones report
    and operators plan with, so the carrier power is split over its resource elements.
    """
    return eirp_dbm(radio) - re_share_db(radio) + radio.rx_gain_dbi - np.asarray(pl_db)


def max_path_loss_db(radio: RadioCfg) -> float:
    """Largest loss that still meets the threshold: 57 - 27.8 + 100 = 129.2 dB by default."""
    return eirp_dbm(radio) - re_share_db(radio) + radio.rx_gain_dbi - radio.threshold_dbm


def best_server(windows: Windows, grid: Grid, radio: RadioCfg, subset=None) -> np.ndarray:
    """Cell-wise maximum received power (dBm) over towers; -inf where no tower reaches."""
    best_pl = np.full(grid.shape, np.inf, dtype=np.float32)
    idx = range(len(windows)) if subset is None else subset
    for k in idx:
        i0, i1, j0, j1 = windows.bounds[k]
        np.minimum(best_pl[i0:i1, j0:j1], windows.pl[k], out=best_pl[i0:i1, j0:j1])
    return rx_power_dbm(best_pl, radio).astype(np.float32)


def covered_mask(best_dbm: np.ndarray, threshold_dbm: float) -> np.ndarray:
    return best_dbm >= threshold_dbm


def gap_stats(covered: np.ndarray, pop: np.ndarray, grid: Grid, mask: np.ndarray | None = None) -> dict:
    """Population and area with / without coverage, inside `mask` (the study box)."""
    m = np.ones_like(covered, bool) if mask is None else mask
    pop_total = float(pop[m].sum())
    pop_cov = float(pop[m & covered].sum())
    n_cells = int(m.sum())
    n_cov = int((m & covered).sum())
    return {
        "pop_total": pop_total,
        "pop_covered": pop_cov,
        "pop_uncovered": pop_total - pop_cov,
        "pop_covered_share": pop_cov / pop_total if pop_total else 0.0,
        "area_km2": n_cells * grid.cell_area_km2,
        "area_covered_km2": n_cov * grid.cell_area_km2,
        "area_uncovered_km2": (n_cells - n_cov) * grid.cell_area_km2,
        "area_covered_share": n_cov / n_cells if n_cells else 0.0,
    }
