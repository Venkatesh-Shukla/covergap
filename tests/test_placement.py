"""Stage 5: candidates and placement strategies."""

import numpy as np
import pandas as pd
import pytest
import scipy.sparse as sp

from covergap.grid import Grid
from covergap.optimize.candidates import candidate_sites, local_peaks
from covergap.optimize.placement import (
    Problem,
    collapse_targets,
    covered_value,
    greedy_max_coverage,
    greedy_naive,
    highest_point,
    ilp_max_coverage,
    kmeans_placement,
    prefix_values,
    random_placement,
)


def toy():
    # 3 candidates over 5 cells: c0 covers {0,1}, c1 covers {1,2,3}, c2 covers {3,4}
    C = sp.csr_matrix(np.array([[1, 1, 0, 0, 0], [0, 1, 1, 1, 0], [0, 0, 0, 1, 1]], bool))
    w = np.array([10.0, 1, 1, 1, 10])
    return C, w


def test_greedy_worked_example():
    C, w = toy()
    picks, gains = greedy_max_coverage(C, w, 2)
    assert picks == [0, 2] and gains == [11.0, 11.0]
    assert covered_value(C, w, picks) == 22.0
    assert prefix_values(C, w, picks).tolist() == [11.0, 22.0]


def test_greedy_stops_when_nothing_left():
    C, w = toy()
    picks, _ = greedy_max_coverage(C, w, 10)
    assert covered_value(C, w, picks) == w.sum() and len(picks) <= 3


@pytest.mark.parametrize("seed", range(5))
def test_celf_equals_naive_greedy(seed):
    rng = np.random.default_rng(seed)
    C = sp.csr_matrix(rng.random((60, 500)) < 0.05)
    w = rng.gamma(0.5, 20, 500)
    p1, g1 = greedy_max_coverage(C, w, 12)
    p2, g2 = greedy_naive(C, w, 12)
    assert p1 == p2 and g1 == pytest.approx(g2)


def test_ilp_optimal_and_greedy_bound():
    rng = np.random.default_rng(3)
    C = sp.csr_matrix(rng.random((25, 300)) < 0.08)
    w = rng.gamma(0.5, 20, 300)
    for k in (2, 4):
        g = covered_value(C, w, greedy_max_coverage(C, w, k)[0])
        r = ilp_max_coverage(C, w, k, 60)
        assert r["status"] == "Optimal" and len(r["picks"]) == k
        assert r["value"] >= g - 1e-9
        assert g >= (1 - 1 / np.e) * r["value"]


def test_ilp_toy_optimum():
    C, w = toy()
    assert ilp_max_coverage(C, w, 2)["value"] == 22.0


def test_collapse_targets_keeps_value():
    C, w = toy()
    C2, w2 = collapse_targets(C, w)
    assert w2.sum() == pytest.approx(w.sum())
    assert C2.shape[1] <= C.shape[1]
    for picks in ([0], [1, 2], [0, 2]):
        assert covered_value(C2, w2, picks) == pytest.approx(covered_value(C, w, picks))


def test_baselines():
    assert random_placement(10, 3, 1) == random_placement(10, 3, 1)
    assert len(set(random_placement(10, 10, 2))) == 10
    assert highest_point(np.array([5.0, 9, 1, 7]), 2) == [1, 3]
    cand = pd.DataFrame({"x_m": [0.0, 1000, 5000], "y_m": [0.0, 0, 0], "elev_m": [1, 2, 3]})
    xy = np.array([[0.0, 0], [100, 0], [4900, 0], [5100, 0]])
    prob = Problem(sp.csr_matrix((3, 4), dtype=bool), np.array([5.0, 5, 5, 5]), cand, xy)
    assert sorted(kmeans_placement(prob, 2, seed=0)) == [0, 2]


def test_candidates_spacing_and_mask():
    g = Grid((77.0, 31.0, 77.2, 31.2), 200)
    yy, xx = np.mgrid[0:g.ny, 0:g.nx]
    dem = 1000 + 300 * np.sin(xx / 6.0) * np.sin(yy / 6.0)
    mask = g.bbox_mask((77.02, 31.02, 77.18, 31.18))
    assert local_peaks(dem, 5).sum() > 0
    c = candidate_sites(dem, g, mask, np.zeros((0, 2)), 50, 1000, 2000)
    assert 0 < len(c) <= 50 and c.cand_id.tolist() == list(range(len(c)))
    assert mask[c.i, c.j].all()
    xy = c[["x_m", "y_m"]].to_numpy()
    d = np.hypot(*(xy[:, None] - xy[None]).transpose(2, 0, 1))
    np.fill_diagonal(d, np.inf)
    assert d.min() >= 2000
    assert np.all(np.diff(c.elev_m.to_numpy()) <= 0)
    blocked = candidate_sites(dem, g, mask, xy[:1], 50, 1000, 2000)
    assert np.hypot(blocked.x_m - xy[0, 0], blocked.y_m - xy[0, 1]).min() >= 2000
