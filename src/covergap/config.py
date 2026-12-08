"""Load config.yaml into typed dataclasses.

load_config() reads the YAML, build_config() turns the dict into a Config with defaults
for every missing section, and validate_config() rejects values that would give silent
nonsense later. Stage 6 adds load_params(region), which wraps this and prefers
params/<region>.yaml when it exists (the Phase 2 hook).
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

import yaml

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_CONFIG = PROJECT_ROOT / "config.yaml"

BBox = tuple[float, float, float, float]  # lon_min, lat_min, lon_max, lat_max (degrees)


@dataclass
class RegionCfg:
    name: str
    bbox: BBox
    district: str | None = None
    crs: str = "auto"  # "auto" -> UTM zone from bbox centre


@dataclass
class GridCfg:
    resolution_m: float = 200.0


@dataclass
class RadioCfg:
    freq_mhz: float = 900.0
    tx_power_dbm: float = 43.0
    tx_gain_dbi: float = 17.0
    cable_loss_db: float = 3.0
    rx_gain_dbi: float = 0.0
    tower_height_m: float = 30.0
    rx_height_m: float = 1.5
    clutter_loss_db: float = 10.0
    threshold_dbm: float = -100.0
    max_radius_km: float = 15.0


@dataclass
class PlacementCfg:
    n_candidates: int = 400
    budget_towers: int = 15
    min_spacing_km: float = 3.0
    seed: int = 42


@dataclass
class TowersCfg:
    radio: str = "LTE"                    # OpenCelliD radio type to keep
    mcc: tuple[int, ...] = (404, 405)     # India's mobile country codes
    cluster_radius_m: float = 300.0       # cells closer than this form one site
    n_synthetic: int = 40                 # synthetic fallback: number of sites
    synthetic_min_spacing_km: float = 2.0  # synthetic fallback: min distance between sites


@dataclass
class PathsCfg:
    raw_dir: Path = Path("data/raw")
    processed_dir: Path = Path("data/processed")
    figures_dir: Path = Path("reports/figures")
    boundaries_file: Path = Path("data/raw/geoBoundaries-IND-ADM2.geojson")

    def resolve(self, root: Path) -> PathsCfg:
        """Return a new PathsCfg with every relative path anchored at `root`.

        Absolute paths are kept as they are, and `self` is not changed.
        Example: root "C:/proj", raw_dir "data/raw" -> raw_dir "C:/proj/data/raw".
        """
        resolved = {}
        for name, value in asdict(self).items():
            if Path(value).is_absolute():
                resolved[name] = Path(value)
            else:
                resolved[name] = Path(root) / Path(value)

        return PathsCfg(**resolved)


@dataclass
class Config:
    region: RegionCfg
    grid: GridCfg = field(default_factory=GridCfg)
    radio: RadioCfg = field(default_factory=RadioCfg)
    placement: PlacementCfg = field(default_factory=PlacementCfg)
    towers: TowersCfg = field(default_factory=TowersCfg)
    paths: PathsCfg = field(default_factory=PathsCfg)
    model: str = "terrain"  # "hata" | "terrain"
    source_file: Path | None = None  # which YAML this came from (recorded with every run)

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d["source_file"] = str(self.source_file) if self.source_file else None
        return d


def build_config(
    raw: dict[str, Any], source: Path | None = None, root: Path = PROJECT_ROOT
) -> Config:
    """Turn the parsed YAML dict into a validated Config.

    Only `region` (with `name` and `bbox`) is required. Missing or empty sections
    (grid, radio, placement, paths) fall back to the dataclass defaults; unknown keys
    raise TypeError so typos in config.yaml fail loudly. The bbox becomes a tuple of
    4 floats, paths are anchored at `root`, and the result is checked with
    validate_config() before it is returned.

    Args:
        raw:    dict from yaml.safe_load(config.yaml).
        source: the YAML file it came from (stored in Config.source_file).
        root:   folder that relative paths are anchored to.

    Raises:
        KeyError: region, name or bbox missing.
        TypeError: an unknown key in grid / radio / placement / paths.
        ValueError: from validate_config().
    """
    reg = raw["region"]
    if not reg:
        raise KeyError("region")
    if reg["name"] is None:
        raise KeyError("name")
    if reg["bbox"] is None:
        raise KeyError("bbox")

    region_cfg = RegionCfg(
        name=reg["name"],
        bbox=tuple(float(x) for x in reg["bbox"]),
        district=reg.get("district"),
        crs=reg.get("crs", "auto"),
    )

    grid_cfg = GridCfg(**(raw.get("grid") or {}))
    radio_cfg = RadioCfg(**(raw.get("radio") or {}))
    placement_cfg = PlacementCfg(**(raw.get("placement") or {}))
    # TODO(you) #C4 (~5 min): build towers_cfg from raw["towers"] the same way as the three
    #   lines above, and pass towers=towers_cfg to Config(...) below. YAML gives `mcc` as a
    #   list: convert it with tuple(...) when present. Test: tests/test_config.py::test_towers_*

    raw_paths = raw.get("paths") or {}
    paths_cfg = PathsCfg(**{k: Path(v) for k, v in raw_paths.items()}).resolve(
        root
    )

    cfg = Config(
        region=region_cfg,
        grid=grid_cfg,
        radio=radio_cfg,
        placement=placement_cfg,
        paths=paths_cfg,
        model=raw.get("model", "terrain"),
        source_file=source,
    )
    validate_config(cfg)
    return cfg


def validate_config(cfg: Config) -> None:
    """Raise ValueError, naming the field, for a config that would give silent nonsense.

    Checks that the bbox is ordered (lon_min < lon_max, lat_min < lat_max) and lies inside
    India's rough extent (lon 60-100, lat 0-40, which also catches swapped lat/lon), that
    model is "hata" or "terrain", that grid.resolution_m and radio.max_radius_km are
    positive, and that placement.budget_towers is at least 1. Returns None when valid.
    """
    bbox = cfg.region.bbox
    min_lon, min_lat, max_lon, max_lat = bbox

    if not (min_lon < max_lon and min_lat < max_lat):
        raise ValueError(f"Invalid bbox ordering: {bbox}")
    if not (60 <= min_lon <= max_lon <= 100):
        raise ValueError(f"Longitude out of bounds: {bbox}")
    if not (0 <= min_lat <= max_lat <= 40):
        raise ValueError(f"Latitude out of bounds: {bbox}")
    if cfg.model not in {"hata", "terrain"}:
        raise ValueError(f"Invalid model: {cfg.model}")
    if cfg.grid.resolution_m <= 0:
        raise ValueError(f"grid.resolution_m must be positive: {cfg.grid.resolution_m}")
    if cfg.radio.max_radius_km <= 0:
        raise ValueError(f"Radio max_radius_km must be positive: {cfg.radio.max_radius_km}")
    if cfg.placement.budget_towers < 1:
        raise ValueError(f"Placement budget_towers must be at least 1: {cfg.placement.budget_towers}")

    return None


def load_config(path: str | Path = DEFAULT_CONFIG) -> Config:
    """Read a YAML config file into a validated Config."""
    path = Path(path)
    with path.open(encoding="utf-8") as f:
        raw = yaml.safe_load(f)
    return build_config(raw, path)


def read_raw(path: str | Path = DEFAULT_CONFIG) -> dict[str, Any]:
    """Raw YAML dict, no validation (used by scripts that only need a few fields)."""
    with Path(path).open(encoding="utf-8") as f:
        return yaml.safe_load(f)
