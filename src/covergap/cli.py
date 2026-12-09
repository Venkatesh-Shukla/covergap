"""Shared command-line options for scripts/ (--region, --district, --bbox, --model).  # claude: CLI glue"""

from __future__ import annotations

import argparse

from covergap.config import Config, load_params


def add_region_args(p: argparse.ArgumentParser) -> argparse.ArgumentParser:
    p.add_argument("--region", default=None, help="region name (params/<region>.yaml if present)")
    p.add_argument("--district", default=None,
                   help="any Indian district: bbox from geoBoundaries ADM2 (needs its DEM tiles)")
    p.add_argument("--bbox", default=None, help="lon_min,lat_min,lon_max,lat_max")
    p.add_argument("--model", default=None, choices=["hata", "terrain"])
    return p


def config_from_args(a: argparse.Namespace) -> Config:
    """load_params() plus the command-line region overrides."""
    over: dict = {}
    name = a.region or a.district
    if a.district:
        from covergap.region import district_bbox

        cfg0 = load_params(name)
        bbox = district_bbox(a.district, cfg0.paths.boundaries_file)
        over["region"] = {"name": name, "district": a.district, "bbox": list(bbox)}
    if a.bbox:
        over.setdefault("region", {})["bbox"] = [float(v) for v in a.bbox.split(",")]
    if a.model:
        over["model"] = a.model
    return load_params(name, overrides=over or None)
