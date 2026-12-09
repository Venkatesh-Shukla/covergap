"""Stage 6: Ookla tile maths and scoring, metrics."""

import numpy as np
import pandas as pd
import pytest

from covergap.evaluate.metrics import covered_share, disagreement, overlap_share, overstatement
from covergap.evaluate.validate import all_tiles, lonlat_to_tile, score_tiles, tile_center
from covergap.grid import Grid
from covergap.viz.maps import power_to_color

BBOX = (77.0, 31.0, 77.1, 31.1)


def test_tile_roundtrip():
    tx, ty = lonlat_to_tile(77.17, 31.10)
    lon, lat = tile_center(tx, ty)
    assert abs(lon - 77.17) < 360 / 2**16 and abs(lat - 31.10) < 0.005
    assert lonlat_to_tile(*tile_center(tx, ty)) == (tx, ty)


def test_all_tiles_count():
    tx, ty = all_tiles(BBOX)
    # 0.1 deg / (360 / 65536) ~ 18 columns; rows ~ 0.1 / 0.0047 ~ 21
    assert 15 * 18 < len(tx) < 20 * 24


def test_score_tiles():
    g = Grid(BBOX, 200)
    covered = np.zeros(g.shape, bool)
    covered[:, : g.nx // 2] = True                       # west half covered
    pop = np.ones(g.shape)
    west = tile_center(*lonlat_to_tile(77.02, 31.05))
    east = tile_center(*lonlat_to_tile(77.08, 31.05))
    tiles = pd.DataFrame({"tile_x": [west[0], east[0]], "tile_y": [west[1], east[1]]})
    s = score_tiles(covered, pop, g, tiles, BBOX)
    assert s["n_tested_tiles"] == 2 and s["tested_recall"] == pytest.approx(0.5)
    assert 0.4 < s["empty_pred_share"] < 0.65
    assert s["n_empty_populated_tiles"] == s["n_tiles"] - 2


def test_metrics():
    a = np.array([True, True, False, False])
    b = np.array([True, False, True, False])
    pop = np.array([1.0, 2, 3, 4])
    m = np.ones(4, bool)
    assert covered_share(a, pop, m) == pytest.approx(0.3)
    d = disagreement(a, b, pop, m)
    assert (d["both_pop"], d["a_only_pop"], d["b_only_pop"], d["neither_pop"]) == (1, 2, 3, 4)
    assert overlap_share([1, 2, 3], [3, 2, 9]) == pytest.approx(2 / 3)
    assert overstatement(0.7, 0.45) == pytest.approx(25.0)


def test_power_to_color_bins():
    c = power_to_color(np.array([-70.0, -85, -95, -105, -np.inf]))
    assert c.shape == (5, 4)
    assert len({tuple(x) for x in c[:3]}) == 3
    assert c[3, 3] == 0 and c[4, 3] == 0
