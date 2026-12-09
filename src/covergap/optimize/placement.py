"""Tower placement as weighted maximum coverage.

Problem: choose k of n candidate sites to maximise the number of currently UNCOVERED
people they cover. C is a sparse boolean matrix (n candidates x m target cells),
C[c, t] = 1 when candidate c covers target cell t; w[t] = people in cell t.

    f(S) = sum_t w[t] * [exists c in S: C[c, t] = 1]

f is monotone submodular, so greedy is within (1 - 1/e) ~ 63% of the optimum
(Nemhauser, Wolsey & Fisher 1978). Lazy greedy (CELF, Leskovec et al. 2007) gives
the same picks with far fewer gain evaluations, because a candidate's gain can only
shrink as towers are added.

Strategies (all return candidate indices in pick order):
    greedy  (CELF)       - the method
    random               - mean of `random_runs` seeds (baseline)
    kmeans               - population-weighted k-means, centroids snapped to candidates
    highest              - the k highest candidates
    ilp                  - exact optimum with HiGHS via scipy.optimize.milp (Experiment 3)
"""

from __future__ import annotations

import heapq
import time
from dataclasses import dataclass, field
from typing import Protocol

import numpy as np
import pandas as pd
import scipy.sparse as sp

from covergap.config import RadioCfg
from covergap.grid import Grid
from covergap.propagation.coverage import Windows, rx_power_dbm


# ---------------------------------------------------------------------------
# the problem
# ---------------------------------------------------------------------------
def target_index(target_mask: np.ndarray) -> np.ndarray:
    """(ny, nx) int32: column number of each target cell in C, -1 elsewhere."""
    idx = np.full(target_mask.shape, -1, dtype=np.int32)
    idx[target_mask] = np.arange(int(target_mask.sum()), dtype=np.int32)
    return idx


def coverage_matrix(windows: Windows, radio: RadioCfg, tindex: np.ndarray) -> sp.csr_matrix:
    """Sparse (n_cand x n_targets) bool: candidate covers target cell (rx >= threshold)."""
    rows, cols = [], []
    for c in range(len(windows)):
        i0, i1, j0, j1 = windows.bounds[c]
        t = tindex[i0:i1, j0:j1]
        hit = (rx_power_dbm(windows.pl[c], radio) >= radio.threshold_dbm) & (t >= 0)
        tc = t[hit]
        rows.append(np.full(tc.size, c, dtype=np.int32))
        cols.append(tc)
    n_t = int(tindex.max()) + 1 if tindex.size else 0
    r = np.concatenate(rows) if rows else np.zeros(0, np.int32)
    k = np.concatenate(cols) if cols else np.zeros(0, np.int32)
    return sp.csr_matrix((np.ones(r.size, dtype=bool), (r, k)), shape=(len(windows), n_t))


@dataclass
class Problem:
    C: sp.csr_matrix               # (n_cand, n_targets) bool
    w: np.ndarray                  # (n_targets,) people
    cand: pd.DataFrame             # candidate table (x_m, y_m, elev_m, ...)
    target_xy: np.ndarray          # (n_targets, 2) UTM centres of target cells
    meta: dict = field(default_factory=dict)

    @property
    def n_cand(self) -> int:
        return self.C.shape[0]


def covered_value(C: sp.csr_matrix, w: np.ndarray, picks) -> float:
    """f(S): people in target cells covered by at least one picked candidate."""
    picks = list(picks)
    if not picks:
        return 0.0
    hit = np.zeros(C.shape[1], dtype=bool)
    for c in picks:
        hit[C.indices[C.indptr[c]:C.indptr[c + 1]]] = True
    return float(w[hit].sum())


def prefix_values(C: sp.csr_matrix, w: np.ndarray, picks) -> np.ndarray:
    """f(first 1), f(first 2), ... for an ordered pick list (cumulative newly covered people)."""
    hit = np.zeros(C.shape[1], dtype=bool)
    out, total = [], 0.0
    for c in picks:
        cols = C.indices[C.indptr[c]:C.indptr[c + 1]]
        new = cols[~hit[cols]]
        total += float(w[new].sum())
        hit[new] = True
        out.append(total)
    return np.asarray(out)


