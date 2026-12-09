"""Terrain-aware path loss: FSPL + dominant knife-edge diffraction + clutter.

For every transmitter -> receiver path we sample the DEM along the straight line, add the
Earth bulge, and find the point that sticks out most above (or comes closest to) the
line of sight. Its Fresnel-Kirchhoff parameter v gives the knife-edge loss J(v)
(ITU-R P.526 approximation).

Over open, flat ground the ray reflected off the ground cancels the direct ray, and loss
grows at 40 dB/decade beyond the breakpoint (plane-earth / two-ray model):
    L_pe = 40 log10(d) - 20 log10(h_te) - 20 log10(h_r)          (metres)
with h_te = height of the transmit antenna above the RECEIVER's ground, at least the mast
height. A hilltop mast above a valley has a large h_te, so free space governs there; on
the plains h_te ~ mast height and plane-earth governs. Total loss:
    L = max(FSPL + J(v_max), L_pe) + clutter + offset
(the max avoids counting an obstruction and the ground ray twice). Set
radio.ground_reflection = false for the pure FSPL + knife-edge model of the plan.

Three implementations of the SAME maths (Experiment 4 times them against each other):
    terrain_window_python   pure Python loops (reference for speed only)
    terrain_window_numpy    NumPy, vectorised over all cells of the window
    terrain_window_numba    Numba @njit(parallel=True), the one the pipeline uses

Index-space convention: a UTM point (x, y) has fractional grid indices
    fi = (y_max - y) / res - 0.5,   fj = (x - x_min) / res - 0.5
so integer (i, j) is a cell centre, and the DEM is interpolated bilinearly between centres.

The DEM is a SURFACE model (treetops, rooftops): clutter loss is kept modest so forests
and towns are not counted twice (CLAUDE.md section 8).
"""

from __future__ import annotations

import math

import numpy as np
from numba import njit, prange

from covergap.grid import Grid

C_LIGHT = 299_792_458.0
EARTH_RADIUS_M = 6_371_000.0
D_MIN_M = 1.0  # receiver in the tower's own cell: floor the distance


# ---------------------------------------------------------------------------
# single-path building blocks (NumPy, used by tests and as the readable reference)
# ---------------------------------------------------------------------------
def wavelength_m(f_mhz: float) -> float:
    """lambda = c / f; 900 MHz -> 0.333 m."""
    return C_LIGHT / (f_mhz * 1e6)


def frac_index(grid: Grid, x_m, y_m) -> tuple[np.ndarray, np.ndarray]:
    """Fractional (fi, fj) of UTM points; integers are cell centres."""
    fi = (grid.y_max - np.asarray(y_m, dtype=np.float64)) / grid.res_m - 0.5
    fj = (np.asarray(x_m, dtype=np.float64) - grid.x_min) / grid.res_m - 0.5
    return fi, fj


def bilinear(dem: np.ndarray, fi, fj) -> np.ndarray:
    """Bilinear DEM height at fractional indices (clamped to the grid edge). Vectorised."""
    ny, nx = dem.shape
    fi = np.clip(np.asarray(fi, dtype=np.float64), 0, ny - 1)
    fj = np.clip(np.asarray(fj, dtype=np.float64), 0, nx - 1)
    i0 = np.minimum(np.floor(fi).astype(np.int64), ny - 2 if ny > 1 else 0)
    j0 = np.minimum(np.floor(fj).astype(np.int64), nx - 2 if nx > 1 else 0)
    i1 = np.minimum(i0 + 1, ny - 1)
    j1 = np.minimum(j0 + 1, nx - 1)
    di, dj = fi - i0, fj - j0
    return ((1 - di) * (1 - dj) * dem[i0, j0] + (1 - di) * dj * dem[i0, j1]
            + di * (1 - dj) * dem[i1, j0] + di * dj * dem[i1, j1])


