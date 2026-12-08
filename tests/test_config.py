"""Stage 0 tests for covergap.config."""

from pathlib import Path

import pytest

from covergap.config import (
    DEFAULT_CONFIG,
    PathsCfg,
    build_config,
    load_config,
    validate_config,
)

MIN = {"region": {"name": "X", "bbox": [77, 30, 77.5, 30.5]}}


def test_paths_resolve_relative_and_absolute(tmp_path):
    absolute = tmp_path / "abs.geojson"
    p = PathsCfg(raw_dir=Path("data/raw"), boundaries_file=absolute)
    r = p.resolve(Path("C:/proj"))
    assert r.raw_dir == Path("C:/proj") / "data/raw"
    assert r.boundaries_file == absolute
    assert p.raw_dir == Path("data/raw"), "resolve() must not mutate self"


def test_build_minimal_uses_defaults():
    cfg = build_config(MIN)
    assert cfg.region.bbox == (77.0, 30.0, 77.5, 30.5)
    assert isinstance(cfg.region.bbox, tuple)
    assert cfg.region.crs == "auto" and cfg.region.district is None
    assert cfg.radio.freq_mhz == 900.0
    assert cfg.model == "terrain"
    assert cfg.placement.seed == 42


def test_build_paths_are_anchored(tmp_path):
    cfg = build_config({**MIN, "paths": {"raw_dir": "data/raw"}}, root=tmp_path)
    assert cfg.paths.raw_dir == tmp_path / "data/raw"


def test_build_unknown_key_fails_loudly():
    with pytest.raises(TypeError):
        build_config({**MIN, "radio": {"freq_mhzz": 900}})


@pytest.mark.parametrize(
    "patch",
    [
        {"region": {"name": "X", "bbox": [77.5, 30, 77, 30.5]}},   # lon order wrong
        {"region": {"name": "X", "bbox": [30, 77, 30.5, 77.5]}},   # lat/lon swapped
        {"model": "cost231"},
        {"grid": {"resolution_m": 0}},
        {"radio": {"max_radius_km": -1}},
        {"placement": {"budget_towers": 0}},
    ],
)
def test_validate_rejects(patch):
    with pytest.raises(ValueError):
        build_config({**MIN, **patch})


def test_validate_accepts_default_file():
    cfg = load_config(DEFAULT_CONFIG)
    validate_config(cfg)  # no exception
    assert cfg.region.name == "Shimla"
    assert cfg.source_file == DEFAULT_CONFIG
    assert cfg.paths.raw_dir.is_absolute()


# --- Stage 1: towers section (TODO #C4) -------------------------------------
def test_towers_defaults_when_missing():
    cfg = build_config(MIN)
    assert cfg.towers.radio == "LTE"
    assert cfg.towers.cluster_radius_m == 300.0


def test_towers_from_yaml():
    cfg = build_config({**MIN, "towers": {"n_synthetic": 12, "mcc": [404]}})
    assert cfg.towers.n_synthetic == 12
    assert cfg.towers.mcc == (404,)
    assert load_config().towers.mcc == (404, 405)