# ---------------------------------------------------------------------------
# greedy
# ---------------------------------------------------------------------------
def greedy_naive(C: sp.csr_matrix, w: np.ndarray, k: int) -> tuple[list[int], list[float]]:
    """Plain greedy: every round, evaluate every candidate's marginal gain. O(k n nnz/n)."""
    covered = np.zeros(C.shape[1], dtype=bool)
    picks, gains = [], []
    for _ in range(min(k, C.shape[0])):
        g = np.asarray(C @ (w * ~covered)).ravel()
        g[picks] = -1
        c = int(np.argmax(g))
        if g[c] <= 0:
            break
        picks.append(c)
        gains.append(float(g[c]))
        covered[C.indices[C.indptr[c]:C.indptr[c + 1]]] = True
    return picks, gains


def greedy_max_coverage(C: sp.csr_matrix, w: np.ndarray, k: int) -> tuple[list[int], list[float]]:
    """Lazy greedy (CELF). Same picks as greedy_naive (ties -> lowest index).

    A max-heap holds (-gain, candidate, round the gain was computed in). Pop the top; if its
    gain is from the current round it is the true best (gains only shrink), so pick it;
    otherwise recompute its gain and push it back.

    Returns:
        picks (candidate indices in order) and the marginal gain (people) of each pick.
        Stops early when no candidate adds anyone.
    """
    covered = np.zeros(C.shape[1], dtype=bool)
    gains0 = np.asarray(C @ w.astype(np.float64)).ravel()
    heap = [(-float(g), c, 0) for c, g in enumerate(gains0)]
    heapq.heapify(heap)
    picks: list[int] = []
    gains: list[float] = []
    rnd = 0
    while heap and len(picks) < k:
        neg, c, r = heapq.heappop(heap)
        if r == rnd:
            if -neg <= 0:
                break
            picks.append(c)
            gains.append(-neg)
            covered[C.indices[C.indptr[c]:C.indptr[c + 1]]] = True
            rnd += 1
        else:
            cols = C.indices[C.indptr[c]:C.indptr[c + 1]]
            g = float(w[cols[~covered[cols]]].sum())
            heapq.heappush(heap, (-g, c, rnd))
    return picks, gains


# ---------------------------------------------------------------------------
# baselines
# ---------------------------------------------------------------------------
def random_placement(n_cand: int, k: int, seed: int) -> list[int]:
    return np.random.default_rng(seed).permutation(n_cand)[:k].tolist()


def highest_point(elev_m: np.ndarray, k: int) -> list[int]:
    return np.argsort(-np.asarray(elev_m), kind="stable")[:k].tolist()


def weighted_kmeans(xy: np.ndarray, w: np.ndarray, k: int, seed: int, iters: int = 50) -> np.ndarray:
    """Lloyd's algorithm with population weights and k-means++ seeding. Returns (k, 2) centres."""
    rng = np.random.default_rng(seed)
    p = w / w.sum()
    centres = [xy[rng.choice(len(xy), p=p)]]
    for _ in range(1, k):
        d2 = np.min(((xy[:, None, :] - np.asarray(centres)[None]) ** 2).sum(-1), axis=1)
        q = w * d2
        centres.append(xy[rng.choice(len(xy), p=q / q.sum())] if q.sum() > 0 else xy[rng.integers(len(xy))])
    c = np.asarray(centres, dtype=np.float64)
    for _ in range(iters):
        lab = np.argmin(((xy[:, None, :] - c[None]) ** 2).sum(-1), axis=1)
        new = c.copy()
        for m in range(k):
            sel = lab == m
            if w[sel].sum() > 0:
                new[m] = (xy[sel] * w[sel, None]).sum(0) / w[sel].sum()
        if np.allclose(new, c):
            break
        c = new
    return c


def kmeans_placement(prob: Problem, k: int, seed: int) -> list[int]:
    """Weighted k-means on uncovered people, each centre snapped to the nearest unused candidate."""
    if k == 0 or prob.w.sum() == 0:
        return []
    keep = prob.w > 0
    centres = weighted_kmeans(prob.target_xy[keep], prob.w[keep], k, seed)
    cxy = prob.cand[["x_m", "y_m"]].to_numpy()
    picks: list[int] = []
    for cx, cy in centres:
        d = np.hypot(cxy[:, 0] - cx, cxy[:, 1] - cy)
        d[picks] = np.inf
        picks.append(int(np.argmin(d)))
    return picks


