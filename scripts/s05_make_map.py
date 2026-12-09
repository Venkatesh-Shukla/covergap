"""Stage 7: export the interactive coverage map.  # claude: thin script

    python scripts/s05_make_map.py            -> reports/coverage_map_<region>.html
"""

from __future__ import annotations

import argparse
import sys

import pandas as pd

from covergap.cli import add_region_args, config_from_args
from covergap.config import region_dir, region_slug
from covergap.pipeline import Scenario
from covergap.viz.maps import coverage_map


def main(argv=None) -> int:
    a = add_region_args(argparse.ArgumentParser(description=__doc__)).parse_args(argv)
    cfg = config_from_args(a)
    sc = Scenario.load(cfg)
    picks = region_dir(cfg) / f"proposed_sites_{cfg.model}.csv"
    df = pd.read_csv(picks) if picks.exists() else None
    m = coverage_map(sc, df, title=f"CoverGap: {cfg.region.name}")
    out = cfg.paths.figures_dir.parent / f"coverage_map_{region_slug(cfg.region.name)}.html"
    m.save(str(out))
    print(f"wrote {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