def sample_profile(dem: np.ndarray, grid: Grid, tx_xy, rx_xy, step_m: float):
    """Distances (m) from the transmitter and DEM heights (m) along tx -> rx.

    n = max(int(D / step_m), 1) segments, so n + 1 points including both ends.
    Returns (d_m, z_m), each of shape (n + 1,).
    """
    (x0, y0), (x1, y1) = tx_xy, rx_xy
    dist = math.hypot(x1 - x0, y1 - y0)
    n = max(int(dist / step_m), 1)
    t = np.arange(n + 1) / n
    fi, fj = frac_index(grid, x0 + t * (x1 - x0), y0 + t * (y1 - y0))
    return t * dist, bilinear(dem, fi, fj)


def earth_bulge_m(d1_m, d2_m, k: float = 4.0 / 3.0) -> np.ndarray:
    """Height of the Earth's curvature bump at a point: d1 d2 / (2 k R).

    Midway on a 20 km path with k = 4/3: 10e3 * 10e3 / (2 * 4/3 * 6371e3) = 5.9 m.
    """
    return np.asarray(d1_m) * np.asarray(d2_m) / (2.0 * k * EARTH_RADIUS_M)


def clearance_m(d_m: np.ndarray, z_m: np.ndarray, h_tx: float, h_rx: float,
                k: float = 4.0 / 3.0) -> np.ndarray:
    """Height of each INTERIOR profile point above the tx-rx line (positive = obstructs).

    h = z + bulge - line,  line = (z_0 + h_tx) + t * ((z_n + h_rx) - (z_0 + h_tx)).
    """
    dist = d_m[-1]
    t = d_m[1:-1] / dist
    a, b = z_m[0] + h_tx, z_m[-1] + h_rx
    d1 = d_m[1:-1]
    return z_m[1:-1] + earth_bulge_m(d1, dist - d1, k) - (a + t * (b - a))


def los_clear(d_m, z_m, h_tx: float, h_rx: float, k: float = 4.0 / 3.0) -> bool:
    """True when no interior point rises above the line of sight."""
    h = clearance_m(np.asarray(d_m), np.asarray(z_m), h_tx, h_rx, k)
    return bool(h.size == 0 or h.max() <= 0)


def fresnel_v(h_m, d1_m, d2_m, lam_m: float) -> np.ndarray:
    """v = h * sqrt(2 (d1 + d2) / (lambda d1 d2))."""
    d1, d2 = np.asarray(d1_m, dtype=np.float64), np.asarray(d2_m, dtype=np.float64)
    return np.asarray(h_m) * np.sqrt(2.0 * (d1 + d2) / (lam_m * d1 * d2))


def knife_edge_db(v) -> np.ndarray:
    """ITU-R P.526: J(v) = 6.9 + 20 log10(sqrt((v-0.1)^2 + 1) + v - 0.1) for v > -0.78, else 0.

    J(0) = 6.0 dB (grazing incidence: the edge just touches the line of sight).
    """
    v = np.asarray(v, dtype=np.float64)
    j = 6.9 + 20.0 * np.log10(np.sqrt((v - 0.1) ** 2 + 1.0) + v - 0.1)
    return np.where(v > -0.78, j, 0.0)


def diffraction_db(d_m, z_m, h_tx: float, h_rx: float, f_mhz: float,
                   k: float = 4.0 / 3.0) -> float:
    """Single dominant knife edge: J of the largest v over the interior points (0 if none)."""
    d_m, z_m = np.asarray(d_m), np.asarray(z_m)
    if len(d_m) < 3:
        return 0.0
    h = clearance_m(d_m, z_m, h_tx, h_rx, k)
    d1 = d_m[1:-1]
    v = fresnel_v(h, d1, d_m[-1] - d1, wavelength_m(f_mhz))
    return float(knife_edge_db(v.max()))


