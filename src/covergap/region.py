"""Any-region support: UTM zone, buffered bbox, DEM tile names, --district lookup.

Stage 0. All logic is TODO(you); `# claude:` marks file I/O, URLs and printing only.
"""

from __future__ import annotations

import math
from pathlib import Path

from covergap.config import BBox

KM_PER_DEG_LAT = 111.32  # mean km per degree of latitude (good to ~0.5% across India)

COPERNICUS_BUCKET = "https://copernicus-dem-30m.s3.amazonaws.com"


# ---------------------------------------------------------------------------
# TODO(you) #1  (~15 min)
# ---------------------------------------------------------------------------
def utm_epsg(lon: float, lat: float) -> int:
    """EPSG code of the WGS84 / UTM zone that contains (lon, lat).

    Args:
        lon: longitude in degrees (east positive).
        lat: latitude in degrees. All of India is north of the equator,
             so the result is always a 326xx code. Raise ValueError for lat < 0
             rather than silently returning a wrong northern-hemisphere code.

    Returns:
        int, e.g. 32643 for Shimla.

    # TODO(you):
    #   zone = int((lon + 180) / 6) + 1          (zones are 6 deg wide, zone 1 starts at -180)
    #   epsg = 32600 + zone                      (326xx = north, 327xx = south)
    # Worked examples the tests check:
    #   utm_epsg(77.17, 31.10) -> 32643   (Shimla, zone 43)
    #   utm_epsg(91.70, 26.10) -> 32646   (Guwahati, zone 46)
    #   utm_epsg(72.88, 19.07) -> 32643   (Mumbai, zone 43)
    #   utm_epsg(88.36, 22.57) -> 32645   (Kolkata, zone 45)
    """
    raise NotImplementedError("TODO(you): utm_epsg")


# ---------------------------------------------------------------------------
# TODO(you) #1b  (~10 min)
# ---------------------------------------------------------------------------
def bbox_center(bbox: BBox) -> tuple[float, float]:
    """(lon, lat) of the bbox centre.

    # TODO(you): midpoint of lon_min/lon_max and of lat_min/lat_max.
    # Worked example: (76.85, 30.85, 77.50, 31.40) -> (77.175, 31.125)
    """
    raise NotImplementedError("TODO(you): bbox_center")


def region_epsg(bbox: BBox, crs: str = "auto") -> int:
    """EPSG for a region: UTM zone of the bbox centre, unless crs names one explicitly.

    # TODO(you):
    #   crs "auto" (any case) -> utm_epsg(*bbox_center(bbox))
    #   crs "EPSG:32644" or "epsg:32644" -> 32644 (the int after the colon)
    # Guardrail (CLAUDE.md 8): never hard-code an EPSG anywhere else; always go through here.
    """
    raise NotImplementedError("TODO(you): region_epsg")


# ---------------------------------------------------------------------------
# TODO(you) #2  (~20 min)
# ---------------------------------------------------------------------------
def buffered_bbox(bbox: BBox, km: float) -> BBox:
    """Grow a lon/lat bbox by `km` kilometres on every side.

    Used so that towers and terrain just outside the study area still count
    (edge-effect guardrail, CLAUDE.md section 8).

    Args:
        bbox: (lon_min, lat_min, lon_max, lat_max) in degrees.
        km:   buffer distance in km (config radio.max_radius_km, 15 by default).

    Returns:
        (lon_min, lat_min, lon_max, lat_max) in degrees, strictly larger.

    # TODO(you):
    #   dlat_deg = km / KM_PER_DEG_LAT
    #   A degree of longitude shrinks with latitude: km_per_deg_lon = KM_PER_DEG_LAT * cos(lat).
    #   Use the latitude FURTHEST from the equator in the bbox (max |lat|), so the
    #   buffer is never too small anywhere in the box.
    #   dlon_deg = km / (KM_PER_DEG_LAT * cos(radians(that_lat)))
    #   Subtract from the mins, add to the maxes.
    # Worked example (the test checks to 1e-6):
    #   buffered_bbox((76.85, 30.85, 77.50, 31.40), 15)
    #     dlat = 0.134747, dlon = 0.157866 (cos 31.40 deg = 0.85358)
    #     -> (76.692134, 30.715253, 77.657866, 31.534747)
    """
    raise NotImplementedError("TODO(you): buffered_bbox")


