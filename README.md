# CoverGap

CoverGap is an open-data simulator that, for any Indian district, predicts 4G downlink coverage
with a terrain-aware propagation model. It overlays population to find who has no usable
signal, and picks new tower sites that cover the most uncovered people.

**Headline result (Shimla hills, 15 new towers).** Terrain-blind Hata planning claims 99.7%
coverage. The terrain model gives 68.7% for those same towers. Placing the 15 towers with the
terrain model reaches 90.0% (+21.3 pp).

In the Kurukshetra plains, the same comparison differs by only 0.7 pp. Terrain matters where
there is terrain. Full write-up: [reports/report.md](reports/report.md).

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
- OpenCelliD: CC BY-SA 4.0. It needs a free token: put `404.csv.gz` and `405.csv.gz` in
  `data/raw/towers/` and rerun from s01. Without them, s01 uses population-weighted synthetic
  sites.

Maps show only the study area. Results compare models and strategies; they are not measured
"true coverage".
