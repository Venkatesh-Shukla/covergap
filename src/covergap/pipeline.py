"""One region, end to end: layers -> existing coverage -> candidates -> placement problem.

Scripts, experiments, the map and score_against_ookla() all go through Scenario, so
every result is computed the same way from the parameters load_params() returned.
"""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from functools import cached_property

import numpy as np
import pandas as pd

from covergap.config import Config, layers_dir
from covergap.data.layers import Layers, load_layers
from covergap.optimize.candidates import candidate_sites
from covergap.optimize.placement import Problem, build_problem
from covergap.propagation.coverage import (
    Windows,
    best_server,
    cached_windows,
    covered_mask,
    gap_stats,
)


@dataclass
class Scenario:
    cfg: Config
    layers: Layers
    _cache: dict = field(default_factory=dict, repr=False)

    @classmethod
    def load(cls, cfg: Config) -> Scenario:
        d = layers_dir(cfg)
        if not (d / "grid.json").exists():
            raise FileNotFoundError(f"No layers for {cfg.region.name}; run scripts/run_district.py first")
        return cls(cfg, load_layers(d))

    # -- basics --------------------------------------------------------------
    @property
    def grid(self):
        return self.layers.grid

    @property
    def dem(self):
        return self.layers.dem

    @property
    def pop(self):
        return self.layers.pop

    @cached_property
    def study_mask(self) -> np.ndarray:
        return self.layers.study_mask

    @property
    def cache_dir(self):
        return layers_dir(self.cfg) / "cache"

    def with_radio(self, **changes) -> Scenario:
        """Same layers, changed radio parameters (fresh in-memory cache)."""
        cfg = replace(self.cfg, radio=replace(self.cfg.radio, **changes))
        return Scenario(cfg, self.layers)

    # -- path loss -----------------------------------------------------------
    def site_windows(self, model: str) -> Windows:
        key = ("sites", model)
        if key not in self._cache:
            s = self.layers.sites
            self._cache[key] = cached_windows(self.cache_dir, model, self.dem, self.grid,
                                              s.x_m.to_numpy(), s.y_m.to_numpy(), self.cfg.radio)
        return self._cache[key]

    @cached_property
    def candidates(self) -> pd.DataFrame:
        p = self.cfg.placement
        s = self.layers.sites
        return candidate_sites(self.dem, self.grid, self.study_mask, s[["x_m", "y_m"]].to_numpy(),
                               p.n_candidates, p.peak_window_m, p.min_spacing_km * 1000.0)

    def candidate_windows(self, model: str) -> Windows:
        key = ("cand", model)
        if key not in self._cache:
            c = self.candidates
            self._cache[key] = cached_windows(self.cache_dir, model, self.dem, self.grid,
                                              c.x_m.to_numpy(), c.y_m.to_numpy(), self.cfg.radio)
        return self._cache[key]

    # -- coverage ------------------------------------------------------------
    def existing_best_dbm(self, model: str) -> np.ndarray:
        return best_server(self.site_windows(model), self.grid, self.cfg.radio)

    def existing_covered(self, model: str) -> np.ndarray:
        return covered_mask(self.existing_best_dbm(model), self.cfg.radio.threshold_dbm)

    def with_picks_best_dbm(self, model: str, picks) -> np.ndarray:
        """Best-server power of existing sites + the picked candidates, under `model`."""
        best = self.existing_best_dbm(model)
        if len(picks):
            add = best_server(self.candidate_windows(model), self.grid, self.cfg.radio, subset=picks)
            best = np.maximum(best, add)
        return best

    def stats(self, covered: np.ndarray) -> dict:
        return gap_stats(covered, self.pop, self.grid, self.study_mask)

    # -- placement -----------------------------------------------------------
    def problem(self, plan_model: str) -> Problem:
        """Targets = populated study cells NOT covered by existing sites under `plan_model`;
        C = which candidate covers which target under `plan_model`."""
        key = ("problem", plan_model)
        if key not in self._cache:
            target = self.study_mask & (self.pop > 0) & ~self.existing_covered(plan_model)
            self._cache[key] = build_problem(self.candidate_windows(plan_model), self.cfg.radio,
                                             self.grid, target, self.pop, self.candidates,
                                             {"plan_model": plan_model})
        return self._cache[key]