# ---------------------------------------------------------------------------
# TODO(you) #3  (~20 min)
# ---------------------------------------------------------------------------
def dem_tiles(bbox: BBox) -> list[str]:
    """Names of the 1 x 1 degree Copernicus GLO-30 tiles that cover `bbox`.

    Pass the BUFFERED bbox. A tile is named after its south-west corner:
        Copernicus_DSM_COG_10_N31_00_E077_00_DEM   covers lat 31..32, lon 77..78

    Args:
        bbox: (lon_min, lat_min, lon_max, lat_max) in degrees, northern/eastern hemisphere.

    Returns:
        Sorted list of tile names (use tile_name() below to format each one).

    # TODO(you):
    #   lats = range(floor(lat_min), ceil(lat_max))     # ceil, not floor+1: a box ending
    #   lons = range(floor(lon_min), ceil(lon_max))     # exactly on 32.0 must NOT add N32
    #   one tile per (lat, lon) pair -> tile_name(lat, lon)
    # Worked examples:
    #   Shimla buffered (76.69, 30.72, 77.66, 31.53) -> 4 tiles:
    #     N30_E076, N30_E077, N31_E076, N31_E077
    #   (77.2, 30.2, 77.8, 30.8)  -> 1 tile  (N30_E077)
    #   (76.5, 30.5, 78.0, 31.0)  -> 2 tiles (N30_E076, N30_E077)   <- integer edges
    """
    raise NotImplementedError("TODO(you): dem_tiles")


# ---------------------------------------------------------------------------
# TODO(you) #3b  (~5 min)
# ---------------------------------------------------------------------------
def tile_name(lat_sw: int, lon_sw: int) -> str:
    """Copernicus GLO-30 tile name for the tile whose SW corner is (lat_sw, lon_sw).

    # TODO(you): an f-string with zero padding: latitude 2 digits, longitude 3 digits,
    #   "N"/"S" and "E"/"W" from the sign, abs() of the number.
    # Worked examples:
    #   tile_name(31, 77) -> "Copernicus_DSM_COG_10_N31_00_E077_00_DEM"
    #   tile_name(8, 76)  -> "Copernicus_DSM_COG_10_N08_00_E076_00_DEM"
    """
    raise NotImplementedError("TODO(you): tile_name")


def tile_url(name: str) -> str:
    """Public AWS Open Data URL of a Copernicus tile (no login).  # claude:"""
    return f"{COPERNICUS_BUCKET}/{name}/{name}.tif"


# ---------------------------------------------------------------------------
# --district lookup (P1, first item on the cut list)
# ---------------------------------------------------------------------------
def read_boundaries(boundaries_file: str | Path):
    """geoBoundaries ADM2 file -> GeoDataFrame in EPSG:4326.  # claude: file I/O only"""
    import geopandas as gpd

    return gpd.read_file(boundaries_file).to_crs(4326)


# TODO(you) #7  (~20 min)
def norm_name(s: str) -> str:
    """Normalise a district name for matching.

    # TODO(you): lower-case and keep only alphanumeric characters (str.isalnum).
    # Worked examples:
    #   norm_name("Leh (Ladakh)")       -> "lehladakh"
    #   norm_name("  Sri Potti-Sriramulu Nellore") -> "sripottisriramulunellore"
    """
    raise NotImplementedError("TODO(you): norm_name")


def match_district(gdf, name: str):
    """The single row of `gdf` whose shapeName matches `name` (via norm_name).

    Args:
        gdf:  GeoDataFrame with a "shapeName" column (geoBoundaries ADM2).
        name: district name as the user typed it.
    Returns:
        A GeoDataFrame with exactly one row.
    Raises:
        KeyError when there is no match. Include up to 5 close names in the
            message: difflib.get_close_matches(name, all_names, n=5).
        KeyError when there are 2+ matches (e.g. "Bilaspur" exists in Himachal
            Pradesh AND Chhattisgarh). Never merge them: the user must pass a bbox.

    # TODO(you):
    #   keys = gdf["shapeName"].astype(str).map(norm_name)
    #   hits = gdf[keys == norm_name(name)]
    #   0 hits -> KeyError with close matches; >1 -> KeyError "ambiguous"; else return hits
    """
    raise NotImplementedError("TODO(you): match_district")


def district_bbox(name: str, boundaries_file: str | Path) -> BBox:
    """(lon_min, lat_min, lon_max, lat_max) of a district, as 4 Python floats.

    # TODO(you): row = match_district(read_boundaries(boundaries_file), name)
    #   row.total_bounds gives a numpy array [minx, miny, maxx, maxy]: convert to a
    #   tuple of float (not np.float64, so it prints and serialises cleanly).
    """
    raise NotImplementedError("TODO(you): district_bbox")


def district_polygon(name: str, boundaries_file: str | Path):
    """Shapely geometry of the district (for masking maps in Stage 7).

    # TODO(you): one line, reusing match_district: the .geometry of its only row.
    """
    raise NotImplementedError("TODO(you): district_polygon")


def _km_wide(bbox: BBox) -> tuple[float, float]:
    """Approximate (width_km, height_km) of a bbox, for printing.  # claude:"""
    lon_min, lat_min, lon_max, lat_max = bbox
    lat_c = (lat_min + lat_max) / 2
    return ((lon_max - lon_min) * KM_PER_DEG_LAT * math.cos(math.radians(lat_c)),
            (lat_max - lat_min) * KM_PER_DEG_LAT)
