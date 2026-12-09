"""Phase 2 hook: load_params() and params/<region>.yaml."""

import pytest
import yaml

from covergap.config import DEFAULT_CONFIG, deep_merge, load_params, region_slug


def test_region_slug():
    assert region_slug("Shimla") == "shimla"
    assert region_slug("Leh (Ladakh)") == "leh_ladakh"


def test_deep_merge():
    assert deep_merge({"a": {"b": 1, "c": 2}, "d": 3}, {"a": {"c": 9}}) == {"a": {"b": 1, "c": 9}, "d": 3}


def test_falls_back_to_config(tmp_path):
    cfg = load_params("Shimla", params_dir=tmp_path)
    assert cfg.source_file == DEFAULT_CONFIG
    assert cfg.region.name == "Shimla"


def test_params_file_overrides_and_is_recorded(tmp_path):
    (tmp_path / "shimla.yaml").write_text(yaml.safe_dump({"radio": {"clutter_loss_db": 6.5}}))
    cfg = load_params("Shimla", params_dir=tmp_path)
    assert cfg.radio.clutter_loss_db == 6.5
    assert cfg.radio.freq_mhz == 900                      # untouched values kept
    assert cfg.source_file == tmp_path / "shimla.yaml"


def test_overrides_and_validation(tmp_path):
    assert load_params("Shimla", params_dir=tmp_path, overrides={"model": "hata"}).model == "hata"
    with pytest.raises(ValueError):
        load_params("Shimla", params_dir=tmp_path, overrides={"radio": {"hata_env": "jungle"}})


def test_recorded_region_bbox_is_used(tmp_path, monkeypatch):
    import covergap.config as c

    raw = c.read_raw(DEFAULT_CONFIG)
    raw["paths"] = {**raw.get("paths", {}), "processed_dir": str(tmp_path)}
    cfg_file = tmp_path / "config.yaml"
    cfg_file.write_text(yaml.safe_dump(raw))
    (tmp_path / "kurukshetra").mkdir()
    (tmp_path / "kurukshetra" / "region.yaml").write_text(
        yaml.safe_dump({"region": {"name": "Kurukshetra", "bbox": [76.4, 29.9, 77.1, 30.3]}}))
    cfg = load_params("Kurukshetra", config_path=cfg_file, params_dir=tmp_path / "none")
    assert cfg.region.bbox == (76.4, 29.9, 77.1, 30.3)