def plane_earth_db(d_m, h_te_m, h_r_m) -> np.ndarray:
    """Plane-earth (two-ray, beyond breakpoint) loss: 40 log d - 20 log h_te - 20 log h_r.

    10 km, h_te 30 m, h_r 1.5 m: 160 - 29.54 - 3.52 = 126.94 dB.
    """
    return (40.0 * np.log10(np.maximum(d_m, D_MIN_M)) - 20.0 * np.log10(np.maximum(h_te_m, 1.0))
            - 20.0 * np.log10(np.maximum(h_r_m, 0.1)))


def effective_tx_height_m(z_tx_ground: float, h_tx: float, z_rx_ground: float) -> float:
    """Transmit antenna height above the receiver's ground, never below the mast height."""
    return max(z_tx_ground + h_tx - z_rx_ground, h_tx)


def terrain_loss_db(dem: np.ndarray, grid: Grid, tx_xy, rx_xy, h_tx: float, h_rx: float,
                    f_mhz: float, k: float, step_m: float, clutter_db: float,
                    offset_db: float = 0.0, ground_reflection: bool = True) -> float:
    """Total loss of one path: max(FSPL + J(v_max), plane-earth) + clutter + offset (dB)."""
    from covergap.propagation.pathloss import fspl_db

    d_m, z_m = sample_profile(dem, grid, tx_xy, rx_xy, step_m)
    dist = max(float(d_m[-1]), D_MIN_M)
    loss = float(fspl_db(dist / 1000.0, f_mhz) + diffraction_db(d_m, z_m, h_tx, h_rx, f_mhz, k))
    if ground_reflection:
        h_te = effective_tx_height_m(float(z_m[0]), h_tx, float(z_m[-1]))
        loss = max(loss, float(plane_earth_db(dist, h_te, h_rx)))
    return loss + clutter_db + offset_db


# ---------------------------------------------------------------------------
# window kernels: path loss from one transmitter to every cell of a square window
# ---------------------------------------------------------------------------
def window_bounds(grid: Grid, x_m: float, y_m: float, radius_m: float) -> tuple[int, int, int, int]:
    """(i0, i1, j0, j1): the square of cells within radius_m of (x, y), clipped to the grid."""
    fi, fj = frac_index(grid, x_m, y_m)
    r = radius_m / grid.res_m
    i0, i1 = max(int(np.floor(fi - r)), 0), min(int(np.ceil(fi + r)) + 1, grid.ny)
    j0, j1 = max(int(np.floor(fj - r)), 0), min(int(np.ceil(fj + r)) + 1, grid.nx)
    return i0, i1, j0, j1


@njit(cache=True, inline="always")
def _bilin_nb(dem, fi, fj):
    ny, nx = dem.shape
    if fi < 0.0:
        fi = 0.0
    elif fi > ny - 1:
        fi = ny - 1.0
    if fj < 0.0:
        fj = 0.0
    elif fj > nx - 1:
        fj = nx - 1.0
    i0 = min(int(fi), ny - 2)
    j0 = min(int(fj), nx - 2)
    di = fi - i0
    dj = fj - j0
    return ((1 - di) * (1 - dj) * dem[i0, j0] + (1 - di) * dj * dem[i0, j0 + 1]
            + di * (1 - dj) * dem[i0 + 1, j0] + di * dj * dem[i0 + 1, j0 + 1])


