"""Stage 0: resolve the region and download open data.  # claude: (thin script)

Examples
    python scripts/s00_download_data.py                       # print region info only
    python scripts/s00_download_data.py --district "Shimla"   # bbox from geoBoundaries
    python scripts/s00_download_data.py --download boundaries pop1km dem
    python scripts/s00_download_data.py --download ookla --ookla-quarter 2026-Q3

Datasets (cite these in the report; licences in brackets)
    DEM          Copernicus GLO-30, AWS Open Data           [Copernicus DEM licence, free]
    Population   WorldPop 2020 India                        [CC BY 4.0]
    Boundaries   geoBoundaries gbOpen IND ADM2              [CC BY 4.0]  (never draw intl borders)
    Towers       OpenCelliD (manual, needs a free token)    [CC BY-SA 4.0]
    Validation   Ookla Open Data mobile tiles               [CC BY-NC-SA 4.0]
"""

from __future__ import annotations

import argparse
import json
import shutil
import sys
import urllib.request
from pathlib import Path

from covergap.config import DEFAULT_CONFIG, PROJECT_ROOT, read_raw
from covergap.region import (
    _km_wide,
    buffered_bbox,
    dem_tiles,
    district_bbox,
    region_epsg,
    tile_url,
)

GEOBOUNDARIES_API = "https://www.geoboundaries.org/api/current/gbOpen/IND/ADM2/"
WORLDPOP = {
    "pop1km": "https://data.worldpop.org/GIS/Population/Global_2000_2020_1km_UNadj/2020/IND/"
              "ind_ppp_2020_1km_Aggregated_UNadj.tif",
    "pop100m": "https://data.worldpop.org/GIS/Population/Global_2000_2020_Constrained/2020/"
               "BSGM/IND/ind_ppp_2020_constrained.tif",
}
OOKLA_URL = ("https://ookla-open-data.s3.amazonaws.com/parquet/performance/type=mobile/"
             "year={y}/quarter={q}/{y}-{m:02d}-01_performance_mobile_tiles.parquet")
ASK_ABOVE_MB = 500  # CLAUDE.md section 9: ask before any download over 500 MB

# Fallback while dem_tiles()/tile_name() are still TODO(you): the default Shimla region.
SHIMLA_TILES = [f"Copernicus_DSM_COG_10_N{la}_00_E0{lo}_00_DEM" for la in (30, 31) for lo in (76, 77)]


class _Settings:
    """What this script needs from config.yaml. Uses load_config() once it works,
    and falls back to the raw YAML while build_config is still TODO(you)."""

    def __init__(self, path: Path) -> None:
        try:
            from covergap.config import load_config

            cfg = load_config(path)
            self.name, self.bbox, self.crs = cfg.region.name, cfg.region.bbox, cfg.region.crs
            self.km, self.raw_dir = cfg.radio.max_radius_km, cfg.paths.raw_dir
            self.boundaries = cfg.paths.boundaries_file
        except NotImplementedError:
            raw = read_raw(path)
            reg, paths = raw["region"], raw.get("paths", {})
            self.name, self.bbox = reg["name"], tuple(float(v) for v in reg["bbox"])
            self.crs = reg.get("crs", "auto")
            self.km = float(raw.get("radio", {}).get("max_radius_km", 15))
            self.raw_dir = PROJECT_ROOT / paths.get("raw_dir", "data/raw")
            self.boundaries = PROJECT_ROOT / paths.get(
                "boundaries_file", "data/raw/geoBoundaries-IND-ADM2.geojson")


HEADERS = {"User-Agent": "covergap/0.1 (research downloader)"}  # some hosts 403 python-urllib


def _open(url: str, timeout: int, method: str = "GET"):
    return urllib.request.urlopen(urllib.request.Request(url, headers=HEADERS, method=method),
                                  timeout=timeout)


def _size_mb(url: str) -> float | None:
    try:
        req = urllib.request.Request(url, headers=HEADERS, method="HEAD")
        with urllib.request.urlopen(req, timeout=30) as r:
            n = r.headers.get("Content-Length")
            return int(n) / 1e6 if n else None
    except Exception:
        return None


