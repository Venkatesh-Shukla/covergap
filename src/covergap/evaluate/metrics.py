"""Comparison metrics: between models and between strategies (never "true coverage")."""

from __future__ import annotations

import numpy as np


def covered_share(covered: np.ndarray, pop: np.ndarray, mask: np.ndarray) -> float:
    """Share of people inside `mask` living in covered cells."""
    tot = float(pop[mask].sum())
    return float(pop[mask & covered].sum()) / tot if tot else 0.0


def disagreement(cov_a: np.ndarray, cov_b: np.ndarray, pop: np.ndarray, mask: np.ndarray) -> dict:
    """Cells / people covered by both models, only A, only B, neither (inside mask).

    With A = Hata and B = terrain, "a_only" is where terrain-blind planning overstates.
    """
    out = {}
    for name, sel in {"both": cov_a & cov_b, "a_only": cov_a & ~cov_b,
                      "b_only": ~cov_a & cov_b, "neither": ~cov_a & ~cov_b}.items():
        m = sel & mask
        out[f"{name}_cells"] = int(m.sum())
        out[f"{name}_pop"] = float(pop[m].sum())
    return out


def overlap_share(picks_a, picks_b) -> float:
    """|A intersect B| / max(|A|, |B|): how many site picks two runs share."""
    a, b = set(picks_a), set(picks_b)
    n = max(len(a), len(b))
    return len(a & b) / n if n else 1.0


def overstatement(claimed: float, actual: float) -> float:
    """Percentage points by which a claimed coverage share exceeds the actual one."""
    return 100.0 * (claimed - actual)
