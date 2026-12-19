"""Prepare deploy_data/ so the website runs without data/raw.  # claude: I/O

    .venv/Scripts/python scripts/export_deploy.py              # every built district
    .venv/Scripts/python scripts/export_deploy.py Shimla Kullu
    .venv/Scripts/python scripts/export_deploy.py --cloud-data # India population + district table

Prebuilt districts: dem.npy, pop.npy, sites.csv, grid.json and region.yaml (a few MB each);
path-loss caches are rebuilt on the server in seconds.

--cloud-data writes what the server needs to build ANY district (covergap.cloud):
  deploy_data/india_pop_500m.tif   WorldPop 2020 100 m, block-summed 5 x 5 (counts preserved)
  deploy_data/districts.csv        geoBoundaries ADM2 names, bounding boxes and centroids
  deploy_data/india_lte_cells.csv.gz  OpenCelliD India LTE cells (if data/raw/towers has them)
"""

from __future__ import annotations

import shutil
import sys

import numpy as np
import yaml

from covergap.config import DEPLOY_DIR, load_params, region_dir, region_slug

FILES = ("dem.npy", "pop.npy", "sites.csv", "grid.json")
POP_FACTOR = 5  # 100 m -> 500 m


def export(name: str) -> int:
    cfg = load_params(name)
    src = region_dir(cfg)
    if not (src / "grid.json").exists():
        print(f'  skip {name}: not built (run scripts/run_district.py "{name}")')
        return 0
    dst = DEPLOY_DIR / region_slug(cfg.region.name)
    dst.mkdir(parents=True, exist_ok=True)
    size = 0
    for f in FILES:
        shutil.copy2(src / f, dst / f)
        size += (dst / f).stat().st_size
    rec = {
        "region": {
            "name": cfg.region.name,
            "district": cfg.region.district,
            "bbox": [float(v) for v in cfg.region.bbox],
            "crs": cfg.region.crs,
        }
    }
    (dst / "region.yaml").write_text(yaml.safe_dump(rec, sort_keys=False), encoding="utf-8")
    print(f"  {cfg.region.name:15s} -> {dst}  ({size / 1e6:.1f} MB)")
    return size


def export_population(factor: int = POP_FACTOR) -> None:
    """Block-sum the India-wide 100 m WorldPop raster into a compact COG (people per pixel)."""
    import rasterio
    from rasterio.windows import Window

    cfg = load_params()
    src_path = cfg.paths.raw_dir / "pop" / "ind_ppp_2020_constrained.tif"
    dst_path = DEPLOY_DIR / f"india_pop_{100 * factor}m.tif"
    with rasterio.open(src_path) as src:
        ny, nx = src.height // factor, src.width // factor
        profile = dict(driver="GTiff", dtype="float32", count=1, width=nx, height=ny, crs=src.crs,
                       transform=src.transform * src.transform.scale(factor, factor), nodata=None,
                       compress="deflate", predictor=3, zlevel=9, tiled=True,
                       blockxsize=256, blockysize=256)
        out = np.zeros((ny, nx), dtype=np.float32)
        strip = 200  # output rows per read
        for r0 in range(0, ny, strip):
            rows = min(strip, ny - r0)
            a = src.read(1, window=Window(0, r0 * factor, nx * factor, rows * factor))
            a = np.where((a == src.nodata) | ~np.isfinite(a) | (a < 0), 0, a).astype(np.float64)
            out[r0:r0 + rows] = a.reshape(rows, factor, nx, factor).sum(axis=(1, 3))
    with rasterio.open(dst_path, "w", **profile) as dst:
        dst.write(out, 1)
        dst.build_overviews([2, 4, 8], rasterio.enums.Resampling.average)
    print(f"  population: {dst_path}  {ny} x {nx}, {out.sum() / 1e6:,.1f} M people, "
          f"{dst_path.stat().st_size / 1e6:.1f} MB")


def export_districts() -> None:
    """districts.csv: one row per ADM2 district, with a unique label for duplicate names."""
    import geopandas as gpd

    cfg = load_params()
    g = gpd.read_file(cfg.paths.boundaries_file).to_crs(4326)
    b = g.geometry.bounds
    c = g.geometry.representative_point()
    df = g[["shapeName"]].rename(columns={"shapeName": "name"}).assign(
        lon_min=b.minx.round(5), lat_min=b.miny.round(5), lon_max=b.maxx.round(5),
        lat_max=b.maxy.round(5), lon=c.x.round(3), lat=c.y.round(3))
    dup = df.name.duplicated(keep=False)
    df["label"] = df.name
    df.loc[dup, "label"] = df[dup].apply(lambda r: f"{r['name']} ({r.lat:.1f}°N {r.lon:.1f}°E)", axis=1)
    df = df.sort_values("label").reset_index(drop=True)
    path = DEPLOY_DIR / "districts.csv"
    df.to_csv(path, index=False)
    print(f"  districts: {path}  {len(df)} rows ({int(dup.sum())} with duplicate names)")


def export_towers() -> None:
    """India LTE cells (lon, lat, mcc, net, samples) for server builds; CC BY-SA 4.0 like the source."""
    from covergap.data.towers import filter_cells, opencellid_files, read_opencellid

    cfg = load_params()
    files = opencellid_files(cfg.paths.raw_dir / "towers", cfg.towers.mcc)
    if not files:
        print("  towers: no OpenCelliD files in data/raw/towers, skipped (server uses synthetic towers)")
        return
    cells = filter_cells(read_opencellid(files), (60.0, 0.0, 100.0, 40.0), cfg.towers.radio)
    cells = cells.drop(columns="radio").round({"lon": 5, "lat": 5})
    path = DEPLOY_DIR / "india_lte_cells.csv.gz"
    cells.to_csv(path, index=False, compression={"method": "gzip", "compresslevel": 9})
    (DEPLOY_DIR / "TOWERS_LICENSE.md").write_text(
        "india_lte_cells.csv.gz: LTE cells with MCC 404/405, filtered from an OpenCelliD export of India\n"
        "(cells last seen 2014-2023). Data (c) OpenCelliD contributors, https://opencellid.org,\n"
        "licensed under CC BY-SA 4.0 (https://creativecommons.org/licenses/by-sa/4.0/). This derived\n"
        "file is shared under the same licence.\n", encoding="utf-8")
    print(f"  towers: {path}  {len(cells):,} LTE cells, {path.stat().st_size / 1e6:.1f} MB")


def main(argv=None) -> int:
    names = list(argv if argv is not None else sys.argv[1:])
    if "--cloud-data" in names:
        DEPLOY_DIR.mkdir(exist_ok=True)
        export_districts()
        export_towers()
        if "--skip-pop" not in names:
            export_population()
        return 0
    if not names:
        root = load_params().paths.processed_dir
        for d in sorted(root.iterdir()):
            if (d / "grid.json").exists():
                rec = d / "region.yaml"
                names.append(
                    yaml.safe_load(rec.read_text())["region"]["name"] if rec.exists() else d.name.title()
                )
    total = sum(export(n) for n in names)
    print(f"deploy_data: {total / 1e6:.1f} MB for {len(names)} districts")
    return 0


if __name__ == "__main__":
    sys.exit(main())
