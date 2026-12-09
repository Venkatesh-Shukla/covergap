"""Interactive Folium map (Stage 7): coverage, gaps, model disagreement and sites.

Rasters on the UTM grid are resampled to lon/lat and drawn as image overlays. The map is
locked to the study area (min zoom, max bounds), so no borders outside it are shown, and
nothing is drawn from boundary datasets (CLAUDE.md section 8).
"""

from __future__ import annotations

import numpy as np

RSRP_BINS = [(-80.0, "#0e3d7e", "excellent (>= -80 dBm)"), (-90.0, "#2370cd", "good (-90 to -80)"),
             (-100.0, "#84b9f3", "fair (-100 to -90)")]


def power_to_color(dbm, threshold_dbm: float = -100.0) -> np.ndarray:
    """RSRP -> RGBA uint8 in 4 bins: excellent / good / fair / none (transparent below threshold)."""
    dbm = np.asarray(dbm, dtype=np.float64)
    out = np.zeros(dbm.shape + (4,), dtype=np.uint8)
    lower = [b for b, _, _ in RSRP_BINS[:-1]] + [threshold_dbm]
    upper = [np.inf] + lower[:-1]
    for lo, hi, (_, color, _) in zip(lower, upper, RSRP_BINS, strict=True):
        sel = (dbm >= lo) & (dbm < hi)
        out[sel] = [int(color[1:3], 16), int(color[3:5], 16), int(color[5:7], 16), 190]
    return out


def to_lonlat_raster(arr: np.ndarray, grid, bbox, res_deg: float = 0.002, nearest: bool = True):
    """Resample a grid raster onto a regular lon/lat raster covering bbox (north-up)."""
    from rasterio.transform import from_origin
    from rasterio.warp import Resampling, reproject

    lon0, lat0, lon1, lat1 = bbox
    w, h = int(np.ceil((lon1 - lon0) / res_deg)), int(np.ceil((lat1 - lat0) / res_deg))
    dst = np.full((h, w), np.nan, dtype=np.float64)
    reproject(np.asarray(arr, dtype=np.float64), dst, src_transform=grid.affine, src_crs=grid.crs,
              dst_transform=from_origin(lon0, lat1, res_deg, res_deg), dst_crs="EPSG:4326",
              src_nodata=np.nan, dst_nodata=np.nan,
              resampling=Resampling.nearest if nearest else Resampling.bilinear)
    return dst, [[lat1 - h * res_deg, lon0], [lat1, lon0 + w * res_deg]]


def _rgba(mask, color, alpha=170):
    out = np.zeros(mask.shape + (4,), dtype=np.uint8)
    out[mask] = [int(color[1:3], 16), int(color[3:5], 16), int(color[5:7], 16), alpha]
    return out


def coverage_map(sc, picks_df=None, title: str = ""):  # claude: Folium UI
    """folium.Map with toggleable layers for one Scenario."""
    import folium

    cfg, grid = sc.cfg, sc.grid
    thr = cfg.radio.threshold_dbm
    bbox = cfg.region.bbox
    lon0, lat0, lon1, lat1 = bbox
    m = folium.Map(location=[(lat0 + lat1) / 2, (lon0 + lon1) / 2], zoom_start=10, min_zoom=9,
                   max_bounds=True, min_lat=lat0 - 0.1, max_lat=lat1 + 0.1, min_lon=lon0 - 0.1,
                   max_lon=lon1 + 0.1, tiles="OpenStreetMap", control_scale=True)
    m.fit_bounds([[lat0, lon0], [lat1, lon1]])

    best = {k: sc.existing_best_dbm(k) for k in ("terrain", "hata")}
    for name, show in (("terrain", True), ("hata", False)):
        r, b = to_lonlat_raster(best[name], grid, bbox)
        folium.raster_layers.ImageOverlay(power_to_color(r, thr), bounds=b, mercator_project=True,
                                          name=f"RSRP, existing sites ({name} model)", show=show).add_to(m)
    cov_t, cov_h = best["terrain"] >= thr, best["hata"] >= thr
    unc = (~cov_t) & (sc.pop > 0.5) & sc.study_mask
    r, b = to_lonlat_raster(unc.astype(float), grid, bbox)
    folium.raster_layers.ImageOverlay(_rgba(r > 0.5, "#f47230", 200), bounds=b, mercator_project=True,
                                      name="people without usable signal (terrain)", show=True).add_to(m)
    r, b = to_lonlat_raster((cov_h & ~cov_t & sc.study_mask).astype(float), grid, bbox)
    folium.raster_layers.ImageOverlay(_rgba(r > 0.5, "#ec4647", 170), bounds=b, mercator_project=True,
                                      name="Hata says covered, terrain says not", show=False).add_to(m)
    folium.Rectangle([[lat0, lon0], [lat1, lon1]], color="#191919", weight=1.5, fill=False, dash_array="6",
                     tooltip="study area").add_to(m)

    fg = folium.FeatureGroup(name="existing sites", show=True)
    for s in sc.layers.sites.itertuples():
        if lon0 <= s.lon <= lon1 and lat0 <= s.lat <= lat1:
            folium.RegularPolygonMarker([s.lat, s.lon], number_of_sides=3, radius=6, color="#191919",
                                        fill=True, fill_color="#191919", fill_opacity=0.9,
                                        tooltip=f"existing site {s.site_id} ({s.source})").add_to(fg)
    fg.add_to(m)
    if picks_df is not None and len(picks_df):
        fg = folium.FeatureGroup(name="proposed sites (greedy)", show=True)
        for p in picks_df.itertuples():
            folium.CircleMarker([p.lat, p.lon], radius=9, color="white", weight=2, fill=True,
                                fill_color="#257de0", fill_opacity=1.0,
                                tooltip=(f"#{p.rank}: +{p.new_people:,.0f} people "
                                         f"(total {p.cum_people:,.0f}), {p.elev_m:.0f} m")).add_to(fg)
            folium.Marker([p.lat, p.lon], icon=folium.DivIcon(
                html=f'<div style="font:bold 10px sans-serif;color:white;margin:-7px 0 0 -4px">{p.rank}</div>'
            )).add_to(fg)
        fg.add_to(m)

    legend = "".join(f'<div><span style="background:{c};width:12px;height:12px;display:inline-block;'
                     f'margin-right:6px"></span>{t}</div>' for _, c, t in RSRP_BINS)
    legend += ('<div><span style="background:#f47230;width:12px;height:12px;display:inline-block;'
               'margin-right:6px"></span>people without usable signal</div>')
    m.get_root().html.add_child(folium.Element(
        f'<div style="position:fixed;bottom:24px;left:12px;z-index:9999;background:white;padding:8px 10px;'
        f'font:12px sans-serif;border:1px solid #ccc;border-radius:4px"><b>{title}</b>{legend}'
        f'<div style="color:#666;margin-top:4px">RSRP threshold {thr:g} dBm. Predictions, not measurements.'
        f'</div></div>'))
    folium.LayerControl(collapsed=False).add_to(m)
    return m
