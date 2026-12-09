"""Static figures for the report.  # claude: plotting only

Maps show only the study area (cropped to the study box), in km from its south-west
corner; no administrative or international borders are drawn (CLAUDE.md section 8).
Colours: fixed categorical order (blue, orange, aqua, yellow, magenta); one-hue
sequential ramps for magnitudes.
"""

from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
from matplotlib.colors import LightSource, ListedColormap  # noqa: E402

BLUE, ORANGE, AQUA, YELLOW, MAGENTA = "#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac"
GRAY, TEXT, TEXT2 = "#d9d9d9", "#191919", "#666666"
STRATEGY_COLORS = {"greedy": BLUE, "random": ORANGE, "kmeans": AQUA, "highest": YELLOW, "ilp": MAGENTA}
BLUES = ListedColormap(["#cce3fd", "#9dc8f7", "#6aabf1", "#338ced", "#2370cd", "#1757ac", "#0e3d7e"])

plt.rcParams.update({
    "font.size": 9, "axes.edgecolor": "#bbbbbb", "axes.labelcolor": TEXT2, "xtick.color": TEXT2,
    "ytick.color": TEXT2, "axes.spines.top": False, "axes.spines.right": False,
    "axes.titlesize": 10, "axes.titlecolor": TEXT, "legend.frameon": False,
})


def crop(grid, mask):
    """Row/col slices of the study box and its extent in km (x0, x1, y0, y1)."""
    rows, cols = np.where(mask)
    rs, cs = slice(rows.min(), rows.max() + 1), slice(cols.min(), cols.max() + 1)
    km = grid.res_m / 1000
    return rs, cs, [0, (cs.stop - cs.start) * km, 0, (rs.stop - rs.start) * km]


def to_km(grid, mask, x_m, y_m):
    rs, cs, _ = crop(grid, mask)
    x0 = grid.x_min + cs.start * grid.res_m
    y0 = grid.y_max - rs.stop * grid.res_m
    return (np.asarray(x_m) - x0) / 1000, (np.asarray(y_m) - y0) / 1000


def hillshade(dem, grid):
    return LightSource(azdeg=315, altdeg=45).hillshade(dem, vert_exag=1.5, dx=grid.res_m, dy=grid.res_m)


def _base(ax, dem, grid, mask):
    rs, cs, ext = crop(grid, mask)
    ax.imshow(hillshade(dem, grid)[rs, cs], cmap="gray", extent=ext, vmin=0, vmax=1, alpha=0.55)
    ax.set_xlabel("km east")
    ax.set_ylabel("km north")
    return rs, cs, ext


def _save(fig, path: Path):
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=150, bbox_inches="tight")
    plt.close(fig)


def rsrp_pair(path, grid, mask, dem, maps: dict, sites, threshold_dbm: float, title: str):
    """Side-by-side RSRP maps (one per model); cells below threshold left transparent."""
    fig, axes = plt.subplots(1, len(maps), figsize=(6.2 * len(maps), 5.6), constrained_layout=True)
    for ax, (name, best) in zip(np.atleast_1d(axes), maps.items(), strict=True):
        rs, cs, ext = _base(ax, dem, grid, mask)
        b = best[rs, cs].astype(float)
        im = ax.imshow(np.where(b >= threshold_dbm, b, np.nan), cmap=BLUES, extent=ext,
                       vmin=threshold_dbm, vmax=threshold_dbm + 40, alpha=0.85)
        sx, sy = to_km(grid, mask, sites.x_m, sites.y_m)
        inb = (sx >= ext[0]) & (sx <= ext[1]) & (sy >= ext[2]) & (sy <= ext[3])
        ax.scatter(sx[inb], sy[inb], s=22, marker="^", c=TEXT, edgecolor="white", linewidth=0.6,
                   label="existing sites")
        ax.set_title(name)
        ax.legend(loc="lower right", fontsize=8)
    fig.colorbar(im, ax=axes, shrink=0.8, label=f"RSRP (dBm); blank = below {threshold_dbm:g} dBm")
    fig.suptitle(title, color=TEXT)
    _save(fig, path)


def gap_map(path, grid, mask, dem, pop, covered, sites, picks_xy=None, title=""):
    """Uncovered people (sequential) over hillshade; covered cells in light blue."""
    from matplotlib.colors import LogNorm

    fig, ax = plt.subplots(figsize=(7.2, 6.2), constrained_layout=True)
    rs, cs, ext = _base(ax, dem, grid, mask)
    cov = covered[rs, cs]
    ax.imshow(np.where(cov, 1.0, np.nan), cmap=ListedColormap(["#9dc8f7"]), extent=ext, alpha=0.55)
    p = pop[rs, cs]
    unc = np.where(~cov & (p > 0.5), p, np.nan)
    im = ax.imshow(unc, cmap=ListedColormap(["#fbd3bd", "#f8a77c", "#f47230", "#c4521b", "#8a3610"]),
                   extent=ext, norm=LogNorm(vmin=0.5, vmax=max(np.nanmax(unc), 1.0)))
    fig.colorbar(im, ax=ax, shrink=0.8, label="people without usable signal per 200 m cell (log)")
    sx, sy = to_km(grid, mask, sites.x_m, sites.y_m)
    inb = (sx >= ext[0]) & (sx <= ext[1]) & (sy >= ext[2]) & (sy <= ext[3])
    ax.scatter(sx[inb], sy[inb], s=24, marker="^", c=TEXT, edgecolor="white", linewidth=0.6,
               label="existing sites")
    if picks_xy is not None and len(picks_xy):
        px, py = to_km(grid, mask, picks_xy[:, 0], picks_xy[:, 1])
        ax.scatter(px, py, s=70, marker="*", c=BLUE, edgecolor="white", linewidth=0.8,
                   label="proposed sites (greedy)", zorder=5)
        for n, (a, b) in enumerate(zip(px, py, strict=True), 1):
            ax.annotate(str(n), (a, b), xytext=(4, 4), textcoords="offset points", fontsize=7, color=TEXT)
    ax.legend(loc="lower right", fontsize=8)
    ax.set_title(title)
    _save(fig, path)


