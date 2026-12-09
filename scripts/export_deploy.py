"""Copy prepared districts into deploy_data/ so the website can run without raw data.  # claude: I/O

    .venv/Scripts/python scripts/export_deploy.py              # every built district
    .venv/Scripts/python scripts/export_deploy.py Shimla Kullu

Copies dem.npy, pop.npy, sites.csv, grid.json and region.yaml (a few MB per district);
path-loss caches are rebuilt on the server in seconds.
"""

from __future__ import annotations

import shutil
import sys

import yaml

from covergap.config import DEPLOY_DIR, load_params, region_dir, region_slug

FILES = ("dem.npy", "pop.npy", "sites.csv", "grid.json")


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


def main(argv=None) -> int:
    names = list(argv if argv is not None else sys.argv[1:])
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