@njit(cache=True, parallel=True)
def _terrain_window_nb(dem, fi_tx, fj_tx, z_tx, i0, i1, j0, j1, res_m, h_rx, radius_m,
                       step_m, lam_m, f_mhz, k_re, extra_db, h_mast, ground_refl):
    out = np.full((i1 - i0, j1 - j0), np.inf)
    fspl_const = 20.0 * math.log10(f_mhz) + 32.44
    for a in prange(i1 - i0):
        i = i0 + a
        for b in range(j1 - j0):
            j = j0 + b
            di = i - fi_tx
            dj = j - fj_tx
            dist = res_m * math.sqrt(di * di + dj * dj)
            if dist > radius_m:
                continue
            if dist < 1.0:
                dist = 1.0
            z_rx = dem[i, j] + h_rx
            n = max(int(dist / step_m), 1)
            vmax = -1e9
            for s in range(1, n):
                t = s / n
                z = _bilin_nb(dem, fi_tx + t * di, fj_tx + t * dj)
                d1 = t * dist
                d2 = dist - d1
                h = z + d1 * d2 / (2.0 * k_re) - (z_tx + t * (z_rx - z_tx))
                v = h * math.sqrt(2.0 * dist / (lam_m * d1 * d2))
                if v > vmax:
                    vmax = v
            jdb = 0.0
            if vmax > -0.78:
                jdb = 6.9 + 20.0 * math.log10(math.sqrt((vmax - 0.1) ** 2 + 1.0) + vmax - 0.1)
            loss = 20.0 * math.log10(dist / 1000.0) + fspl_const + jdb
            if ground_refl:
                h_te = max(z_tx - dem[i, j], h_mast)
                pe = 40.0 * math.log10(dist) - 20.0 * math.log10(h_te) - 20.0 * math.log10(h_rx)
                if pe > loss:
                    loss = pe
            out[a, b] = loss + extra_db
    return out


def _tx_setup(dem, grid, x_m, y_m, tower_h_m):
    fi, fj = frac_index(grid, x_m, y_m)
    z_tx = float(bilinear(dem, fi, fj)) + tower_h_m
    return float(fi), float(fj), z_tx


def terrain_window_numba(dem, grid: Grid, x_m, y_m, radio, bounds=None) -> tuple[tuple, np.ndarray]:
    """Terrain path loss (dB) for every cell of the tower's window; inf beyond max_radius.

    Args:
        radio: RadioCfg (freq_mhz, tower_height_m, rx_height_m, max_radius_km,
               profile_step_m, k_factor, clutter_loss_db, offset_db).
    Returns:
        ((i0, i1, j0, j1), float64 array (i1-i0, j1-j0)).
    """
    radius_m = radio.max_radius_km * 1000.0
    b = bounds or window_bounds(grid, x_m, y_m, radius_m)
    fi, fj, z_tx = _tx_setup(dem, grid, x_m, y_m, radio.tower_height_m)
    pl = _terrain_window_nb(np.ascontiguousarray(dem, dtype=np.float64), fi, fj, z_tx, *b,
                            float(grid.res_m), float(radio.rx_height_m), radius_m,
                            float(radio.profile_step_m), wavelength_m(radio.freq_mhz),
                            float(radio.freq_mhz), radio.k_factor * EARTH_RADIUS_M,
                            float(radio.clutter_loss_db + radio.offset_db),
                            float(radio.tower_height_m), bool(radio.ground_reflection))
    return b, pl


