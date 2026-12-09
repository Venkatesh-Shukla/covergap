"""Stage 5: propose new sites with greedy max-coverage.  # claude: thin script

    python scripts/s03_place_towers.py [--model terrain|hata] [--k 15]

Writes data/processed/<region>/candidates.csv, proposed_sites_<model>.csv and
reports/figures/s03_proposed_<model>.png.
"""

from __future__ import annotations

import argparse
import sys
import time

from covergap.cli import add_region_args, config_from_args
from covergap.config import figures_dir, region_dir
from covergap.optimize.placement import greedy_max_coverage
from covergap.pipeline import Scenario
from covergap.viz import plots


def main(argv=None) -> int:
    p = add_region_args(argparse.ArgumentParser(description=__doc__))
    p.add_argument("--k", type=int, default=None)
    a = p.parse_args(argv)
    cfg = config_from_args(a)
    k = a.k or cfg.placement.budget_towers
    model = cfg.model
    t0 = time.perf_counter()
    sc = Scenario.load(cfg)
    cand = sc.candidates
    prob = sc.problem(model)
    picks, gains = greedy_max_coverage(prob.C, prob.w, k)
    base = sc.stats(sc.existing_covered(model))
    out = cand.iloc[picks].copy()
    out.insert(0, "rank", range(1, len(picks) + 1))
    out["new_people"] = [round(g) for g in gains]
    out["cum_people"] = out.new_people.cumsum()
    out["model"] = model
    d = region_dir(cfg)
    cand.to_csv(d / "candidates.csv", index=False, float_format="%.6f")
    out.to_csv(d / f"proposed_sites_{model}.csv", index=False, float_format="%.6f")
    after = sc.stats(sc.with_picks_best_dbm(model, picks) >= cfg.radio.threshold_dbm)
    print(
        f"{cfg.region.name} [{model}]: {len(cand)} candidates, {prob.C.shape[1]:,} uncovered populated cells,"
        f" {prob.w.sum():,.0f} people uncovered"
    )
    print(out[["rank", "lon", "lat", "elev_m", "new_people", "cum_people"]].to_string(index=False))
    print(
        f"coverage {100 * base['pop_covered_share']:.1f}% -> {100 * after['pop_covered_share']:.1f}% "
        f"with {len(picks)} new sites  ({time.perf_counter() - t0:.1f} s, params {cfg.source_file})"
    )
    plots.gap_map(
        figures_dir(cfg) / f"s03_proposed_{model}.png",
        sc.grid,
        sc.study_mask,
        sc.dem,
        sc.pop,
        sc.existing_covered(model),
        sc.layers.sites,
        out[["x_m", "y_m"]].to_numpy(),
        title=f"{cfg.region.name}: {len(picks)} proposed sites (greedy, {model} model)",
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