def download(url: str, dest: Path, yes: bool = False) -> Path:
    """Stream url -> dest, skipping files that already exist."""
    if dest.exists() and dest.stat().st_size > 0:
        print(f"  = {dest.name} (already there)")
        return dest
    mb = _size_mb(url)
    if mb and mb > ASK_ABOVE_MB and not yes:
        print(f"  ! {dest.name} is {mb:,.0f} MB (> {ASK_ABOVE_MB} MB). Re-run with --yes to fetch it.")
        return dest
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(dest.suffix + ".part")
    print(f"  > {dest.name} ({mb:,.0f} MB)" if mb else f"  > {dest.name}")
    with _open(url, 120) as r, tmp.open("wb") as f:
        shutil.copyfileobj(r, f, length=1 << 20)
    tmp.replace(dest)
    return dest


def get_boundaries(dest: Path) -> None:
    with _open(GEOBOUNDARIES_API, 60) as r:
        meta = json.load(r)
    # simplified geometry is plenty for bbox lookup and masking
    url = meta.get("simplifiedGeometryGeoJSON") or meta["gjDownloadURL"]
    download(url, dest)


def ookla_url(quarter: str) -> str:
    y, q = quarter.upper().split("-Q")
    return OOKLA_URL.format(y=int(y), q=int(q), m=3 * (int(q) - 1) + 1)


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--config", default=None, help="path to config.yaml")
    p.add_argument("--district", default=None, help="district name (geoBoundaries ADM2)")
    p.add_argument("--download", nargs="*", default=[],
                   choices=["boundaries", "dem", "pop1km", "pop100m", "ookla", "all"])
    p.add_argument("--ookla-quarter", default="2026-Q3", help="e.g. 2026-Q3")
    p.add_argument("--yes", action="store_true", help=f"allow downloads > {ASK_ABOVE_MB} MB")
    a = p.parse_args(argv)

    cfg = _Settings(Path(a.config) if a.config else DEFAULT_CONFIG)
    raw = cfg.raw_dir
    want = set(a.download)
    if "all" in want:
        want = {"boundaries", "dem", "pop1km", "ookla"}

    # boundaries first: --district needs them
    if "boundaries" in want or (a.district and not cfg.boundaries.exists()):
        print("geoBoundaries IND ADM2:")
        try:
            get_boundaries(cfg.boundaries)
        except Exception as e:
            print(f"  x boundaries failed: {e}")
            print("    manual: https://www.geoboundaries.org -> India, ADM2, gbOpen -> save as "
                  f"{cfg.boundaries}")
            if a.district:
                return 1

    bbox, name = cfg.bbox, cfg.name
    if a.district:
        bbox = district_bbox(a.district, cfg.boundaries)  # TODO(you) must work for this flag
        name = a.district

    w_km, h_km = _km_wide(bbox)
    print(f"\nRegion   : {name}")
    print(f"bbox     : ({bbox[0]:.4f}, {bbox[1]:.4f}, {bbox[2]:.4f}, {bbox[3]:.4f})"
          f"  ~{w_km:.0f} x {h_km:.0f} km")

    try:
        print(f"EPSG     : {region_epsg(bbox, cfg.crs)}")
    except NotImplementedError:
        print("EPSG     : (region_epsg / utm_epsg still TODO(you))")

    km = cfg.km
    try:
        bb = buffered_bbox(bbox, km)
        print(f"buffered : ({bb[0]:.4f}, {bb[1]:.4f}, {bb[2]:.4f}, {bb[3]:.4f})  (+{km:g} km)")
        tiles = dem_tiles(bb)
    except NotImplementedError:
        tiles = SHIMLA_TILES if not a.district else []
        print("buffered : (buffered_bbox / dem_tiles still TODO(you); using the Shimla tile list)")
    print(f"DEM tiles: {len(tiles)}")
    for t in tiles:
        print(f"           {t}")

    if "dem" in want:
        print("\nCopernicus GLO-30:")
        for t in tiles:
            try:
                download(tile_url(t), raw / "dem" / f"{t}.tif", a.yes)
            except Exception as e:  # tiles over the sea do not exist
                print(f"  x {t}: {e}")
    for key in ("pop1km", "pop100m"):
        if key in want:
            print(f"\nWorldPop ({key}):")
            download(WORLDPOP[key], raw / "pop" / Path(WORLDPOP[key]).name, a.yes)
    if "ookla" in want:
        url = ookla_url(a.ookla_quarter)
        print(f"\nOokla mobile tiles {a.ookla_quarter}:")
        download(url, raw / "ookla" / Path(url).name, a.yes)

    if want:
        print("\nManual step - OpenCelliD (free token): https://opencellid.org/downloads.php")
        print(f"  download 404.csv.gz and 405.csv.gz into {raw / 'towers'}")
        print("  (Stage 1 falls back to synthetic towers if they are missing)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
