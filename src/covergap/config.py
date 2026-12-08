"""Load config.yaml into typed dataclasses.

Stage 0. The dataclasses and the YAML read are `# claude:`; resolve, build_config and
validate_config are TODO(you). Stage 6 adds load_params(region), which wraps this and
prefers params/<region>.yaml when it exists (the Phase 2 hook).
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
class PathsCfg:
    raw_dir: Path = Path("data/raw")
    processed_dir: Path = Path("data/processed")
    figures_dir: Path = Path("reports/figures")
    boundaries_file: Path = Path("data/raw/geoBoundaries-IND-ADM2.geojson")

    # -----------------------------------------------------------------------
    # TODO(you) #C1  (~5 min)
    # -----------------------------------------------------------------------
    def resolve(self, root: Path) -> PathsCfg:
        """Return a NEW PathsCfg with every relative path anchored at `root`.

        # TODO(you):
        #   For each field (asdict(self).items() gives name -> value):
        #     keep it if Path(value).is_absolute(), else root / value
        #   Return PathsCfg(**those). Do not mutate self.
        # Worked example: root=Path("C:/proj"), raw_dir=Path("data/raw")
        #   -> raw_dir == Path("C:/proj/data/raw"); an absolute path stays unchanged.
        """
        raise NotImplementedError("TODO(you): PathsCfg.resolve")


@dataclass
class Config:
    region: RegionCfg
    grid: GridCfg = field(default_factory=GridCfg)
    radio: RadioCfg = field(default_factory=RadioCfg)
    placement: PlacementCfg = field(default_factory=PlacementCfg)
    paths: PathsCfg = field(default_factory=PathsCfg)
    model: str = "terrain"  # "hata" | "terrain"
    source_file: Path | None = None  # which YAML this came from (recorded with every run)

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d["source_file"] = str(self.source_file) if self.source_file else None
        return d


# ---------------------------------------------------------------------------
# TODO(you) #C2  (~20 min)
# ---------------------------------------------------------------------------
def build_config(raw: dict[str, Any], source: Path | None = None,
                 root: Path = PROJECT_ROOT) -> Config:
    """Turn the parsed YAML dict into a validated Config.

    Args:
        raw:    dict from yaml.safe_load(config.yaml). Only `region` (with `name`
                and `bbox`) is required; every other section may be missing and
                then falls back to the dataclass defaults.
        source: the YAML file it came from (stored in Config.source_file).
        root:   folder that relative paths are anchored to.

    # TODO(you):
    #   1. region: RegionCfg(name, bbox as a tuple of 4 floats, district (may be absent),
    #      crs (default "auto")). A missing region/name/bbox -> KeyError is fine.
    #   2. grid / radio / placement: XxxCfg(**raw.get("xxx", {}))  -> unknown keys
    #      raise TypeError, which is what we want (typos in config.yaml fail loudly).
    #   3. paths: PathsCfg with every value wrapped in Path(...), then .resolve(root).
    #   4. model: raw.get("model", "terrain"); source_file=source.
    #   5. call validate_config(cfg) and return cfg.
    # Worked example: build_config({"region": {"name": "X", "bbox": [77, 30, 77.5, 30.5]}})
    #   -> cfg.radio.freq_mhz == 900.0, cfg.model == "terrain", cfg.region.crs == "auto",
    #      cfg.region.bbox == (77.0, 30.0, 77.5, 30.5)  (a tuple, not a list)
    """
    raise NotImplementedError("TODO(you): build_config")


# ---------------------------------------------------------------------------
# TODO(you) #C3  (~10 min)
# ---------------------------------------------------------------------------
def validate_config(cfg: Config) -> None:
    """Raise ValueError on a config that would give silent nonsense later.

    # TODO(you): raise ValueError (with a message naming the field) when
    #   - bbox is not ordered: need lon_min < lon_max and lat_min < lat_max
    #   - bbox is outside India's rough extent: every lon in [60, 100], every lat in [0, 40]
    #     (this also catches lat/lon swapped: (30.8, 76.8, ...) fails)
    #   - model not in {"hata", "terrain"}
    #   - grid.resolution_m <= 0, or radio.max_radius_km <= 0
    #   - placement.budget_towers < 1
    # Return None when everything is fine.
    """
    raise NotImplementedError("TODO(you): validate_config")


def load_config(path: str | Path = DEFAULT_CONFIG) -> Config:
    """Read a YAML config file into a Config.  # claude: file I/O only"""
    path = Path(path)
    with path.open(encoding="utf-8") as f:
        raw = yaml.safe_load(f)
    return build_config(raw, path)


def read_raw(path: str | Path = DEFAULT_CONFIG) -> dict[str, Any]:
    """Raw YAML dict, no validation.  # claude: used by scripts while build_config is TODO"""
    with Path(path).open(encoding="utf-8") as f:
        return yaml.safe_load(f)
