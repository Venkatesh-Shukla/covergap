# CoverGap

CoverGap is an open-data simulator that, for any Indian district, predicts 4G downlink coverage
with a terrain-aware propagation model. It overlays population to find who has no usable
signal, and picks new tower sites that cover the most uncovered people.

**Headline result (Shimla hills, real OpenCelliD network + 15 new towers).** Terrain-blind
Hata planning claims ~100% coverage. The terrain model gives 79.0% for those same towers.
Placing the 15 towers with the terrain model reaches 93.5% (+14.5 pp).

In Solan (lower hills) the gain is +5.6 pp; in the Kurukshetra plains only +0.4 pp. Terrain matters where
there is terrain. Full write-up: [reports/report.md](reports/report.md).

**Live demo:** _link goes here after deploying (see "Deploy the website" below)_. Pick a prepared
district or build any of India's 735 districts in about a minute, straight from satellite data.

**Highlights**
- Terrain-aware radio model: free-space loss + knife-edge diffraction over the highest ridge on a
  Copernicus 30 m elevation profile (Earth curvature included) + a plane-earth floor + clutter,
  compared against the distance-only Okumura-Hata baseline.
- Greedy max-coverage (CELF) site placement, within 1% of the exact ILP optimum (HiGHS).
- Numba-parallel path-loss kernel, ~700x faster than pure Python: a whole district runs in ~2 s.
- Works for any district: UTM zone picked automatically, elevation read live from the AWS COGs,
  population from WorldPop, district outlines from geoBoundaries. Open data only.

## Quick start (Windows, Python 3.14)

```
python -m venv .venv
.venv/Scripts/python -m pip install -r requirements.txt
.venv/Scripts/python -m pip install -e .
.venv/Scripts/python scripts/s00_download_data.py --download boundaries dem pop100m ookla --ookla-quarter 2025-Q3
.venv/Scripts/python scripts/s01_build_layers.py
.venv/Scripts/python scripts/s02_existing_coverage.py
.venv/Scripts/python scripts/s03_place_towers.py
.venv/Scripts/python scripts/s04_run_experiments.py
.venv/Scripts/python scripts/s05_make_map.py
.venv/Scripts/python -m streamlit run app/streamlit_app.py
.venv/Scripts/python -m pytest -q
```

Any district: add `--district "Kurukshetra"` to s00 (with `--download dem`) and to every
later script.

## What each step does

| Script | Output |
|---|---|
| `s01_build_layers.py` | DEM, population and towers on a UTM grid (study bbox + 15 km), in `data/processed/<region>/` |
| `s02_existing_coverage.py` | RSRP, gap and disagreement maps for the existing sites, Hata vs terrain |
| `s03_place_towers.py` | greedy (CELF) sites, `proposed_sites_<model>.csv` |
| `s04_run_experiments.py` | Exp 1-6, `reports/results.csv`, `reports/figures/<region>/` |
| `s05_make_map.py` | interactive map, `reports/coverage_map_<region>.html` |

## Models

- **Terrain-blind baseline:** Okumura-Hata, rural class (COST-231 at 1500-2000 MHz), with
  inputs clamped to its validity ranges.
- **Terrain-aware:** PL = max(FSPL + J(v_max), plane-earth) + clutter. J is the ITU-R P.526
  knife-edge loss of the dominant obstacle on a 100 m DEM profile with Earth bulge (k = 4/3).
  The plane-earth term uses the antenna height above the receiver's ground.
- **Coverage:** RSRP ≥ −100 dBm (10 MHz LTE, 900 MHz).
- **Kernel:** Numba `@njit(parallel=True)`, about 5 ms per tower.

## Parameters and the Phase 2 hook

Every parameter is read through `covergap.config.load_params(region)`. It reads `config.yaml`,
then merges `params/<region>.yaml` if that file exists; the file may hold only the values it
changes. The file used is recorded with every run. `covergap.evaluate.validate.score_against_ookla(region, params)`
returns the tested-tile recall and the predicted-covered share of empty tiles, so a later
calibration only writes params files and never changes this code.

## Data and licences

- Copernicus GLO-30 DEM: © DLR e.V. 2010-2014 and © Airbus Defence and Space GmbH 2014-2018,
  provided under COPERNICUS by the European Union and ESA.
- WorldPop 2020 constrained population: CC BY 4.0.
- Ookla® Open Data, speedtest tiles: CC BY-NC-SA 4.0 (non-commercial).
- geoBoundaries ADM2: CC BY 4.0. Used only to look up a district's bbox; no boundaries are
  drawn.
- OpenCelliD: CC BY-SA 4.0. The current export has no Indian cells, so the last public India
  export (Kaggle mirror, cells last seen 2014-2023) is used: put `404.csv` and `405.csv` in
  `data/raw/towers/` and rerun from s01. Without them, s01 uses population-weighted synthetic
  sites. `deploy_data/india_lte_cells.csv.gz` is a derived file under the same licence
  (`deploy_data/TOWERS_LICENSE.md`).

Maps show only the study area. Results compare models and strategies; they are not measured
"true coverage".

## Website

```
.venv/Scripts/python -m streamlit run app/streamlit_app.py
```

Locally (with `data/raw`) "Add a new district" runs the full desktop pipeline. Without `data/raw`
(the deployed site, or `COVERGAP_CLOUD=1` locally) it builds districts with `covergap.cloud`:
elevation through GDAL `/vsicurl/` range requests on the public Copernicus COGs, population from
`deploy_data/india_pop_500m.tif`, towers from `deploy_data/india_lte_cells.csv.gz` (synthetic
only where a district has no cells). `deploy_data/` is made by
`scripts/export_deploy.py` (prebuilt districts) and `scripts/export_deploy.py --cloud-data`.

## Deploy the website (Streamlit Community Cloud, free)

1. Push this repository to GitHub (`data/` is git-ignored; `deploy_data/` is about 50 MB).
2. On https://share.streamlit.io choose **Create app -> Deploy a public app from GitHub**, pick the
   repository, branch `main`, main file `app/streamlit_app.py`, and Python 3.12 under
   *Advanced settings*. Dependencies come from `app/requirements.txt`.
3. The first load takes a few minutes (installing packages, compiling the Numba kernels); later
   loads take seconds.

