"""Tower sites: OpenCelliD cells -> clustered sites, or a synthetic fallback.

Stage 1. `# claude:` = file I/O; TODO(you) = filtering, clustering, synthetic placement.

OpenCelliD lists CELLS (one antenna sector of one operator), with positions ESTIMATED
from phone reports. One physical mast carries several cells (3 sectors x operators),
so cells within ~300 m are merged into one SITE. All operators are pooled
("covered by any operator", CLAUDE.md caveats).

Every function returns sites in the same table format, SITE_COLUMNS.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from covergap.config import BBox, TowersCfg
from covergap.grid import Grid

OPENCELLID_COLUMNS = ["radio", "mcc", "net", "area", "cell", "unit", "lon", "lat", "range",
                      "samples", "changeable", "created", "updated", "averageSignal"]
SITE_COLUMNS = ["site_id", "lon", "lat", "x_m", "y_m", "n_cells", "source"]
# other spellings seen in OpenCelliD mirrors (e.g. the Kaggle India copy: long, mnc, sample)
HEADER_ALIASES = {"long": "lon", "lng": "lon", "longitude": "lon", "latitude": "lat",
                  "mnc": "net", "sample": "samples"}


# ---------------------------------------------------------------------------
# claude: file I/O
# ---------------------------------------------------------------------------
def opencellid_files(towers_dir: Path, mcc: tuple[int, ...]) -> list[Path]:
    """Existing <mcc>.csv(.gz) files, e.g. 404.csv.gz and 405.csv.gz."""
    out = []
    for m in mcc:
        for ext in (".csv.gz", ".csv"):
            p = Path(towers_dir) / f"{m}{ext}"
            if p.exists():
                out.append(p)
                break
    return out


def read_opencellid(paths: list[Path]) -> pd.DataFrame:
    """Read OpenCelliD CSVs (with or without a header row) into one DataFrame."""
    frames = []
    for p in paths:
        first = pd.read_csv(p, nrows=1, header=None)
        has_header = str(first.iloc[0, 0]).strip().lower() == "radio"
        df = pd.read_csv(p, header=0 if has_header else None,
                         names=None if has_header else OPENCELLID_COLUMNS)
        df = df.rename(columns=lambda c: HEADER_ALIASES.get(str(c).strip().lower(), str(c).strip().lower()))
        frames.append(df[["radio", "mcc", "net", "lon", "lat", "samples"]])
    return pd.concat(frames, ignore_index=True)


def save_sites(sites: pd.DataFrame, path: Path) -> None:
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    sites[SITE_COLUMNS].to_csv(path, index=False, float_format="%.6f")


def load_sites(path: Path) -> pd.DataFrame:
    return pd.read_csv(path)


# ---------------------------------------------------------------------------
# TODO(you) #T1  (~10 min)
# ---------------------------------------------------------------------------
def filter_cells(df: pd.DataFrame, bbox: BBox, radio: str = "LTE") -> pd.DataFrame:
    """Keep cells of one radio type whose position lies inside a lon/lat bbox.

    Pass the BUFFERED bbox: towers just outside the study area serve cells inside it.

    # TODO(you): boolean mask: df.radio == radio AND lon_min <= lon <= lon_max AND
    #   lat_min <= lat <= lat_max. Return df[mask].reset_index(drop=True).
    # Worked example (test): 5 cells, 1 is GSM and 1 is outside -> 3 rows left.
    """
    lon_min, lat_min, lon_max, lat_max = bbox
    mask = ((df["radio"] == radio) & df["lon"].between(lon_min, lon_max)
            & df["lat"].between(lat_min, lat_max))
    return df[mask].reset_index(drop=True)


# ---------------------------------------------------------------------------
# TODO(you) #T2  (~25 min)  the one real algorithm of this stage
# ---------------------------------------------------------------------------
def cluster_sites(x_m: np.ndarray, y_m: np.ndarray, radius_m: float) -> np.ndarray:
    """Group points so that any two points closer than `radius_m` share a label.

    This is single-linkage clustering: the groups are the connected components of the
    graph "i -- j if dist(i, j) <= radius_m", so chains link up (A-B and B-C close ->
    A, B, C together even if A-C is far).

    Args:
        x_m, y_m: UTM coordinates, shape (n,).
    Returns:
        int64 labels of shape (n,), numbered 0..k-1 in order of first appearance.

    # TODO(you):
    #   1. pairs = scipy.spatial.cKDTree(np.c_[x_m, y_m]).query_pairs(radius_m)
    #      -> a set of (i, j) with i < j, the edges of the graph. Fast: O(n log n).
    #   2. Union-find over n items:
    #        parent = list(range(n))
    #        find(a): follow parent until parent[a] == a  (path halving:
    #                 parent[a] = parent[parent[a]] while walking, keeps trees flat)
    #        union(a, b): parent[find(a)] = find(b)
    #      union every pair.
    #   3. roots = [find(i) for i in range(n)]; relabel roots to 0, 1, 2, ... in order of
    #      first appearance (a dict root -> next number).
    #   n == 0 -> return an empty int64 array.
    # Worked example (test): points on a line at x = 0, 100, 250, 1000 m, radius 300
    #   -> [0, 0, 0, 1]
    #   chain: x = 0, 250, 500, 750 -> [0, 0, 0, 0] (0 and 750 are far apart but chained)
    """
    from scipy.spatial import cKDTree

    n = len(x_m)
    if n == 0:
        return np.empty(0, dtype=np.int64)
    pairs = cKDTree(np.c_[x_m, y_m]).query_pairs(radius_m, output_type="ndarray")
    parent = np.arange(n)

    def find(a: int) -> int:
        while parent[a] != a:
            parent[a] = parent[parent[a]]   # path halving
            a = parent[a]
        return a

    for a, b in pairs:
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[ra] = rb
    relabel: dict[int, int] = {}
    out = np.empty(n, dtype=np.int64)
    for k in range(n):
        out[k] = relabel.setdefault(find(k), len(relabel))
    return out


# ---------------------------------------------------------------------------
# TODO(you) #T3  (~5 min)
# ---------------------------------------------------------------------------
def sites_from_clusters(cells: pd.DataFrame, labels: np.ndarray, grid: Grid) -> pd.DataFrame:
    """One row per cluster: the mean position of its cells.

    Args:
        cells: DataFrame with x_m, y_m columns (UTM).
        labels: cluster_sites() output, one label per row of `cells`.
    Returns:
        DataFrame with SITE_COLUMNS: site_id = label, x_m / y_m = mean of the cluster,
        lon / lat = that mean converted back with grid._to_lonlat, n_cells = cluster size,
        source = "opencellid".

    # TODO(you): cells.assign(label=labels).groupby("label") -> agg mean x_m, mean y_m,
    #   count -> then add lon/lat, source, rename. Average in UTM metres, not degrees.
    # Worked example (test): cells at (0, 0) and (100, 0) with label 0 -> one site
    #   at x_m = 50, n_cells = 2.
    """
    g = (cells.assign(label=labels).groupby("label", sort=True)
         .agg(x_m=("x_m", "mean"), y_m=("y_m", "mean"), n_cells=("x_m", "size"))
         .reset_index())
    lon, lat = grid._to_lonlat.transform(g.x_m.to_numpy(), g.y_m.to_numpy())
    out = pd.DataFrame({"site_id": g.label.astype(np.int64), "lon": lon, "lat": lat,
                        "x_m": g.x_m, "y_m": g.y_m, "n_cells": g.n_cells.astype(np.int64),
                        "source": "opencellid"})
    return out[SITE_COLUMNS]


# ---------------------------------------------------------------------------
# TODO(you) #T4  (~15 min)
# ---------------------------------------------------------------------------
def synthetic_sites(grid: Grid, pop: np.ndarray, n: int, min_spacing_km: float,
                    seed: int) -> pd.DataFrame:
    """Plausible stand-in towers when OpenCelliD is missing: operators build where people are.

    Args:
        grid: the (buffered) grid; pop: people per cell, shape grid.shape.
        n: number of sites wanted; min_spacing_km: no two sites closer than this.
        seed: random seed (fixed seeds: CLAUDE.md section 8).
    Returns:
        DataFrame with SITE_COLUMNS, source = "synthetic", at most n rows (fewer only if
        the spacing rule makes n impossible), site_id 0..len-1.

    # TODO(you):
    #   rng = np.random.default_rng(seed)
    #   p = pop.ravel() / pop.sum()   (cells with 0 people can never be picked)
    #   order = rng.choice(pop.size, size=min(pop.size, number of cells with pop > 0),
    #                      replace=False, p=p)    -> candidate cells, popular ones first
    #   walk `order`: cell k -> (i, j) = np.unravel_index(k, grid.shape) -> centre x, y
    #     accept it if it is >= min_spacing_km * 1000 m from every accepted site;
    #     stop at n accepted.
    #   then build the DataFrame (lon/lat via grid._to_lonlat, n_cells = 1).
    # Same seed -> same sites (the test checks it).
    """
    rng = np.random.default_rng(seed)
    flat = np.asarray(pop, dtype=np.float64).ravel()
    flat = np.where(flat > 0, flat, 0.0)
    n_pos = int((flat > 0).sum())
    if n_pos == 0 or n <= 0:
        return pd.DataFrame(columns=SITE_COLUMNS)
    order = rng.choice(flat.size, size=n_pos, replace=False, p=flat / flat.sum())
    X, Y = grid.cell_centers()
    xs, ys = X.ravel()[order], Y.ravel()[order]
    min_d2 = (min_spacing_km * 1000.0) ** 2
    ax: list[float] = []
    ay: list[float] = []
    for x, y in zip(xs, ys, strict=True):
        if ax:
            d2 = (np.asarray(ax) - x) ** 2 + (np.asarray(ay) - y) ** 2
            if d2.min() < min_d2:
                continue
        ax.append(float(x))
        ay.append(float(y))
        if len(ax) == n:
            break
    lon, lat = grid._to_lonlat.transform(np.asarray(ax), np.asarray(ay))
    return pd.DataFrame({"site_id": np.arange(len(ax), dtype=np.int64), "lon": lon, "lat": lat,
                         "x_m": ax, "y_m": ay, "n_cells": np.ones(len(ax), dtype=np.int64),
                         "source": "synthetic"})[SITE_COLUMNS]


# ---------------------------------------------------------------------------
# claude: glue
# ---------------------------------------------------------------------------
def build_sites(grid: Grid, pop: np.ndarray, towers_dir: Path, cfg: TowersCfg,
                seed: int) -> pd.DataFrame:
    """OpenCelliD sites if the files exist, else synthetic ones. Prints which."""
    files = opencellid_files(towers_dir, cfg.mcc)
    if files:
        lon, lat = grid._to_lonlat.transform(
            [grid.x_min, grid.x_min, grid.x_max, grid.x_max],
            [grid.y_min, grid.y_max, grid.y_min, grid.y_max])
        cells = filter_cells(read_opencellid(files), (min(lon), min(lat), max(lon), max(lat)),
                             cfg.radio)
        x, y = grid._to_utm.transform(cells.lon.to_numpy(), cells.lat.to_numpy())
        cells = cells.assign(x_m=x, y_m=y)
        # keep only cells inside the UTM grid itself
        i, j = grid.xy_to_index(x, y)
        cells = cells[grid.in_bounds(i, j)].reset_index(drop=True)
        labels = cluster_sites(cells.x_m.to_numpy(), cells.y_m.to_numpy(), cfg.cluster_radius_m)
        sites = sites_from_clusters(cells, labels, grid)
        print(f"  towers: OpenCelliD {len(cells)} {cfg.radio} cells -> {len(sites)} sites")
    else:
        sites = synthetic_sites(grid, pop, cfg.n_synthetic, cfg.synthetic_min_spacing_km, seed)
        print(f"  towers: no OpenCelliD files in {towers_dir} -> {len(sites)} SYNTHETIC sites")
    return sites
