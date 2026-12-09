"""Stage 4: coverage and gap maps of the EXISTING sites under both models.  # claude: thin script

    python scripts/s02_existing_coverage.py [--region R | --district D]

Writes data/processed/<region>/best_dbm_{hata,terrain}.npy, existing_coverage.json and
reports/figures/s02_rsrp.png, s02_gap_terrain.png, s02_disagreement.png.
"""

from __future__ import annotations

import argparse
import json
import sys
import time

import numpy as np

from covergap.cli import add_region_args, config_from_args
from covergap.config import figures_dir, region_dir
from covergap.evaluate.metrics import disagreement
from covergap.pipeline import Scenario
from covergap.viz import plots


def main(argv=None) -> int:
    a = add_region_args(argparse.ArgumentParser(description=__doc__)).parse_args(argv)
    cfg = config_from_args(a)
    t0 = time.perf_counter()
    sc = Scenario.load(cfg)
    r, out_dir, figs = cfg.radio, region_dir(cfg), figures_dir(cfg)
    best, cov, stats = {}, {}, {}
    for m in ("hata", "terrain"):
        best[m] = sc.existing_best_dbm(m)
        cov[m] = best[m] >= r.threshold_dbm
        stats[m] = sc.stats(cov[m])
        np.save(out_dir / f"best_dbm_{m}.npy", best[m])
        s = stats[m]
        print(f"  {m:8s} people covered {100 * s['pop_covered_share']:5.1f}%  "
              f"uncovered {s['pop_uncovered']:>10,.0f}  area covered {100 * s['area_covered_share']:5.1f}%")
    dis = disagreement(cov["hata"], cov["terrain"], sc.pop, sc.study_mask)
    info = {"region": cfg.region.name, "params_file": str(cfg.source_file), "n_sites": len(sc.layers.sites),
            "towers_source": sc.layers.meta.get("towers_source"), "stats": stats, "disagreement": dis}
    (out_dir / "existing_coverage.json").write_text(json.dumps(info, indent=2), encoding="utf-8")

    sites = sc.layers.sites
    plots.rsrp_pair(figs / "s02_rsrp.png", sc.grid, sc.study_mask, sc.dem,
                    {f"Hata ({r.hata_env}), terrain-blind": best["hata"],
                     "terrain-aware (knife-edge + ground reflection + clutter)": best["terrain"]},
                    sites, r.threshold_dbm, f"{cfg.region.name}: predicted RSRP of existing sites")
    plots.gap_map(figs / "s02_gap_terrain.png", sc.grid, sc.study_mask, sc.dem, sc.pop, cov["terrain"], sites,
                  title=f"{cfg.region.name}: who has no usable signal (terrain model)")
    plots.disagreement_map(figs / "s02_disagreement.png", sc.grid, sc.study_mask, sc.dem, cov["hata"],
                           cov["terrain"], sc.pop, title=f"{cfg.region.name}: where the models disagree")
    print(f"  Hata-only (overstated) people: {dis['a_only_pop']:,.0f}   ({time.perf_counter() - t0:.1f} s)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