def disagreement_map(path, grid, mask, dem, cov_a, cov_b, pop, labels=("Hata", "terrain"), title=""):
    """Cells covered by both / only A / only B, inside the study box."""
    fig, ax = plt.subplots(figsize=(7.2, 6.2), constrained_layout=True)
    rs, cs, ext = _base(ax, dem, grid, mask)
    a, b = cov_a[rs, cs], cov_b[rs, cs]
    cat = np.full(a.shape, np.nan)
    cat[a & b] = 0
    cat[a & ~b] = 1
    cat[~a & b] = 2
    ax.imshow(cat, cmap=ListedColormap(["#bdbdbd", ORANGE, BLUE]), vmin=-0.5, vmax=2.5, extent=ext,
              alpha=0.8, interpolation="nearest")
    from matplotlib.patches import Patch

    p = pop[rs, cs]
    lab = [("#bdbdbd", f"both models: {p[a & b].sum():,.0f} people"),
           (ORANGE, f"only {labels[0]} (overstated): {p[a & ~b].sum():,.0f} people"),
           (BLUE, f"only {labels[1]}: {p[~a & b].sum():,.0f} people")]
    ax.legend(handles=[Patch(color=c, label=t) for c, t in lab], loc="lower right", fontsize=8)
    ax.set_title(title)
    _save(fig, path)


def strategy_curves(path, k, curves: dict, bands: dict | None = None, title="", ylabel=""):
    """People newly covered vs k, one line per strategy (direct-labelled at the line end)."""
    fig, ax = plt.subplots(figsize=(7.5, 4.6), constrained_layout=True)
    for name, y in curves.items():
        c = STRATEGY_COLORS.get(name, TEXT)
        if bands and name in bands:
            lo, hi = bands[name]
            ax.fill_between(k, lo, hi, color=c, alpha=0.15, linewidth=0)
        ax.plot(k, y, color=c, lw=2, marker="o", ms=4, label=name)
        ax.annotate(name, (k[-1], y[-1]), xytext=(6, 0), textcoords="offset points", va="center",
                    fontsize=8, color=TEXT)
    ax.set_xticks(k[(k % 2 == 0) | (k == 1)])
    ax.set_xlabel("number of new towers k")
    ax.set_ylabel(ylabel)
    ax.grid(axis="y", color="#eeeeee")
    ax.yaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(lambda v, _: f"{v / 1000:,.0f}k"))
    ax.legend(loc="lower right", fontsize=8)
    ax.set_title(title)
    _save(fig, path)


def bars(path, labels, values, colors, title="", ylabel="", fmt="{:.1f}%"):
    fig, ax = plt.subplots(figsize=(7.5, 4.4), constrained_layout=True)
    x = np.arange(len(labels))
    ax.bar(x, values, color=colors, width=0.62, edgecolor="white", linewidth=2)
    for xi, v in zip(x, values, strict=True):
        ax.annotate(fmt.format(v), (xi, v), xytext=(0, 3), textcoords="offset points", ha="center",
                    fontsize=8, color=TEXT)
    ax.set_xticks(x, labels, fontsize=8)
    ax.set_ylabel(ylabel)
    ax.grid(axis="y", color="#eeeeee")
    ax.set_axisbelow(True)
    ax.set_title(title)
    _save(fig, path)


def speedup(path, labels, seconds, title=""):
    fig, ax = plt.subplots(figsize=(7.5, 4.4), constrained_layout=True)
    x = np.arange(len(labels))
    sp = seconds[0] / np.asarray(seconds)
    ax.bar(x, sp, color=BLUE, width=0.62, edgecolor="white", linewidth=2)
    for xi, s, t in zip(x, sp, seconds, strict=True):
        ax.annotate(f"{s:,.0f}x\n{t * 1000:,.1f} ms", (xi, s), xytext=(0, 3), textcoords="offset points",
                    ha="center", fontsize=7, color=TEXT)
    ax.set_yscale("log")
    ax.set_xticks(x, labels, fontsize=8)
    ax.set_ylabel("speedup over pure Python (log)")
    ax.set_title(title)
    _save(fig, path)
