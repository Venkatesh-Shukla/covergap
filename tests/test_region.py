"""Stage 0 tests for covergap.region."""

import pytest
from pyproj import Geod

from covergap.region import (
    bbox_center,
    buffered_bbox,
    dem_tiles,
    district_bbox,
    district_polygon,
    match_district,
    norm_name,
    region_epsg,
    tile_name,
    utm_epsg,
)

SHIMLA_BBOX = (76.85, 30.85, 77.50, 31.40)


def test_bbox_center():
    assert bbox_center(SHIMLA_BBOX) == pytest.approx((77.175, 31.125))


# --- utm_epsg ---------------------------------------------------------------
@pytest.mark.parametrize(
    "lon, lat, expected",
    [
        (77.17, 31.10, 32643),  # Shimla
        (91.70, 26.10, 32646),  # Guwahati
        (72.88, 19.07, 32643),  # Mumbai
        (88.36, 22.57, 32645),  # Kolkata
        (78.00, 20.00, 32644),  # exactly on the 78 E zone line -> zone 44 (lines belong to the east)
    ],
)
def test_utm_epsg(lon, lat, expected):
    assert utm_epsg(lon, lat) == expected


def test_utm_epsg_southern_hemisphere_rejected():
    with pytest.raises(ValueError):
        utm_epsg(77.0, -5.0)


def test_region_epsg_auto_and_override():
    assert region_epsg(SHIMLA_BBOX, "auto") == 32643
    assert region_epsg(SHIMLA_BBOX, "AUTO") == 32643
    assert region_epsg(SHIMLA_BBOX, "EPSG:32644") == 32644
    assert region_epsg(SHIMLA_BBOX, "epsg:32644") == 32644


# --- buffered_bbox ----------------------------------------------------------
def test_buffered_bbox_worked_example():
    got = buffered_bbox(SHIMLA_BBOX, 15)
    expected = (76.692134, 30.715253, 77.657866, 31.534747)
    assert got == pytest.approx(expected, abs=1e-6)


def test_buffered_bbox_is_at_least_km_on_every_side():
    """Geodesic check: every side moved out by >= 15 km (and not absurdly more)."""
    geod = Geod(ellps="WGS84")
    b = SHIMLA_BBOX
    g = buffered_bbox(b, 15)
    # west / east sides, measured along the northern and southern edges
    for lat in (b[1], b[3]):
        _, _, west_m = geod.inv(g[0], lat, b[0], lat)
        _, _, east_m = geod.inv(b[2], lat, g[2], lat)
        assert 15_000 * 0.995 <= west_m <= 15_000 * 1.10
        assert 15_000 * 0.995 <= east_m <= 15_000 * 1.10
    _, _, south_m = geod.inv(b[0], g[1], b[0], b[1])
    _, _, north_m = geod.inv(b[0], b[3], b[0], g[3])
    assert south_m == pytest.approx(15_000, rel=0.01)
    assert north_m == pytest.approx(15_000, rel=0.01)


def test_buffered_bbox_zero_km_is_identity():
    assert buffered_bbox(SHIMLA_BBOX, 0) == pytest.approx(SHIMLA_BBOX)


# --- dem_tiles --------------------------------------------------------------
def test_tile_name_format():
    assert tile_name(31, 77) == "Copernicus_DSM_COG_10_N31_00_E077_00_DEM"
    assert tile_name(8, 76) == "Copernicus_DSM_COG_10_N08_00_E076_00_DEM"


def test_dem_tiles_shimla_buffered():
    tiles = dem_tiles(buffered_bbox(SHIMLA_BBOX, 15))
    assert tiles == sorted([tile_name(30, 76), tile_name(30, 77),
                            tile_name(31, 76), tile_name(31, 77)])


def test_dem_tiles_single():
    assert dem_tiles((77.2, 30.2, 77.8, 30.8)) == [tile_name(30, 77)]


def test_dem_tiles_integer_edges_not_overcounted():
    assert dem_tiles((76.5, 30.5, 78.0, 31.0)) == [tile_name(30, 76), tile_name(30, 77)]


# --- district lookup: offline tests on a tiny fake ADM2 file ----------------
@pytest.fixture
def fake_adm2(tmp_path):
    import geopandas as gpd
    from shapely.geometry import box

    gdf = gpd.GeoDataFrame(
        {"shapeName": ["Shimla", "Kullu", "Bilaspur", "Bilaspur", "Leh (Ladakh)"]},
        geometry=[box(77.0, 30.8, 78.3, 31.5), box(76.9, 31.3, 78.0, 32.4),
                  box(76.4, 31.2, 76.9, 31.6), box(81.6, 21.8, 82.5, 23.1),
                  box(75.5, 32.3, 79.5, 35.6)],
        crs=4326,
    )
    path = tmp_path / "adm2.geojson"
    gdf.to_file(path, driver="GeoJSON")
    return gdf, path


def test_norm_name():
    assert norm_name("Leh (Ladakh)") == "lehladakh"
    assert norm_name("  Sri Potti-Sriramulu Nellore") == "sripottisriramulunellore"


def test_match_district_case_and_punctuation(fake_adm2):
    gdf, _ = fake_adm2
    assert len(match_district(gdf, "shimla")) == 1
    assert len(match_district(gdf, "LEH LADAKH")) == 1


def test_match_district_missing_suggests_close_names(fake_adm2):
    gdf, _ = fake_adm2
    with pytest.raises(KeyError, match="Shimla"):
        match_district(gdf, "Shimlaa")


def test_match_district_ambiguous(fake_adm2):
    gdf, _ = fake_adm2
    with pytest.raises(KeyError, match="mbiguous"):
        match_district(gdf, "Bilaspur")


def test_district_bbox_and_polygon_fake(fake_adm2):
    _, path = fake_adm2
    b = district_bbox("Shimla", path)
    assert b == pytest.approx((77.0, 30.8, 78.3, 31.5))
    assert all(type(v) is float for v in b)
    assert district_polygon("kullu", path).bounds == pytest.approx((76.9, 31.3, 78.0, 32.4))


# --- real geoBoundaries file (skipped until downloaded) ---
def test_district_bbox_shimla():
    from covergap.config import load_config

    f = load_config().paths.boundaries_file
    if not f.exists():
        pytest.skip(f"{f} not downloaded yet (run scripts/s00_download_data.py --download boundaries)")
    lon_min, lat_min, lon_max, lat_max = district_bbox("shimla", f)
    # Shimla district centre is around 77.6 E, 31.2 N
    assert lon_min < 77.6 < lon_max
    assert lat_min < 31.2 < lat_max
