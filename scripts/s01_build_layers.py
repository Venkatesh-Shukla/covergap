"""Stage 1: build the DEM, population and tower layers on the buffered grid.  # claude: thin script

    python scripts/s01_build_layers.py                 # default config, 200 m
    python scripts/s01_build_layers.py --res 500       # quick coarse run
    python scripts/s01_build_layers.py --district Kinnaur   # any district (DEM tiles needed)

Writes data/processed/{dem.npy, pop.npy, sites.csv, grid.json} and
reports/figures/s01_quicklook.png.
"""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

import numpy as np

from covergap.cli import add_region_args, config_from_args
from covergap.config import figures_dir, region_dir
from covergap.data.dem import build_dem
from covergap.data.layers import save_layers
from covergap.data.population import build_population
from covergap.data.towers import build_sites
from covergap.grid import Grid
from covergap.region import buffered_bbox, region_epsg


def quicklook(path: Path, grid: Grid, study_bbox, dem, pop, sites, title: str) -> None:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.colors import LightSource, LogNorm

    extent_km = [0, grid.nx * grid.res_m / 1000, 0, grid.ny * grid.res_m / 1000]
    sx = (sites.x_m - grid.x_min) / 1000
    sy = (sites.y_m - grid.y_min) / 1000
    mask = grid.bbox_mask(study_bbox)
    rows, cols = np.where(mask)
    box = dict(x0=cols.min() * grid.res_m / 1000, x1=(cols.max() + 1) * grid.res_m / 1000,
               y0=(grid.ny - rows.max() - 1) * grid.res_m / 1000,
               y1=(grid.ny - rows.min()) * grid.res_m / 1000)

    fig, ax = plt.subplots(1, 2, figsize=(13, 6), constrained_layout=True)
    shade = LightSource(azdeg=315, altdeg=45).hillshade(dem, vert_exag=2, dx=grid.res_m, dy=grid.res_m)
    ax[0].imshow(shade, cmap="gray", extent=extent_km, alpha=0.6)
    im0 = ax[0].imshow(dem, cmap="terrain", extent=extent_km, alpha=0.6)
    fig.colorbar(im0, ax=ax[0], label="elevation (m, surface model)")
    ax[0].set_title("Elevation (Copernicus GLO-30)")
    im1 = ax[1].imshow(np.where(pop > 0, pop, np.nan), cmap="magma_r", extent=extent_km,
                       norm=LogNorm(vmin=max(pop[pop > 0].min(), 0.1), vmax=pop.max()))
    fig.colorbar(im1, ax=ax[1], label="people per cell (log)")
    ax[1].set_title(f"Population (WorldPop 2020), total {pop[mask].sum():,.0f} in study box")
    for a in ax:
        a.scatter(sx, sy, s=18, c="cyan", edgecolor="k", linewidth=0.5, label="tower sites")
        a.plot([box["x0"], box["x1"], box["x1"], box["x0"], box["x0"]],
               [box["y0"], box["y0"], box["y1"], box["y1"], box["y0"]], "w--", lw=1.2,
               label="study area")
        a.set_xlabel("km east")
        a.set_ylabel("km north")
        a.legend(loc="lower right", fontsize=8)
    fig.suptitle(title)
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=130)
    plt.close(fig)


def save_region_record(out_dir: Path, cfg) -> None:
    """region.yaml: lets load_params(<region>) find this region's bbox later."""
    import yaml

    out_dir.mkdir(parents=True, exist_ok=True)
    rec = {"region": {"name": cfg.region.name, "district": cfg.region.district,
                      "bbox": [float(v) for v in cfg.region.bbox], "crs": cfg.region.crs}}
    (out_dir / "region.yaml").write_text(yaml.safe_dump(rec, sort_keys=False), encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__)
    add_region_args(p)
    p.add_argument("--res", type=float, default=None, help="override grid.resolution_m")
    a = p.parse_args(argv)

    t0 = time.perf_counter()
    cfg = config_from_args(a)
    res = a.res or cfg.grid.resolution_m
    study = cfg.region.bbox
    epsg = region_epsg(study, cfg.region.crs)          # zone of the STUDY area centre
    grid = Grid(buffered_bbox(study, cfg.radio.max_radius_km), res, epsg)
    print(f"{cfg.region.name}: {grid}  (study box + {cfg.radio.max_radius_km:g} km)")

    raw = cfg.paths.raw_dir
    dem = build_dem(grid, raw / "dem")
    print(f"  DEM: {np.nanmin(dem):.0f} .. {np.nanmax(dem):.0f} m")
    pop, pop_file, pop_change = build_population(grid, raw / "pop")
    sites = build_sites(grid, pop, raw / "towers", cfg.towers, cfg.placement.seed)

    meta = {"region": cfg.region.name, "config_file": str(cfg.source_file),
            "pop_file": pop_file.name, "pop_total_change": pop_change,
            "towers_source": str(sites.source.iloc[0]) if len(sites) else "none",
            "n_sites": len(sites)}
    out_dir = region_dir(cfg)
    save_region_record(out_dir, cfg)
    save_layers(out_dir, grid, study, dem, pop, sites, meta)
    fig = figures_dir(cfg) / "s01_quicklook.png"
    quicklook(fig, grid, study, dem, pop, sites,
              f"{cfg.region.name}: {grid.ny}x{grid.nx} @ {res:g} m, towers: {meta['towers_source']}")
    print(f"wrote {out_dir} and {fig}  ({time.perf_counter() - t0:.1f} s)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