def terrain_window_numpy(dem, grid: Grid, x_m, y_m, radio, bounds=None) -> tuple[tuple, np.ndarray]:
    """Same as terrain_window_numba, vectorised with NumPy over all cells x samples."""
    radius_m = radio.max_radius_km * 1000.0
    i0, i1, j0, j1 = b = bounds or window_bounds(grid, x_m, y_m, radius_m)
    fi, fj, z_tx = _tx_setup(dem, grid, x_m, y_m, radio.tower_height_m)
    ii, jj = np.mgrid[i0:i1, j0:j1]
    di, dj = ii - fi, jj - fj
    dist = grid.res_m * np.hypot(di, dj)
    out = np.full(dist.shape, np.inf)
    inside = dist <= radius_m
    di, dj, d = di[inside], dj[inside], np.maximum(dist[inside], D_MIN_M)
    z_rx = dem[ii[inside], jj[inside]] + radio.rx_height_m
    n = np.maximum((d / radio.profile_step_m).astype(np.int64), 1)
    s = np.arange(1, int(n.max()))[None, :]
    valid = s < n[:, None]
    t = np.where(valid, s / n[:, None], 0.5)
    z = bilinear(dem, fi + t * di[:, None], fj + t * dj[:, None])
    d1 = t * d[:, None]
    d2 = d[:, None] - d1
    h = z + d1 * d2 / (2 * radio.k_factor * EARTH_RADIUS_M) - (z_tx + t * (z_rx[:, None] - z_tx))
    v = np.where(valid, h * np.sqrt(2 * d[:, None] / (wavelength_m(radio.freq_mhz) * d1 * d2)), -1e9)
    vmax = v.max(axis=1) if v.shape[1] else np.full(len(d), -1e9)
    from covergap.propagation.pathloss import fspl_db

    loss = fspl_db(d / 1000.0, radio.freq_mhz) + knife_edge_db(vmax)
    if radio.ground_reflection:
        h_te = np.maximum(z_tx - (z_rx - radio.rx_height_m), radio.tower_height_m)
        loss = np.maximum(loss, plane_earth_db(d, h_te, radio.rx_height_m))
    out[inside] = loss + radio.clutter_loss_db + radio.offset_db
    return b, out


def terrain_window_python(dem, grid: Grid, x_m, y_m, radio, bounds=None) -> tuple[tuple, np.ndarray]:
    """Same maths in plain Python loops (Experiment 4 baseline only; slow)."""
    radius_m = radio.max_radius_km * 1000.0
    i0, i1, j0, j1 = b = bounds or window_bounds(grid, x_m, y_m, radius_m)
    fi, fj, z_tx = _tx_setup(dem, grid, x_m, y_m, radio.tower_height_m)
    lam, k_re = wavelength_m(radio.freq_mhz), radio.k_factor * EARTH_RADIUS_M
    fconst = 20 * math.log10(radio.freq_mhz) + 32.44
    ny, nx = dem.shape
    dem_l = dem.tolist()
    out = [[math.inf] * (j1 - j0) for _ in range(i1 - i0)]
    for i in range(i0, i1):
        for j in range(j0, j1):
            di, dj = i - fi, j - fj
            dist = grid.res_m * math.sqrt(di * di + dj * dj)
            if dist > radius_m:
                continue
            dist = max(dist, D_MIN_M)
            z_rx = dem_l[i][j] + radio.rx_height_m
            n = max(int(dist / radio.profile_step_m), 1)
            vmax = -1e9
            for s in range(1, n):
                t = s / n
                pi = min(max(fi + t * di, 0.0), ny - 1.0)
                pj = min(max(fj + t * dj, 0.0), nx - 1.0)
                a0, b0 = min(int(pi), ny - 2), min(int(pj), nx - 2)
                u, w = pi - a0, pj - b0
                z = ((1 - u) * (1 - w) * dem_l[a0][b0] + (1 - u) * w * dem_l[a0][b0 + 1]
                     + u * (1 - w) * dem_l[a0 + 1][b0] + u * w * dem_l[a0 + 1][b0 + 1])
                d1 = t * dist
                d2 = dist - d1
                h = z + d1 * d2 / (2 * k_re) - (z_tx + t * (z_rx - z_tx))
                vmax = max(vmax, h * math.sqrt(2 * dist / (lam * d1 * d2)))
            jdb = 0.0
            if vmax > -0.78:
                jdb = 6.9 + 20 * math.log10(math.sqrt((vmax - 0.1) ** 2 + 1) + vmax - 0.1)
            loss = 20 * math.log10(dist / 1000) + fconst + jdb
            if radio.ground_reflection:
                h_te = max(z_tx - dem_l[i][j], radio.tower_height_m)
                loss = max(loss, 40 * math.log10(dist) - 20 * math.log10(h_te)
                           - 20 * math.log10(radio.rx_height_m))
            out[i - i0][j - j0] = loss + radio.clutter_loss_db + radio.offset_db
    return b, np.array(out)
