"""Grid: a lon/lat bbox turned into square UTM cells.

Convention (same as a north-up raster):
    row i = 0 is the NORTH edge, i grows southwards
    col j = 0 is the WEST edge,  j grows eastwards
    arrays have shape (ny, nx)
    cell (i, j) spans x in [x_min + j*res, x_min + (j+1)*res],
                      y in [y_max - (i+1)*res, y_max - i*res]

Stage 0. Everything is TODO(you) except __repr__.
"""

from __future__ import annotations

import numpy as np
from pyproj import Transformer  # noqa: F401  (you need it in __init__)

from covergap.config import BBox, Config
from covergap.region import region_epsg  # noqa: F401  (you need it in __init__ / from_config)


class Grid:
    """Regular UTM grid covering a lon/lat bbox."""

    # -----------------------------------------------------------------------
    # TODO(you) #4  (~30 min)
    # -----------------------------------------------------------------------
    def __init__(self, bbox: BBox, resolution_m: float, epsg: int | None = None) -> None:
        """Project the bbox to UTM, snap it to the resolution and size the grid.

        Args:
            bbox: (lon_min, lat_min, lon_max, lat_max) in degrees.
            resolution_m: cell size in metres (200 by default).
            epsg: UTM EPSG code; None -> region_epsg(bbox) (zone of the bbox centre).

        Must set these attributes (the tests read them):
            self.bbox, self.res_m, self.epsg
            self.x_min, self.x_max, self.y_min, self.y_max   (metres, snapped)
            self.nx, self.ny                                  (ints)
            self._to_utm   = Transformer.from_crs(4326, epsg, always_xy=True)
            self._to_lonlat = Transformer.from_crs(epsg, 4326, always_xy=True)

        # TODO(you):
        #   1. Build the two transformers. always_xy=True means (lon, lat) order in,
        #      (x, y) order out. Without it pyproj expects (lat, lon) for EPSG:4326.
        #   2. Transform ALL FOUR corners, not just two: a lon/lat rectangle is a
        #      slightly rotated quadrilateral in UTM. Take min/max over the 4 x's and 4 y's.
        #   3. Snap outward to the resolution so cell edges sit on round numbers:
        #        x_min = floor(x_min / res) * res,  x_max = ceil(x_max / res) * res  (same for y)
        #   4. nx = round((x_max - x_min) / res), ny = round((y_max - y_min) / res)  -> int
        # Worked example (tests check it):
        #   Grid((76.85, 30.85, 77.50, 31.40), 200)  -> epsg 32643,
        #   x_min = 675800.0, y_max = 3476800.0, nx = 317, ny = 312
        """
        raise NotImplementedError("TODO(you): Grid.__init__")

    # -----------------------------------------------------------------------
    # TODO(you) #5  (~15 min)
    # -----------------------------------------------------------------------
    def cell_centers(self) -> tuple[np.ndarray, np.ndarray]:
        """UTM coordinates of every cell centre.

        Returns:
            X, Y: float64 arrays of shape (ny, nx), metres.
                  X grows along axis 1 (east), Y DEcreases along axis 0 (south).

        # TODO(you):
        #   x = x_min + (j + 0.5) * res   for j in 0..nx-1
        #   y = y_max - (i + 0.5) * res   for i in 0..ny-1      <- minus: row 0 is north
        #   X, Y = np.meshgrid(x, y)     (default indexing='xy' gives shape (ny, nx))
        # Worked example: X[0, 0] = x_min + 100, Y[0, 0] = y_max - 100 at res 200.
        """
        raise NotImplementedError("TODO(you): cell_centers")

    # -----------------------------------------------------------------------
    # TODO(you) #6  (~25 min, both methods)
    # -----------------------------------------------------------------------
    def to_index(self, lon, lat) -> tuple[np.ndarray, np.ndarray]:
        """Cell (i, j) that contains each lon/lat point. Vectorised.

        Args:
            lon, lat: scalars or arrays of the same shape, degrees.
        Returns:
            (i, j) int arrays (0-d for scalar input). Points outside the grid
            give indices outside [0, ny) x [0, nx); check with in_bounds().

        # TODO(you):
        #   x, y = self._to_utm.transform(lon, lat)
        #   j = floor((x - x_min) / res)
        #   i = floor((y_max - y) / res)        <- y_max minus y, again because row 0 is north
        #   cast to int with np.floor(...).astype(np.int64) (not int(): must work on arrays,
        #   and plain int() truncates -0.5 to 0 instead of -1)
        """
        raise NotImplementedError("TODO(you): to_index")

    def to_lonlat(self, i, j) -> tuple[np.ndarray, np.ndarray]:
        """lon/lat of the CENTRE of cell (i, j). Vectorised.

        # TODO(you):
        #   x = x_min + (j + 0.5) * res,  y = y_max - (i + 0.5) * res
        #   return self._to_lonlat.transform(x, y)
        # Round-trip test: to_lonlat(*to_index(lon, lat)) lies within half a cell
        # (100 m at res 200) of (lon, lat) in both x and y.
        """
        raise NotImplementedError("TODO(you): to_lonlat")

    # -----------------------------------------------------------------------
    # TODO(you) #8  helpers (~30 min total). Small, but every later stage uses them.
    # -----------------------------------------------------------------------
    @classmethod
    def from_config(cls, cfg: Config, resolution_m: float | None = None) -> Grid:
        """Grid for cfg.region.bbox.

        # TODO(you): epsg via region_epsg(bbox, cfg.region.crs); resolution is the
        #   argument if given, else cfg.grid.resolution_m.
        """
        raise NotImplementedError("TODO(you): from_config")

    @property
    def shape(self) -> tuple[int, int]:
        """(ny, nx): the shape of every raster on this grid.  # TODO(you)"""
        raise NotImplementedError("TODO(you): shape")

    @property
    def cell_area_km2(self) -> float:
        """Area of one cell in km2.  # TODO(you): 200 m -> 0.04"""
        raise NotImplementedError("TODO(you): cell_area_km2")

    @property
    def crs(self) -> str:
        """CRS string for rasterio/pyproj.  # TODO(you): 32643 -> "EPSG:32643" """
        raise NotImplementedError("TODO(you): crs")

    @property
    def affine(self):
        """rasterio Affine transform of the grid, needed by reproject() in Stage 1.

        # TODO(you): rasterio.transform.from_origin(west, north, xsize, ysize).
        #   Which corner is the origin here? (Hint: row 0 is north.)
        # Check: affine @ (0, 0) == (x_min, y_max) and affine @ (nx, ny) == (x_max, y_min)
        #   (rasterio's Affine takes (col, row), i.e. (j, i)).
        """
        raise NotImplementedError("TODO(you): affine")

    def in_bounds(self, i, j) -> np.ndarray:
        """Boolean array: True where (i, j) is a valid cell. Vectorised.

        # TODO(you): 0 <= i < ny AND 0 <= j < nx, with np.asarray and & (not `and`).
        """
        raise NotImplementedError("TODO(you): in_bounds")

    def xy_to_index(self, x, y) -> tuple[np.ndarray, np.ndarray]:
        """Like to_index but for UTM metres (no projection). Vectorised.

        # TODO(you): the same floor formulas as to_index. Tip: write this first and
        #   make to_index = project + xy_to_index, so the formula lives in one place.
        # Worked example: xy_to_index(x_min + 250, y_max - 450) -> (2, 1) at res 200.
        """
        raise NotImplementedError("TODO(you): xy_to_index")

    def bbox_mask(self, bbox: BBox) -> np.ndarray:
        """Boolean (ny, nx) mask of cells whose CENTRE lies inside a lon/lat bbox.

        Use it to report results only inside the original (unbuffered) bbox
        (edge-effect guardrail, CLAUDE.md 8).

        # TODO(you): cell_centers() -> back to lon/lat with self._to_lonlat ->
        #   compare against the 4 bbox edges (inclusive).
        """
        raise NotImplementedError("TODO(you): bbox_mask")

    def __repr__(self) -> str:  # claude: printing
        return (f"Grid(EPSG:{self.epsg}, {self.ny}x{self.nx} cells @ {self.res_m:g} m, "
                f"{self.ny * self.nx * self.cell_area_km2:,.0f} km2)")
