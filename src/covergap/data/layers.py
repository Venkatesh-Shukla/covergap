"""Save / load the processed layers and the grid they live on.  # claude: file I/O only

data/processed/
    dem.npy     float32 (ny, nx) metres
    pop.npy     float32 (ny, nx) people per cell
    sites.csv   existing tower sites (towers.SITE_COLUMNS)
    grid.json   everything needed to rebuild the Grid + provenance of each layer
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

from covergap.grid import Grid


@dataclass
class Layers:
    grid: Grid            # the BUFFERED grid every layer lives on
    study_bbox: tuple     # original bbox: report results only inside it (grid.bbox_mask)
    dem: np.ndarray
    pop: np.ndarray
    sites: pd.DataFrame
    meta: dict

    @property
    def study_mask(self) -> np.ndarray:
        return self.grid.bbox_mask(self.study_bbox)


def save_layers(out_dir: Path, grid: Grid, study_bbox, dem, pop, sites, meta: dict) -> None:
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    np.save(out_dir / "dem.npy", dem.astype(np.float32))
    np.save(out_dir / "pop.npy", pop.astype(np.float32))
    sites.to_csv(out_dir / "sites.csv", index=False, float_format="%.6f")
    info = {
        "grid": {"bbox": list(grid.bbox), "res_m": grid.res_m, "epsg": grid.epsg,
                 "nx": grid.nx, "ny": grid.ny, "x_min": grid.x_min, "y_max": grid.y_max},
        "study_bbox": list(study_bbox),
        **meta,
    }
    (out_dir / "grid.json").write_text(json.dumps(info, indent=2, default=str), encoding="utf-8")


def load_layers(out_dir: Path) -> Layers:
    out_dir = Path(out_dir)
    info = json.loads((out_dir / "grid.json").read_text(encoding="utf-8"))
    g = info["grid"]
    grid = Grid(tuple(g["bbox"]), g["res_m"], g["epsg"])
    if (grid.nx, grid.ny) != (g["nx"], g["ny"]):
        raise ValueError("grid.json does not rebuild the same grid; rerun s01_build_layers.py")
    dem = np.load(out_dir / "dem.npy")
    pop = np.load(out_dir / "pop.npy")
    sites = pd.read_csv(out_dir / "sites.csv")
    return Layers(grid, tuple(info["study_bbox"]), dem, pop, sites, info)