# ---------------------------------------------------------------------------
# exact optimum (Experiment 3)
# ---------------------------------------------------------------------------
def collapse_targets(C: sp.csr_matrix, w: np.ndarray) -> tuple[sp.csr_matrix, np.ndarray]:
    """Merge target cells covered by exactly the same candidates (sum their people).

    The ILP only cares about WHICH candidates cover a cell, so identical columns are one
    variable. Cells no candidate covers are dropped. This shrinks the ILP several-fold.
    """
    Ct = C.T.tocsr()
    keys: dict[bytes, int] = {}
    group = np.empty(Ct.shape[0], dtype=np.int64)
    for t in range(Ct.shape[0]):
        cols = Ct.indices[Ct.indptr[t]:Ct.indptr[t + 1]]
        key = np.sort(cols).tobytes() if cols.size else b"-"
        group[t] = keys.setdefault(key, len(keys))
    w2 = np.bincount(group, weights=w, minlength=len(keys))
    rows, cols = C.nonzero()
    C2 = sp.csr_matrix((np.ones(rows.size, bool), (rows, group[cols])), shape=(C.shape[0], len(keys)))
    C2.sum_duplicates()
    C2.data[:] = True
    if b"-" in keys:
        keep = np.ones(len(keys), bool)
        keep[keys[b"-"]] = False
        C2, w2 = C2[:, keep], w2[keep]
    return C2.tocsr(), w2


def ilp_max_coverage(C: sp.csr_matrix, w: np.ndarray, k: int, time_limit_s: float = 120.0,
                     warm_start: list[int] | None = None) -> dict:
    """Exact optimum with the HiGHS MIP solver (scipy.optimize.milp).

        max sum_t w_t y_t   s.t.   y_t <= sum_{c covers t} x_c,   sum_c x_c = k,
                                    x_c in {0, 1},  0 <= y_t <= 1

    y_t is continuous: at the optimum it is 1 exactly when some picked candidate covers t.
    Identical target columns are merged first (collapse_targets). `warm_start` is accepted
    for interface compatibility; HiGHS through SciPy does not take a starting point.
    Returns {"picks", "value", "status", "seconds", "n_vars"}.
    """
    from scipy.optimize import Bounds, LinearConstraint, milp

    C2, w2 = collapse_targets(C, w)
    n, m = C2.shape
    kk = min(k, n)
    cost = np.concatenate([np.zeros(n), -w2])
    A_cov = sp.hstack([-C2.T.astype(np.float64), sp.identity(m, format="csr")], format="csr")
    A_k = sp.csr_matrix(np.concatenate([np.ones(n), np.zeros(m)])[None, :])
    cons = [LinearConstraint(A_cov, -np.inf, 0.0), LinearConstraint(A_k, kk, kk)]
    integrality = np.concatenate([np.ones(n), np.zeros(m)])
    t0 = time.perf_counter()
    res = milp(cost, constraints=cons, integrality=integrality, bounds=Bounds(0, 1),
               options={"time_limit": time_limit_s, "disp": False})
    secs = time.perf_counter() - t0
    picks = [] if res.x is None else [int(c) for c in np.nonzero(res.x[:n] > 0.5)[0]]
    status = {0: "Optimal", 1: "TimeLimit", 2: "Infeasible", 3: "Unbounded"}.get(res.status, str(res.status))
    return {"picks": picks, "value": covered_value(C, w, picks), "status": status,
            "seconds": secs, "n_vars": n + m}


# ---------------------------------------------------------------------------
# strategy interface
# ---------------------------------------------------------------------------
class PlacementStrategy(Protocol):
    name: str

    def place(self, prob: Problem, k: int) -> list[int]: ...


@dataclass
class Greedy:
    name: str = "greedy"

    def place(self, prob: Problem, k: int) -> list[int]:
        return greedy_max_coverage(prob.C, prob.w, k)[0]


@dataclass
class RandomSites:
    seed: int = 0
    name: str = "random"

    def place(self, prob: Problem, k: int) -> list[int]:
        return random_placement(prob.n_cand, k, self.seed)


@dataclass
class KMeansSites:
    seed: int = 0
    name: str = "kmeans"

    def place(self, prob: Problem, k: int) -> list[int]:
        return kmeans_placement(prob, k, self.seed)


@dataclass
class HighestPoint:
    name: str = "highest"

    def place(self, prob: Problem, k: int) -> list[int]:
        return highest_point(prob.cand.elev_m.to_numpy(), k)


def build_problem(windows: Windows, radio: RadioCfg, grid: Grid, target_mask: np.ndarray,
                  pop: np.ndarray, cand: pd.DataFrame, meta: dict | None = None) -> Problem:
    """Problem whose targets are the cells of `target_mask` weighted by `pop`."""
    tindex = target_index(target_mask)
    C = coverage_matrix(windows, radio, tindex)
    X, Y = grid.cell_centers()
    return Problem(C, pop[target_mask].astype(np.float64), cand,
                   np.c_[X[target_mask], Y[target_mask]], meta or {})
