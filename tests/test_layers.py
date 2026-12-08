"""Stage 1: save/load round trip of the processed layers (claude: I/O)."""

import numpy as np
import pandas as pd

from covergap.data.layers import load_layers, save_layers
from covergap.grid import Grid


def test_layers_round_trip(tmp_path):
    study = (77.0, 31.0, 77.1, 31.1)
    grid = Grid((76.95, 30.95, 77.15, 31.15), 500, 32643)
    dem = np.random.default_rng(0).uniform(500, 3000, grid.shape).astype(np.float32)
    pop = np.ones(grid.shape, dtype=np.float32)
    sites = pd.DataFrame({"site_id": [0], "lon": [77.05], "lat": [31.05], "x_m": [1.0],
                          "y_m": [2.0], "n_cells": [1], "source": ["synthetic"]})
    save_layers(tmp_path, grid, study, dem, pop, sites, {"pop_file": "x.tif"})
    L = load_layers(tmp_path)
    assert (L.grid.nx, L.grid.ny, L.grid.epsg) == (grid.nx, grid.ny, 32643)
    assert np.array_equal(L.dem, dem) and np.array_equal(L.pop, pop)
    assert L.sites.source.tolist() == ["synthetic"]
    assert L.meta["pop_file"] == "x.tif"
    assert 0 < L.study_mask.sum() < L.study_mask.size
