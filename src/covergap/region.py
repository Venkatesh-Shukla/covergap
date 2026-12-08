"""Any-region support: UTM zone, buffered bbox, DEM tile names, --district lookup.

Everything that depends on WHERE the study area is lives here, so the rest of the
package works for any Indian district without hard-coded zones or tiles.
"""

from __future__ import annotations

import math
from pathlib import Path

from covergap.config import BBox

KM_PER_DEG_LAT = 111.32  # mean km per degree of latitude (good to ~0.5% across India)

COPERNICUS_BUCKET = "https://copernicus-dem-30m.s3.amazonaws.com"


def utm_epsg(lon: float, lat: float) -> int:
    """EPSG code of the WGS84 / UTM zone that contains (lon, lat).

    UTM zones are 6 degrees wide starting at -180, so zone = int((lon + 180) / 6) + 1;
    northern-hemisphere codes are 32600 + zone. A point exactly on a zone line belongs
    to the zone to its east (78.0 E -> zone 44).

    Args:
        lon: longitude in degrees (east positive).
        lat: latitude in degrees; must be >= 0 (all of India is north of the equator).

    Returns:
        EPSG code, e.g. 32643 for Shimla (zone 43) and 32646 for Guwahati (zone 46).

    Raises:
        ValueError: lat < 0, where a 326xx code would be silently wrong.
    """
    if lat < 0:
        raise ValueError(f"lat {lat} < 0: India is north of the equator")
    zone = int((lon + 180) / 6) + 1
    return 32600 + zone


def bbox_center(bbox: BBox) -> tuple[float, float]:
    """(lon, lat) midpoint of a bbox, e.g. (76.85, 30.85, 77.50, 31.40) -> (77.175, 31.125)."""
    lon_min, lat_min, lon_max, lat_max = bbox
    return ((lon_min + lon_max) / 2, (lat_min + lat_max) / 2)


def region_epsg(bbox: BBox, crs: str = "auto") -> int:
    """EPSG code to use for a region.

    "auto" (any case) picks the UTM zone of the bbox centre; "EPSG:nnnnn" (any case)
    returns nnnnn. This is the only place an EPSG code is chosen (CLAUDE.md section 8).

    Raises:
        ValueError: crs is neither "auto" nor "EPSG:nnnnn".
    """
    if crs.lower() == "auto":
        return utm_epsg(*bbox_center(bbox))
    if crs.lower().startswith("epsg:"):
        return int(crs.split(":")[1])
    raise ValueError(f"Unknown crs {crs!r}: must be 'auto' or 'EPSG:nnnnn'")


def buffered_bbox(bbox: BBox, km: float) -> BBox:
    """Grow a lon/lat bbox by `km` kilometres on every side.

    Used so that towers and terrain just outside the study area still count
    (edge-effect guardrail, CLAUDE.md section 8). Latitude grows by km / 111.32 degrees.
    A degree of longitude shrinks with cos(latitude), so the longitude buffer uses the
    latitude furthest from the equator, which keeps it at least `km` everywhere in the box.

    Args:
        bbox: (lon_min, lat_min, lon_max, lat_max) in degrees.
        km:   buffer distance in km (config radio.max_radius_km, 15 by default).

    Returns:
        The grown (lon_min, lat_min, lon_max, lat_max) in degrees. For Shimla
        (76.85, 30.85, 77.50, 31.40) with 15 km -> (76.692, 30.715, 77.658, 31.535).
    """
    min_lon, min_lat, max_lon, max_lat = bbox
    dlat_deg = km / KM_PER_DEG_LAT
    max_abs_lat = max(abs(min_lat), abs(max_lat))
    dlon_deg = km / (KM_PER_DEG_LAT * math.cos(math.radians(max_abs_lat)))
    return (min_lon - dlon_deg, min_lat - dlat_deg, max_lon + dlon_deg, max_lat + dlat_deg)


