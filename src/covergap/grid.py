"""Grid: a lon/lat bbox turned into square UTM cells.

Convention (same as a north-up raster):
    row i = 0 is the NORTH edge, i grows southwards
    col j = 0 is the WEST edge,  j grows eastwards
    arrays have shape (ny, nx)
    cell (i, j) spans x in [x_min + j*res, x_min + (j+1)*res],
                      y in [y_max - (i+1)*res, y_max - i*res]
"""

from __future__ import annotations

import numpy as np
from pyproj import Transformer

from covergap.config import BBox, Config
from covergap.region import region_epsg


class Grid:
    """Regular UTM grid covering a lon/lat bbox."""

    def __init__(self, bbox: BBox, resolution_m: float, epsg: int | None = None) -> None:
        """Project the bbox to UTM, snap it outward to the resolution and size the grid.

        All four corners are projected, because a lon/lat rectangle is a slightly rotated
        quadrilateral in UTM; the grid takes the min/max of their x and y, then snaps
        outward so cell edges sit on whole multiples of the resolution.

        Args:
            bbox: (lon_min, lat_min, lon_max, lat_max) in degrees.
            resolution_m: cell size in metres (200 by default).
            epsg: UTM EPSG code; None -> region_epsg(bbox) (zone of the bbox centre).

        Sets bbox, res_m, epsg, x_min/x_max/y_min/y_max (snapped metres), nx, ny (ints),
        and the transformers _to_utm (lon/lat -> x/y) and _to_lonlat (x/y -> lon/lat),
        both with always_xy=True so coordinates are always (lon, lat) / (x, y).
        Shimla at 200 m: EPSG 32643, x_min 675800, y_max 3476800, nx 317, ny 312.
        """
        self.bbox = bbox
        self.res_m = float(resolution_m)
        self.epsg = epsg if epsg is not None else region_epsg(bbox)

        self._to_utm = Transformer.from_crs(4326, self.epsg, always_xy=True)
        self._to_lonlat = Transformer.from_crs(self.epsg, 4326, always_xy=True)

        lon_min, lat_min, lon_max, lat_max = bbox
        corners = [
            (lon_min, lat_min),
            (lon_min, lat_max),
            (lon_max, lat_min),
            (lon_max, lat_max),
        ]
        xs, ys = zip(*(self._to_utm.transform(lon, lat) for lon, lat in corners), strict=True)

        self.x_min = float(np.floor(min(xs) / self.res_m) * self.res_m)
        self.x_max = float(np.ceil(max(xs) / self.res_m) * self.res_m)
        self.y_min = float(np.floor(min(ys) / self.res_m) * self.res_m)
        self.y_max = float(np.ceil(max(ys) / self.res_m) * self.res_m)

        self.nx = int(round((self.x_max - self.x_min) / self.res_m))
        self.ny = int(round((self.y_max - self.y_min) / self.res_m))

    def cell_centers(self) -> tuple[np.ndarray, np.ndarray]:
        """UTM coordinates of every cell centre.

        Returns:
            X, Y: float64 arrays of shape (ny, nx), metres. X grows along axis 1 (east),
            Y decreases along axis 0 (south). X[0, 0] = x_min + res/2, Y[0, 0] = y_max - res/2.
        """
        x = self.x_min + (np.arange(self.nx) + 0.5) * self.res_m
        y = self.y_max - (np.arange(self.ny) + 0.5) * self.res_m
        X, Y = np.meshgrid(x, y)
        return X, Y

    def to_index(self, lon, lat) -> tuple[np.ndarray, np.ndarray]:
        """Cell (i, j) that contains each lon/lat point. Vectorised.

        Projects to UTM, then j = floor((x - x_min) / res), i = floor((y_max - y) / res).
        np.floor (not int()) keeps points just outside the west/north edge at -1.

        Args:
            lon, lat: scalars or arrays of the same shape, degrees.

        Returns:
            (i, j) int64 arrays (0-d for scalar input). Points outside the grid give
            indices outside [0, ny) x [0, nx); check them with in_bounds().
        """
        x, y = self._to_utm.transform(lon, lat)
        j = np.floor((x - self.x_min) / self.res_m).astype(np.int64)
        i = np.floor((self.y_max - y) / self.res_m).astype(np.int64)
        return i, j

    def to_lonlat(self, i, j) -> tuple[np.ndarray, np.ndarray]:
        """lon/lat of the CENTRE of cell (i, j). Vectorised.

        The inverse of to_index up to half a cell: to_lonlat(*to_index(lon, lat)) lies
        within res/2 of (lon, lat) in both x and y.
        """
        x = self.x_min + (j + 0.5) * self.res_m
        y = self.y_max - (i + 0.5) * self.res_m
        return self._to_lonlat.transform(x, y)

    @classmethod
    def from_config(cls, cfg: Config, resolution_m: float | None = None) -> Grid:
        """Grid for cfg.region.bbox, with the EPSG from region_epsg(bbox, cfg.region.crs).

        resolution_m overrides cfg.grid.resolution_m when given (e.g. 100 m for the final map).
        """
        res = resolution_m if resolution_m is not None else cfg.grid.resolution_m
        return cls(cfg.region.bbox, res, region_epsg(cfg.region.bbox, cfg.region.crs))

    @property
    def shape(self) -> tuple[int, int]:
        """(ny, nx): the shape of every raster on this grid."""
        return (self.ny, self.nx)

    @property
    def cell_area_km2(self) -> float:
        """Area of one cell in km2 (0.04 at 200 m)."""
        return (self.res_m / 1000) ** 2

    @property
    def crs(self) -> str:
        """CRS string for rasterio/pyproj, e.g. "EPSG:32643"."""
        return f"EPSG:{self.epsg}"

    @property
    def affine(self):
        """rasterio Affine transform of the grid, used by reproject() in Stage 1.

        The origin is the north-west corner (x_min, y_max), since row 0 is north:
        affine @ (0, 0) == (x_min, y_max) and affine @ (nx, ny) == (x_max, y_min),
        where rasterio's Affine takes (col, row), i.e. (j, i).
        """
        import rasterio.transform
        return rasterio.transform.from_origin(self.x_min, self.y_max, self.res_m, self.res_m)

    def in_bounds(self, i, j) -> np.ndarray:
        """Boolean array, True where 0 <= i < ny and 0 <= j < nx. Vectorised."""
        i = np.asarray(i)
        j = np.asarray(j)
        return (0 <= i) & (i < self.ny) & (0 <= j) & (j < self.nx)

    def xy_to_index(self, x, y) -> tuple[np.ndarray, np.ndarray]:
        """Cell (i, j) that contains each UTM point (metres, no projection). Vectorised.

        Same floor formulas as to_index: xy_to_index(x_min + 250, y_max - 450) -> (2, 1)
        at 200 m.
        """
        x = np.asarray(x)
        y = np.asarray(y)
        j = np.floor((x - self.x_min) / self.res_m).astype(np.int64)
        i = np.floor((self.y_max - y) / self.res_m).astype(np.int64)
        return i, j

    # -----------------------------------------------------------------------
    # TODO(you) #8  (last open TODO of Stage 0)
    # -----------------------------------------------------------------------
    def bbox_mask(self, bbox: BBox) -> np.ndarray:
        """Boolean (ny, nx) mask of cells whose CENTRE lies inside a lon/lat bbox.

        Use it to report results only inside the original (unbuffered) bbox
        (edge-effect guardrail, CLAUDE.md 8).

        # TODO(you): cell_centers() -> back to lon/lat with self._to_lonlat ->
        #   compare against the 4 bbox edges (inclusive).
        """
        raise NotImplementedError("TODO(you): bbox_mask")

    def __repr__(self) -> str:
        return (f"Grid(EPSG:{self.epsg}, {self.ny}x{self.nx} cells @ {self.res_m:g} m, "
                f"{self.ny * self.nx * self.cell_area_km2:,.0f} km2)")
