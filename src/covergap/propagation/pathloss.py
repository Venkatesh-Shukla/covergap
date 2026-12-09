"""Distance-only path-loss models: free space, Okumura-Hata and COST-231 Hata.

All functions are vectorised over distance arrays and return loss in dB.

Hata is the TERRAIN-BLIND baseline: it was fitted to measurements over average terrain,
so it already "contains" typical hills. Never add knife-edge diffraction on top of it
(CLAUDE.md section 8). The terrain model is FSPL + knife-edge + clutter instead.

Validity (clamped, and flagged through `hata_validity`):
    Hata      150-1500 MHz, d 1-20 km, h_b 30-200 m, h_m 1-10 m
    COST-231  1500-2000 MHz (same distance / height ranges)
"""

from __future__ import annotations

import warnings

import numpy as np

HATA_F_MHZ = (150.0, 1500.0)
COST231_F_MHZ = (1500.0, 2000.0)
HATA_D_KM = (1.0, 20.0)
HATA_HB_M = (30.0, 200.0)
HATA_HM_M = (1.0, 10.0)


def fspl_db(d_km, f_mhz: float) -> np.ndarray:
    """Free-space path loss: 20 log10(d_km) + 20 log10(f_MHz) + 32.44.

    Example: 1 km at 900 MHz -> 91.5 dB. Distances are floored at 1 m.
    """
    d = np.maximum(np.asarray(d_km, dtype=np.float64), 1e-3)
    return 20.0 * np.log10(d) + 20.0 * np.log10(f_mhz) + 32.44


def mobile_correction_db(f_mhz: float, h_m: float) -> float:
    """a(h_m) for small/medium cities: (1.1 log f - 0.7) h_m - (1.56 log f - 0.8)."""
    lf = np.log10(f_mhz)
    return float((1.1 * lf - 0.7) * h_m - (1.56 * lf - 0.8))


def hata_validity(f_mhz: float, h_b: float, h_m: float) -> list[str]:
    """Human-readable list of inputs outside Hata / COST-231 validity (empty when valid)."""
    out = []
    if not HATA_F_MHZ[0] <= f_mhz <= COST231_F_MHZ[1]:
        out.append(f"f={f_mhz} MHz outside 150-2000 MHz (clamped)")
    if not HATA_HB_M[0] <= h_b <= HATA_HB_M[1]:
        out.append(f"h_b={h_b} m outside 30-200 m (clamped)")
    if not HATA_HM_M[0] <= h_m <= HATA_HM_M[1]:
        out.append(f"h_m={h_m} m outside 1-10 m (clamped)")
    return out


def _env_correction_db(l_urban, f_mhz: float, env: str):
    lf = np.log10(f_mhz)
    if env == "urban":
        return l_urban
    if env == "suburban":
        return l_urban - 2.0 * np.log10(f_mhz / 28.0) ** 2 - 5.4
    if env == "rural":   # open area
        return l_urban - 4.78 * lf**2 + 18.33 * lf - 40.94
    raise ValueError(f"unknown Hata environment {env!r}")


def hata_db(d_km, f_mhz: float, h_b: float, h_m: float, env: str = "urban") -> np.ndarray:
    """Okumura-Hata median path loss (dB), 150-1500 MHz.

    L_urban = 69.55 + 26.16 log f - 13.82 log h_b - a(h_m) + (44.9 - 6.55 log h_b) log d
    suburban: L_urban - 2 (log(f/28))^2 - 5.4
    rural:    L_urban - 4.78 (log f)^2 + 18.33 log f - 40.94

    d is clamped to 1-20 km, heights to their ranges. 900 MHz, h_b 30, h_m 1.5:
    urban 1 km = 126.4 dB, urban 10 km = 161.6 dB, rural 1 km = 97.9 dB.
    """
    f = float(np.clip(f_mhz, *HATA_F_MHZ))
    hb = float(np.clip(h_b, *HATA_HB_M))
    hm = float(np.clip(h_m, *HATA_HM_M))
    d = np.clip(np.asarray(d_km, dtype=np.float64), *HATA_D_KM)
    lu = (69.55 + 26.16 * np.log10(f) - 13.82 * np.log10(hb) - mobile_correction_db(f, hm)
          + (44.9 - 6.55 * np.log10(hb)) * np.log10(d))
    return _env_correction_db(lu, f, env)


def cost231_db(d_km, f_mhz: float, h_b: float, h_m: float, env: str = "urban") -> np.ndarray:
    """COST-231 Hata (dB), 1500-2000 MHz.

    L = 46.3 + 33.9 log f - 13.82 log h_b - a(h_m) + (44.9 - 6.55 log h_b) log d + C,
    C = 3 dB for urban (metropolitan) and 0 otherwise; the Hata open-area correction is
    applied for "rural" so the three environments stay comparable.
    """
    f = float(np.clip(f_mhz, *COST231_F_MHZ))
    hb = float(np.clip(h_b, *HATA_HB_M))
    hm = float(np.clip(h_m, *HATA_HM_M))
    d = np.clip(np.asarray(d_km, dtype=np.float64), *HATA_D_KM)
    c = 3.0 if env == "urban" else 0.0
    lu = (46.3 + 33.9 * np.log10(f) - 13.82 * np.log10(hb) - mobile_correction_db(f, hm)
          + (44.9 - 6.55 * np.log10(hb)) * np.log10(d) + c)
    if env == "rural":
        lf = np.log10(f)
        return lu - 4.78 * lf**2 + 18.33 * lf - 40.94
    if env == "suburban":
        return lu - 2.0 * np.log10(f / 28.0) ** 2 - 5.4
    return lu


def empirical_db(d_km, f_mhz: float, h_b: float, h_m: float, env: str = "rural",
                 warn: bool = True) -> np.ndarray:
    """Hata below 1500 MHz, COST-231 from 1500 MHz; warns once about clamped inputs."""
    problems = hata_validity(f_mhz, h_b, h_m)
    if warn and problems:
        warnings.warn("Hata validity: " + "; ".join(problems), stacklevel=2)
    if f_mhz < HATA_F_MHZ[1]:
        return hata_db(d_km, f_mhz, h_b, h_m, env)
    return cost231_db(d_km, f_mhz, h_b, h_m, env)