def dem_tiles(bbox: BBox) -> list[str]:
    """Sorted names of the 1 x 1 degree Copernicus GLO-30 tiles that cover `bbox`.

    Pass the BUFFERED bbox. Tiles are named after their south-west corner and the
    ranges run floor(min)..ceil(max)-1, so a box ending exactly on a whole degree does
    not pull in an extra tile. The buffered Shimla box gives 4 tiles:
    N30/N31 x E076/E077.
    """
    lon_min, lat_min, lon_max, lat_max = bbox
    lats = range(math.floor(lat_min), math.ceil(lat_max))
    lons = range(math.floor(lon_min), math.ceil(lon_max))
    return sorted(tile_name(lat, lon) for lat in lats for lon in lons)


def tile_name(lat_sw: int, lon_sw: int) -> str:
    """Copernicus GLO-30 tile name for the tile whose south-west corner is (lat_sw, lon_sw).

    Latitude is zero-padded to 2 digits and longitude to 3, with N/S and E/W from the
    sign: tile_name(31, 77) -> "Copernicus_DSM_COG_10_N31_00_E077_00_DEM".
    """
    ns = "N" if lat_sw >= 0 else "S"
    ew = "E" if lon_sw >= 0 else "W"
    return f"Copernicus_DSM_COG_10_{ns}{abs(lat_sw):02d}_00_{ew}{abs(lon_sw):03d}_00_DEM"


def tile_url(name: str) -> str:
    """Public AWS Open Data URL of a Copernicus tile (no login)."""
    return f"{COPERNICUS_BUCKET}/{name}/{name}.tif"


# ---------------------------------------------------------------------------
# --district lookup (P1, first item on the cut list)
# ---------------------------------------------------------------------------
def read_boundaries(boundaries_file: str | Path):
    """geoBoundaries ADM2 file -> GeoDataFrame in EPSG:4326."""
    import geopandas as gpd

    return gpd.read_file(boundaries_file).to_crs(4326)


def norm_name(s: str) -> str:
    """Lower-case a district name and keep only letters and digits, for matching.

    "Leh (Ladakh)" -> "lehladakh", so case, spaces and punctuation never block a match.
    """
    value = ""
    for char in s:
        if char.isalnum():
            value += char.lower()
    return value


def match_district(gdf, name: str):
    """The single row of `gdf` whose shapeName matches `name` after norm_name().

    Args:
        gdf:  GeoDataFrame with a "shapeName" column (geoBoundaries ADM2).
        name: district name as the user typed it.

    Returns:
        A GeoDataFrame with exactly one row.

    Raises:
        KeyError: no match (the message lists up to 5 close names), or 2+ matches,
            e.g. "Bilaspur" in Himachal Pradesh and Chhattisgarh. Matches are never
            merged; the user must pass a bbox instead.
    """
    import difflib
    keys = gdf["shapeName"].astype(str).map(norm_name)
    hits = gdf[keys == norm_name(name)]
    if len(hits) == 0:
        all_names = gdf["shapeName"].astype(str).map(norm_name).tolist()
        close_matches = difflib.get_close_matches(norm_name(name), all_names, n=5)
        raise KeyError(f"No match for district {name!r}. Close matches: {close_matches}")
    elif len(hits) > 1:
        raise KeyError(f"Ambiguous match for district {name!r}: multiple entries found.")
    else:
        return hits


def district_bbox(name: str, boundaries_file: str | Path) -> BBox:
    """(lon_min, lat_min, lon_max, lat_max) of a district, as 4 plain Python floats."""
    row = match_district(read_boundaries(boundaries_file), name)
    return tuple(float(x) for x in row.total_bounds)


def district_polygon(name: str, boundaries_file: str | Path):
    """Shapely geometry of a district (for masking maps in Stage 7)."""
    row = match_district(read_boundaries(boundaries_file), name)
    return row.geometry.iloc[0]


def _km_wide(bbox: BBox) -> tuple[float, float]:
    """Approximate (width_km, height_km) of a bbox, for printing."""
    lon_min, lat_min, lon_max, lat_max = bbox
    lat_c = (lat_min + lat_max) / 2
    return ((lon_max - lon_min) * KM_PER_DEG_LAT * math.cos(math.radians(lat_c)),
            (lat_max - lat_min) * KM_PER_DEG_LAT)
