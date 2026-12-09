"""Run the whole CoverGap pipeline for one district with a single command.  # claude: thin script

    .venv/Scripts/python scripts/run_district.py "Kullu"
    .venv/Scripts/python scripts/run_district.py "Bilaspur HP" --bbox 76.4,31.2,76.9,31.6
    .venv/Scripts/python scripts/run_district.py "Kullu" --k 20 --all-experiments --no-open

Steps: look up the district -> download missing DEM tiles -> build layers -> coverage
(both models) -> greedy placement -> Experiment 2 (Hata vs terrain planning) -> map.
Prints a short summary at the end; the district then also appears in the app.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
import webbrowser
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import s00_download_data  # noqa: E402
import s01_build_layers  # noqa: E402
import s02_existing_coverage  # noqa: E402
import s03_place_towers  # noqa: E402
import s04_run_experiments  # noqa: E402
import s05_make_map  # noqa: E402

from covergap.config import load_params, region_dir, region_slug  # noqa: E402


def step(name: str, fn, argv: list[str]) -> float:
    print(f"\n=== {name} " + "=" * max(1, 60 - len(name)))
    t0 = time.perf_counter()
    rc = fn(argv)
    if rc not in (0, None):
        raise SystemExit(f"step '{name}' failed (exit {rc})")
    return time.perf_counter() - t0


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("name", help="district name (geoBoundaries ADM2), or a label when --bbox is given")
    p.add_argument(
        "--bbox", default=None, help="lon_min,lat_min,lon_max,lat_max instead of a district lookup"
    )
    p.add_argument("--k", type=int, default=None, help="number of new towers (default: config)")
    p.add_argument("--all-experiments", action="store_true", help="run Exp 1-6 instead of only Exp 2")
    p.add_argument("--no-open", action="store_true", help="do not open the map in the browser")
    a = p.parse_args(argv)

    where = ["--region", a.name, "--bbox", a.bbox] if a.bbox else ["--district", a.name]
    t0 = time.perf_counter()
    if a.bbox:  # s00 has no --bbox: s01 tells us which tiles are missing
        print("custom bbox: make sure its DEM tiles are in data/raw/dem (s01 lists missing ones)")
    else:
        step(
            "1/6 district lookup + DEM tiles",
            s00_download_data.main,
            ["--district", a.name, "--download", "dem"],
        )
    step("2/6 build layers", s01_build_layers.main, where)
    step("3/6 coverage, both models", s02_existing_coverage.main, where)
    step("4/6 greedy placement", s03_place_towers.main, where + (["--k", str(a.k)] if a.k else []))
    step(
        "5/6 experiments",
        s04_run_experiments.main,
        where + ["--only", "1,2,3,4,5,6" if a.all_experiments else "2"],
    )
    step("6/6 map", s05_make_map.main, where)

    cfg = load_params(a.name)
    info = json.loads((region_dir(cfg) / "existing_coverage.json").read_text(encoding="utf-8"))
    st = info["stats"]
    plan = s04_run_experiments.ROWS
    get = {r["metric"]: r["value"] for r in plan if r["experiment"] == 2 and r["setting"] == "hata_env=rural"}
    k = a.k or cfg.placement.budget_towers
    html = cfg.paths.figures_dir.parent / f"coverage_map_{region_slug(cfg.region.name)}.html"
    print("\n" + "=" * 66)
    print(
        f"{cfg.region.name}: {st['terrain']['pop_total']:,.0f} people, {st['terrain']['area_km2']:,.0f} km2 "
        f"study area, towers: {info['towers_source']}"
    )
    print(
        f"  Existing network: Hata claims {100 * st['hata']['pop_covered_share']:.1f}%, "
        f"terrain model {100 * st['terrain']['pop_covered_share']:.1f}%  "
        f"({100 * (st['hata']['pop_covered_share'] - st['terrain']['pop_covered_share']):+.1f} pp)"
    )
    if get:
        print(
            f"  +{k} towers: Hata-planned {100 * get['hata_plan_actual_terrain']:.1f}%, "
            f"terrain-planned {100 * get['terrain_plan_terrain']:.1f}%  "
            f"({get['terrain_plan_gain_over_hata_plan_pp']:+.1f} pp, both scored with the terrain model)"
        )
    print(f"  Map: {html}   (total {time.perf_counter() - t0:.0f} s)")
    print("  App: type the name in the Region box of the CoverGap app")
    if not a.no_open and html.exists():
        webbrowser.open(html.as_uri())
    return 0


if __name__ == "__main__":
    sys.exit(main())
