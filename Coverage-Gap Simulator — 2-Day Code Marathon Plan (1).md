# Coverage-Gap Simulator — 2-Day Code Marathon Plan

Dec 7, 2026 · @Venkatesh

## What you're building

In 2 days you build **CoverGap**, a simulator for one hilly Indian district. It predicts 4G signal strength from open terrain data, overlays population to show who has no coverage, and picks the new tower sites that would cover the most people. Results appear on an interactive map.

**Default region:** about 60 × 60 km around Shimla, Himachal Pradesh. Hills make the terrain model matter, and the area has real coverage gaps. Any Indian district works: run with --district \<name> or edit the bbox in `config.yaml`.

**Deliverables by the end of Day 2**

- A working Python package (`covergap`) with tests
- Coverage and gap maps for the existing towers
- A tower-placement optimizer that compares 4 strategies
- An evaluation report with 5 experiments, figures and a results table
- An interactive map, either a Streamlit app or a Folium HTML export as the fallback

**Novelty points for Prof. Sinha (what's new, why it's useful, why it's complex)**

1. **Terrain-aware, population-weighted placement for India using only open data.** The simulator uses no paid or operator data.
2. **Measuring "terrain-blind planning error."** Towers are placed with a flat-earth model, then scored with the terrain model. The difference shows how much simple planning overestimates coverage in hill districts.
3. **A pluggable platform.** Propagation models and placement strategies sit behind small interfaces, so other people can test their own models on the same district.
4. **HPC angle.** The coverage engine is parallelised with Numba, and you report the speedup over plain Python. This links the project to her HPC course.

## The marathon loop with Claude Code

Every stage follows the same cycle. Claude Code builds the stencil, you write the core logic, then Claude Code checks it, shows a better version if one exists, commits, and picks the next step. Two files drive this: `CLAUDE.md`, which Claude Code reads automatically, and `PROGRESS.md`, where it records what is done.

**The 4 commands you type**

| Command | What happens |
| --- | --- |
| `/stage N` | Claude Code reviews current code and `PROGRESS.md`, adjusts the plan to the time left, creates stencil files with `TODO(you)` blocks and tests, then lists each TODO with a time box. |
| `/check` | Runs tests and lint, reviews every TODO, reports pass/fail with line numbers, and shows a better implementation as a diff if one exists. |
| `/hint` | First call gives the concept. Second call gives pseudocode. |
| `/takeover` | Claude Code writes the TODO you're stuck on and explains it in a few lines. Use it when a TODO runs past its time box. |

**Time rule:** if a stage runs 50% over budget, Claude Code says so and offers to finish its remaining TODOs. That keeps the 2-day deadline safe and still leaves the important parts for you.

### File: `CLAUDE.md` (project root)

```markdown
# CLAUDE.md - CoverGap (code-marathon mode)

## 1. The goal (read first: it decides every trade-off)
Build CoverGap, an open-data simulator that, for ANY Indian district:
  1. predicts 4G downlink coverage with a terrain-aware propagation model,
  2. overlays population to find who has no usable signal,
  3. picks new tower sites that cover the most uncovered people,
and proves it with an evaluation.

Audience: Prof. Bharti Sinha (NIT Kurukshetra; HPC, networks, distributed
systems). She grades on: what is new, why it is useful, and complexity.
Hard deadline: end of Day 2 (dates in PROGRESS.md).

The one claim the project must be able to defend:
  "In hill districts, terrain-blind planning overstates coverage.
   Terrain-aware, population-weighted placement corrects it, using only
   open data, fast enough to run on a laptop, for any district in India."

## 2. Priorities (a higher level always wins)
P0 - must run end to end at the deadline, even if rough:
     config + grid, DEM + population layers, terrain model (FSPL + knife-edge
     + clutter), coverage + gap map, greedy placement, Experiment 2
     (terrain-blind vs terrain-aware), one map figure, a short report.
P1 - makes it strong: Hata baseline, all 4 placement strategies,
     Experiments 1, 4 (Numba speedup), 5 and 6 (Ookla validation),
     any-region support (auto UTM zone, auto DEM tiles, --district),
     the Phase 2 hook (section 7), tests for every core function.
P2 - polish: Streamlit app (Folium HTML is the fallback), ILP comparison
     (Experiment 3), real OpenCelliD towers.
P3 - stretch: Deygout multi-edge diffraction, 100 m final run, slope or
     land-use filter for candidate sites.

OUT OF SCOPE for this build: calibrating parameters with ML. That is
Phase 2, a separate research project after submission. Build only the hook.
Never start Phase 2 work here, even with time left; spend it on P1/P2.
Exception: on branch phase2-research you are the Phase 2 researcher.
There, read and follow research/CLAUDE.md instead of sections 2-6.

Secondary goal: Venkatesh learns by writing the core logic himself.
Learning never outranks P0 near the deadline: secure P0, then hand him TODOs.

## 3. Decision rules when the plan and reality diverge
- Before every stage ask: is every P0 item on track? If not, do P0 work
  first, even if that means reordering or skipping stages.
- Get a working end-to-end result first, then deepen. A rough pipeline
  that runs beats a perfect module that is not connected.
- Blocked by data or tooling for more than 15 min: switch to the fallback
  (synthetic towers, 1 km population, smaller bbox, Folium) and note it.
- Cut in this order, never touching P0: Deygout -> OpenCelliD (use
  synthetic) -> Streamlit (use Folium) -> ILP -> --district lookup (type a
  bbox) -> 1 km population + 300 m grid -> shrink region to ~30 x 30 km.
- A new idea is allowed only if it serves the claim in section 1 and fits
  the time left. Otherwise log it under "Future work" in PROGRESS.md.
- When two options are close, choose the one easier to explain and defend
  in front of the professor.
- Every plan change: one line in PROGRESS.md ("Decision: X because Y")
  and one line in chat.

## 4. Loop for every stage (/stage N)
1. Read PROGRESS.md and the code. Run `pytest -q`. Apply section 3.
2. Create the stage's stencil files: imports, signatures, type hints,
   docstrings and pytest tests. Write boilerplate yourself (I/O, plotting,
   CLI glue, config loading) and mark it `# claude:`.
3. Leave core logic as `# TODO(you):` blocks. Each block states: what to
   compute, the formula or algorithm, shapes and units, and one worked
   example value the test will check.
4. In chat, list the TODOs in order with a time box each (sum <= stage
   budget). Then STOP. Never fill a TODO(you) unless asked.

## 5. Checking (/check)
- Run `pytest -q` and `ruff check src`.
- Per TODO: PASS/FAIL, bugs with file:line, unit errors, edge cases.
- If a clearly better implementation exists (faster, more accurate,
  cleaner), show his code vs yours as a diff and explain why in <= 3 lines.
  Apply it only after he says ok.
- Update PROGRESS.md (done, minutes spent, decisions) and commit as
  `stage N: <summary>`.

## 6. Hints and time
/hint -> concept only. Second /hint -> pseudocode. /takeover -> you write it.
If a stage is >= 50% over budget, say so and offer to finish its remaining
TODOs. Anything left at the end of Day 2 you finish, P0 first.

## 7. Phase 2 hook (build in Stage 6, keep stable)
- Every radio/model parameter is read through ONE function,
  load_params(region): params/<region>.yaml if it exists, else config.yaml.
  Each run records which parameter file it used.
- evaluate/validate.py exposes score_against_ookla(region, params) -> dict
  (tested-tile recall, empty-tile predicted-coverage share, n_tiles).
- Phase 2 will only write params files and call this score; the base code
  must not need changes for it.

## 8. Technical guardrails (enforce in every review)
- Never add diffraction loss on top of Hata; Hata already averages terrain.
  Terrain model = FSPL + dominant knife-edge + clutter. Hata = baseline only.
- Load DEM and towers for the bbox grown by max_radius_km; report results
  only inside the original bbox (edge effects).
- UTM zone comes from the bbox centre. Never hard-code an EPSG code.
- Copernicus DEM is a surface model (treetops, rooftops). Keep clutter loss
  modest so forests and cities are not counted twice.
- Clamp and flag inputs outside model validity (Hata: 150-1500 MHz,
  1-20 km, h_b 30-200 m, h_m 1-10 m; COST-231 for 1500-2000 MHz).
- Report comparisons between models and strategies, never absolute
  "true coverage" claims. Ookla tiles are a proxy: tested tiles are
  positives, empty tiles are weak negatives.
- Fix random seeds; warm up Numba before timing; average random baselines.
- Maps: show only the study area. No international borders drawn from
  unofficial sources.

## 9. Code rules
- Python 3.11, NumPy-vectorised; Numba only in terrain/coverage hot loops.
- Unit suffixes in names: _m, _km, _mhz, _db, _dbm, _deg.
- Every parameter comes from load_params(); no magic numbers.
- src/covergap is importable; scripts/ stay thin.
- Never commit data/raw. Ask before any download over 500 MB.
```

### Files: `.claude/commands/` (custom slash commands)

Each file holds one line. Claude Code turns the file name into a command.

```text
.claude/commands/stage.md     -> Start stage $ARGUMENTS following the loop in CLAUDE.md, steps 1-4.
.claude/commands/check.md     -> Check the current stage as described under "Checking" in CLAUDE.md.
.claude/commands/hint.md      -> Give the next hint level for the TODO I am on. Do not write the code.
.claude/commands/takeover.md  -> Implement the TODO I am stuck on, then explain it in at most 5 lines.
```

### File: `PROGRESS.md` (project root, starting content)

Claude Code reads this file at the start of every stage and updates it after every `/check`. Fill in your real dates before `/stage 0`.

```markdown
# PROGRESS - CoverGap
Day 1: <date>   Day 2: <date>   Deadline: end of Day 2
Region: Shimla (change with --district)

## Stages            budget   status   minutes   priority
- [ ] Setup           45 min                     P0
- [ ] S0 Grid+region  2 h                        P0 (region support P1)
- [ ] S1 Data layers  2 h                        P0
- [ ] S2 Path loss    1.5 h                      P0 (Hata P1)
- [ ] S3 Terrain      3 h                        P0
- [ ] S4 Coverage     2.5 h                      P0
- [ ] S5 Placement    3 h                        P0 (baselines P1)
- [ ] S6 Evaluation   3 h                        Exp 2 P0; rest + Phase 2 hook P1
- [ ] S7 Map/app      2 h                        Folium P0, Streamlit P2
- [ ] S8 Report       1.5 h                      P0
- [ ] Buffer          1 h

Phase 2 (calibration research): separate project after submission.

## Decisions
## Findings (one line per experiment)
## Future work
```

## One-time setup (about 45 min, before Stage 0)

Work inside WSL and keep the project in your Linux home folder (`~/`), not under `/mnt/c`. Raster I/O on the Windows mount is several times slower.

### 1. Environment

```bash
mkdir ~/coverage-gap-sim && cd ~/coverage-gap-sim
git init
python3 -m venv .venv && source .venv/bin/activate
pip install numpy scipy pandas pyyaml rasterio pyproj numba matplotlib \
            folium streamlit streamlit-folium pulp pytest ruff
pip freeze > requirements.txt

mkdir -p src/covergap/{data,propagation,optimize,evaluate,viz} \
         scripts app tests data/{raw,processed} reports/figures .claude/commands
printf "data/\n.venv/\n__pycache__/\nreports/*.html\n" > .gitignore
```

Then create `CLAUDE.md` and the 4 command files from the section above, plus an empty `PROGRESS.md`. Run `claude` in the project root and type `/stage 0`.

### 2. Data to download

Start these downloads first. They can run while you do Stage 0.

| Layer | Source | What to get | Notes |
| --- | --- | --- | --- |
| Elevation | Copernicus DEM GLO-30 (AWS Open Data, no login) | The tiles listed by region.dem\_tiles() for the buffered bbox. For Shimla: N30/N31 × E076/E077 | 30 m resolution, GeoTIFF |
| Population | WorldPop 2020, India | 100 m constrained raster. If bandwidth is low, use the 1 km aggregated one | Resample to the grid by summing, so total population is preserved |
| Existing towers | OpenCelliD (free account gives a token) | India CSVs for MCC 404 and 405 | Positions are crowd-sourced estimates. Cluster cells within 300 m into one site |
| Validation (required) | Ookla Open Data, mobile performance tiles | Latest quarter, parquet | Tiles with speed tests are a proxy for real coverage |
| District boundaries | geoBoundaries, India ADM2 | District polygon | Needed for the --district lookup and for masking the map. Download once for all of India |

If OpenCelliD is slow to set up, Claude Code generates synthetic towers in Stage 1 so you're never blocked.

### 3. Starting `config.yaml`

```yaml
region:
  name: Shimla
  district: Shimla                      # optional: if set, bbox comes from geoBoundaries ADM2
  bbox: [76.85, 30.85, 77.50, 31.40]   # lon_min, lat_min, lon_max, lat_max (~60 x 60 km)
  crs: auto                             # UTM zone picked from the bbox centre (43N for Shimla)
grid:
  resolution_m: 200                     # 100 for the final map only
radio:
  freq_mhz: 900                         # rural 4G coverage band
  tx_power_dbm: 43
  tx_gain_dbi: 17
  cable_loss_db: 3
  rx_gain_dbi: 0
  tower_height_m: 30
  rx_height_m: 1.5
  clutter_loss_db: 10
  threshold_dbm: -100                   # covered if received power >= this
  max_radius_km: 15                     # also the buffer around the bbox for DEM and towers
model: terrain                          # hata | terrain
placement:
  n_candidates: 400
  budget_towers: 15
  min_spacing_km: 3
  seed: 42
```

The radio numbers are typical macro-cell values, not operator data. Experiment 5 tests how sensitive the results are to them.

## Project files

The tree below is the full project. Each stage creates only its own files, so you never face empty files from later stages. The stage that creates each file is in brackets.

```text
coverage-gap-sim/
├── CLAUDE.md                     [setup] rules for Claude Code
├── PROGRESS.md                   [setup] stage tracker Claude Code updates
├── config.yaml                   [setup] region, radio and placement parameters
├── params/                       [S6] per-region parameter files (Phase 2 writes these)
├── requirements.txt              [setup]
├── .claude/commands/             [setup] stage.md, check.md, hint.md, takeover.md
├── src/covergap/
│   ├── config.py                 [S0] load config.yaml into dataclasses
│   ├── grid.py                   [S0] Grid: bbox -> UTM cells, index <-> lat/lon
│   ├── data/
│   │   ├── dem.py                [S1] mosaic, clip, reproject DEM to the grid
│   │   ├── population.py         [S1] resample population to the grid (sum-preserving)
│   │   └── towers.py             [S1] OpenCelliD loader + site clustering + synthetic fallback
│   ├── propagation/
│   │   ├── base.py               [S2] PropagationModel interface (the plug-in point)
│   │   ├── pathloss.py           [S2] FSPL, Okumura-Hata, COST-231 Hata
│   │   ├── terrain.py            [S3] profile sampling, earth bulge, LOS, knife-edge diffraction
│   │   └── coverage.py           [S4] received-power raster, best server, coverage and gap masks
│   ├── optimize/
│   │   ├── candidates.py         [S5] candidate sites (local high points, spacing rule)
│   │   └── placement.py          [S5] PlacementStrategy interface; greedy, random, k-means, highest-point, ILP
│   ├── evaluate/
│   │   ├── metrics.py            [S6] population covered, gap area, marginal gain, runtime
│   │   └── validate.py           [S6] score_against_ookla(region, params): the Phase 2 hook
│   └── viz/
│       └── maps.py               [S7] Folium layers and matplotlib figures
├── scripts/
│   ├── s00_download_data.py      [S0]
│   ├── s01_build_layers.py       [S1] writes data/processed/*.npy
│   ├── s02_existing_coverage.py  [S4]
│   ├── s03_place_towers.py       [S5]
│   └── s04_run_experiments.py    [S6] writes reports/results.csv and figures
├── app/streamlit_app.py          [S7] interactive map: sliders for towers, threshold, model
├── tests/                        one test file per module, created with its stage
├── data/raw/  data/processed/    git-ignored
└── reports/figures/              [S6-S8] report.md, results.csv, PNGs
```

**Two interfaces carry the platform novelty.** `PropagationModel` has `path_loss_db(tx, rx_cells) -> array`. `PlacementStrategy` has `select(candidates, coverage_matrix, population, k) -> list[int]`. Any new model or strategy plugs into the same experiments without other changes.

## 2-day schedule

The plan fits in about 11.5 hours on Day 1 and 10.5 hours on Day 2. Stage 3 is the longest stage because the terrain physics is the core of the project.

&#91;embedded content: 2-day schedule · setup + 9 stages + buffer\]

If Day 1 runs late, Stage 4 can move to the start of Day 2. The buffer and the cut list cover the lost time.

## Stage-by-stage plan

Each stage has the same parts. **Files** are what `/stage N` creates. **Claude Code writes** covers the boilerplate. **You write** lists the `TODO(you)` blocks, which hold the learning. **Done when** is what `/check` must confirm before moving on.

### Day 1

### Stage 0: Config, grid and any-region support (2 h)

- **Files:** `config.py`, `region.py`, `grid.py`, `scripts/s00_download_data.py`, `tests/test_region.py`, `tests/test_grid.py`
- **Claude Code writes:** the config dataclasses, the download script, the `--district` lookup (reads the geoBoundaries ADM2 file and returns the district's bbox), and the test scaffolding
- **You write:**
  - `region.utm_epsg(lon, lat)`: zone = int((lon + 180) / 6) + 1, EPSG = 32600 + zone. All of India is north of the equator, so the code is always 326xx.
  - `region.buffered_bbox(bbox, km)`: grow the bbox by `max_radius_km`, so towers just outside the region still count
  - `region.dem_tiles(bbox)`: names of the 1° × 1° Copernicus tiles that cover the buffered bbox
  - `Grid.__init__`: convert bbox corners from lon/lat to UTM with `pyproj.Transformer(..., always_xy=True)`, snap to the resolution, and compute `nx`, `ny`
  - `cell_centers()`: return `X, Y` arrays of shape `(ny, nx)` in metres
  - `to_index(lon, lat)` and `to_lonlat(i, j)`
- **Done when:**
  - `utm_epsg(77.17, 31.10)` returns 32643 (Shimla) and `utm_epsg(91.7, 26.1)` returns 32646 (Guwahati)
  - A round trip from lon/lat to cell and back is accurate to within half a cell
  - `python scripts/s00_download_data.py --district "Shimla"` prints the bbox, the EPSG code and the DEM tile list

### Stage 1: Data layers (2 h)

- **Files:** `data/dem.py`, `data/population.py`, `data/towers.py`, `scripts/s01_build_layers.py`, tests
- **Claude Code writes:** DEM tile mosaicking, OpenCelliD CSV parsing, the synthetic-tower fallback, saving `.npy` layers, a quick-look PNG
- **You write:**
  - DEM: reproject onto the grid with `rasterio.warp.reproject` (bilinear) and fill nodata holes
  - Population: reproject with `Resampling.sum`. Assert the regional total changes by under 2%.
  - Towers: keep LTE cells inside the bbox, then merge cells within 300 m into one site (`scipy.spatial.cKDTree` + union-find)
- **Done when:** `data/processed/` holds `dem.npy`, `pop.npy` and `sites.csv`. The quick-look elevation and population maps look like the real hills and towns.

### Stage 2: Path-loss models (1.5 h)

- **Files:** `propagation/base.py`, `propagation/pathloss.py`, `tests/test_pathloss.py`
- **Claude Code writes:** the `PropagationModel` interface and a plot of path loss against distance
- **You write:** `fspl_db`, `hata_db` (urban, suburban and rural), `cost231_db`, all vectorised over distance arrays. Clamp `d` to Hata's valid range of 1–20 km and note it in the docstring.

```latex
L_{FS} = 20\log_{10} d_{km} + 20\log_{10} f_{MHz} + 32.44
```

```latex
L_{urban} = 69.55 + 26.16\log_{10} f - 13.82\log_{10} h_b - a(h_m) + (44.9 - 6.55\log_{10} h_b)\log_{10} d
```

```latex
a(h_m) = (1.1\log_{10} f - 0.7)\,h_m - (1.56\log_{10} f - 0.8), \qquad L_{rural} = L_{urban} - 4.78(\log_{10} f)^2 + 18.33\log_{10} f - 40.94
```

- **Done when** the tests match these hand values at 900 MHz with h\_b = 30 m and h\_m = 1.5 m: FSPL at 1 km = 91.5 dB, Hata urban at 1 km = 126.4 dB, Hata urban at 10 km = 161.6 dB, Hata rural at 1 km = 97.9 dB.

### Stage 3: Terrain model (3 h, the core physics)

- **Files:** `propagation/terrain.py`, `tests/test_terrain.py`
- **Claude Code writes:** synthetic test terrains (flat ground, one ridge) and, after your NumPy version passes, a Numba `@njit(parallel=True)` version with a benchmark
- **You write:**
  - `sample_profile(dem, grid, tx_xy, rx_xy, step_m)`: distances and bilinearly interpolated heights along the path
  - `earth_bulge_m(d1, d2, k=4/3)`: d1 × d2 / (2kR), with R = 6371 km
  - `los_clear(profile, h_tx, h_rx)`: true when no point rises above the straight line
  - `knife_edge_db(v)`: the ITU-R P.526 approximation below
  - `terrain_loss_db(...)`: compute v at every interior point and use the largest (single dominant edge). Total loss = FSPL + J(v\_max) + clutter.

```latex
v = h\sqrt{\frac{2(d_1 + d_2)}{\lambda\, d_1 d_2}}, \qquad J(v) = 6.9 + 20\log_{10}\left(\sqrt{(v - 0.1)^2 + 1} + v - 0.1\right) \text{ for } v > -0.78, \text{ else } 0
```

- **Done when:** J(0) = 6.0 dB (grazing incidence), flat terrain at 2 km adds no diffraction loss, a 200 m ridge midway adds a clear loss, and the Numba version gives the same output as yours.
- **Stretch:** Deygout three-edge diffraction, as a second `PropagationModel`

### Stage 4: Coverage engine (2.5 h)

- **Files:** `propagation/coverage.py`, `scripts/s02_existing_coverage.py`, `tests/test_coverage.py`
- **Claude Code writes:** the radius-window cut-out around each tower, the parallel loop over towers, raster saving and plots
- **You write:**
  - `rx_power_dbm(pl_db, radio)`: P\_tx + G\_tx − L\_cable + G\_rx − PL
  - `tower_raster(site, model)`: received power for every cell within `max_radius_km`, −inf outside
  - `best_server(rasters)`: the cell-wise maximum over towers, then `covered = best >= threshold_dbm`
  - `gap_stats(covered, pop, grid)`: uncovered population and uncovered area in km²
- **Done when:** coverage and gap maps exist for the existing sites under both the Hata and terrain models, and you have the share of population covered under each. A large difference between the two models is your first finding.

### Day 2

### Stage 5: Tower placement (3 h)

- **Files:** `optimize/candidates.py`, `optimize/placement.py`, `scripts/s03_place_towers.py`, `tests/test_placement.py`
- **Claude Code writes:**
  - Candidate sites: local high points from `scipy.ndimage.maximum_filter`, with the minimum-spacing rule applied
  - The sparse coverage matrix (candidates × currently uncovered cells), built with the Stage 4 engine and cached to disk
  - Three baselines: random, population-weighted k-means, and highest point
  - An optimal ILP solution with PuLP for small k
- **You write:**
  - The `PlacementStrategy` interface
  - `greedy_max_coverage(C, pop, k)`: repeatedly pick the candidate that newly covers the most people, update the covered mask, and return the order of picks with the marginal gain of each
- **Expected improvement from `/check`:** lazy greedy (CELF) with a heap. It gives the same answer much faster because coverage gain only shrinks as towers are added.
- **Done when:** 15 proposed sites are written with their newly covered population. Greedy is within the (1 − 1/e) ≈ 63% guarantee of the ILP optimum on a small case. In practice it is usually much closer.

### Stage 6: Evaluation, validation and the Phase 2 hook (3 h)

- **Files:** `evaluate/metrics.py`, `evaluate/validate.py`, `scripts/s04_run_experiments.py`, `params/`
- **Claude Code writes:** experiments 2–5, Ookla tile loading and tile-to-cell matching, every figure, and `reports/results.csv`
- **You write:**
  - The metric functions and the Experiment 1 loop (population covered against k for each strategy)
  - `score_against_ookla(region, params)`: the share of tested tiles inside predicted coverage, and the predicted-coverage share of empty tiles, reported separately
  - `load_params(region)`: read `params/<region>.yaml` if it exists, else `config.yaml`. Every module gets its parameters from this one function.
- **Done when:** every experiment has one figure and one line of finding in `PROGRESS.md`. The Ookla score for the default parameters is reported for both models. Changing a value in a params file changes the output without touching any code.

### Stage 7: Interactive map (2 h)

- **Files:** `viz/maps.py`, `app/streamlit_app.py`
- **Claude Code writes:** most of the UI, which is boilerplate: Folium layers for elevation, population, coverage, gaps, existing sites and proposed sites, and Streamlit sliders for the number of towers, the threshold and the model
- **You write:** `power_to_color(dbm)`, which maps received power to 4 bins, and the what-if recompute when a slider changes, reusing the cached coverage matrix
- **Done when:** `streamlit run app/streamlit_app.py` runs, and `reports/coverage_map.html` exports as the fallback.

### Stage 8: Report and demo (1.5 h + 1 h buffer)

- **Claude Code writes:** the first drafts of `README.md` and `reports/report.md`, with sections for problem, data, models, method, experiments, limitations and future work
- **You write:** the final edit of the report and a 5-minute demo script. Show the gap map, then the greedy picks one by one, then the terrain-blind vs terrain-aware result.
- **Limitations to state honestly:** no operator data, OpenCelliD positions are estimates, a single dominant-edge diffraction model, and fixed clutter loss with no land-cover data.

### After the base: Phase 2

Parameter calibration is a separate research project that starts after submission. It plugs into the hook built in Stage 6. See **Phase 2: calibration research** at the end of this plan.

## Evaluation plan

Six experiments answer the professor's three questions: experiments 1 and 2 show usefulness, experiment 2 is the novelty claim, and experiments 3 and 4 show complexity and rigour. Experiment 5 shows the results don't depend on one guess.

| # | Question | Method | Output |
| --- | --- | --- | --- |
| 1 | Which placement strategy covers the most people per tower? | Greedy, random (mean of 10 runs), k-means and highest point, for k = 1–20, scored with the terrain model | Line chart of people newly covered against k |
| 2 | How wrong is terrain-blind planning in a hill district? | Place towers with the Hata model, then score them with the terrain model. Compare against towers placed with the terrain model. | Bar chart of claimed vs actual coverage, plus a map of the cells where the models disagree |
| 3 | How close is greedy to optimal? | ILP with PuLP against greedy on a smaller window, k = 3–8 | Table with the gap in % and the runtimes |
| 4 | Does the HPC work pay off? | One coverage-matrix build in pure Python, NumPy and Numba with 1, 2, 4 and 8 threads | Speedup chart (relevant to the HPC course) |
| 5 | Are the results robust? | Thresholds of −95, −100 and −105 dBm, and tower heights of 30 m and 40 m | A small table showing whether the greedy ranking of sites stays stable |

**Experiment 6, validation against Ookla (P1):** this is the evidence that the output is correct. Compute the share of Ookla tiles with mobile speed tests that fall inside predicted coverage, for both the Hata and terrain models, using the default parameters. Tiles with tests are reliable positives. Empty tiles are weak negatives, because they may just have no people, so report their predicted-coverage share separately.

Phase 2 reruns this same score for each region after calibration.

**What to show in the demo:** the gap map, then the greedy picks added one by one on the interactive map, then the Experiment 2 chart. That chart carries the strongest point: simple planning overstates coverage in hills, and this tool corrects for it.

## Caveats to keep in mind

The first three caveats change results if ignored, so `CLAUDE.md` makes Claude Code enforce them in every review. The rest go in the report's limitations section, so the professor hears them from you first.

| Caveat | Why it matters | What to do |
| --- | --- | --- |
| Edge effects at the bbox border | Towers just outside the region also serve cells inside it. Without them, the border looks like a gap. | Load DEM and towers for the bbox plus 15 km. Report results only inside the original bbox. |
| Counting terrain twice | Hata is fitted to average terrain already. Adding diffraction on top counts every hill twice. | Use Hata only as the terrain-blind baseline. Terrain model = FSPL + knife-edge + clutter. |
| The DEM shows surfaces, not bare ground | Copernicus DEM includes treetops and rooftops. Forests and dense cities act like ridges, and the 1.5 m receiver ends up on top of the canopy. | Keep clutter loss modest, avoid dense city cores, and state it as a limitation. |
| Model validity ranges | Hata holds only for 150–1500 MHz, 1–20 km, base 30–200 m and mobile 1–10 m. | Clamp and flag values outside these ranges. Use COST-231 for 1800 MHz. |
| Downlink only | Phones transmit at about 23 dBm, so in practice the uplink often limits the cell edge. | Call it "downlink coverage." A stricter threshold in Experiment 5 covers part of this. |
| Coverage is not capacity | Interference, SINR and traffic load are not modelled. A covered cell may still be congested. | Keep it out of scope and list it as future work. |
| Gaps in tower data | OpenCelliD positions are estimated from phone reports, which are sparse in remote areas. Gaps can look bigger than they are. | Cluster cells into sites, run synthetic towers as a sensitivity check, and state the bias. |
| Operators are pooled | OpenCelliD mixes all operators, so a "gap" means no operator appears in the data. | Define coverage as "any operator." Per-operator results (split by MNC) are future work. |
| Population is modelled | WorldPop 2020 spreads census totals using satellite data. It is not a headcount. | Compare totals roughly with census figures and report relative numbers. |
| Grid resolution | 200 m cells smooth out narrow valleys. | Make the final map at 100 m and include resolution in Experiment 5. |
| No ground truth | Absolute "X% covered" claims can't be verified. | Report comparisons between models and strategies. Ookla tiles are a proxy only. |
| Sites may not be buildable | A hilltop may be protected forest, too steep, or far from roads and power. | State it as a limitation. A slope filter is a P3 stretch goal. |
| Map boundaries | Unofficial map data may draw India's borders differently from official maps. This matters in a report submitted in India. | Show only the study area. Don't draw international borders from geoBoundaries or OSM. |
| UTM zone lines | A bbox that crosses a zone line, such as 78° E, gets slight distortion. | Use the centre zone. The error is negligible below about 150 km. |
| Dataset licences | Every dataset requires attribution, and OpenCelliD is share-alike. | Cite each dataset and its licence in the README and the report. |
| Fair benchmarks | Numba compiles on its first call, and the random baseline varies between runs. | Warm up before timing, fix seeds, and average 10 random runs. |

## Cut list if you fall behind

Cut from the top of this list first. Items 1–4 still leave a complete, defensible project. Claude Code should apply cuts in this order when the time rule triggers.

1. Drop the --district lookup and type the bbox by hand.
2. Drop the Deygout stretch goal and keep the single knife-edge.
3. Use synthetic towers instead of OpenCelliD.
4. Replace Streamlit with the Folium HTML export.
5. Drop the ILP comparison (Experiment 3) and cite the (1 − 1/e) guarantee instead.
6. Use 1 km population and a 300 m grid to cut compute time.
7. Shrink the region to about 30 × 30 km.

**Never cut:** the terrain model (Stage 3), greedy placement (Stage 5) and Experiment 2. They are the novelty.

## Phase 2: calibration research (prep runs in parallel, experiments after the base)

Phase 2 replaces the fixed textbook parameters with region-specific ones learned from Ookla data. Its main question: for a new region C with no tuning of its own, can parameters borrowed from similar regions, or predicted from C's features, beat the defaults? You can do it yourself or hand it to Claude as a research task. Either way it plugs into the base without code changes.

### Integration contract (built in Stage 6)

- **Phase 2 reads:** `score_against_ookla(region, params)`, the DEM and population layers, and the Ookla tiles for any region
- **Phase 2 writes:** `params/<region>.yaml` files, or a `predict_params(region_features)` function that produces them
- **The base never changes.** If Phase 2 needs a new parameter, it is added to `load_params()` with the current value as its default.

### Research questions

1. How much do the best parameters differ between districts? Tune 8–12 districts separately: hilly, plains, coastal, urban and forest.
2. Do similar regions have similar best parameters? Define region features, then test whether the nearest calibrated region's parameters work for a new one.
3. Can a model predict parameters directly from region features?
4. Does a residual ML model on top of the physics beat parameter tuning alone?

### Candidate region features

- **Terrain:** mean elevation, relief, slope distribution, terrain ruggedness index
- **Land cover:** forest share and built-up share (for example ESA WorldCover)
- **People and infrastructure:** population density statistics, tower density
- **Climate and vegetation zone,** which affect clutter loss

### Approaches to compare

| Approach | Idea | Needs Ookla in the target region? |
| --- | --- | --- |
| A. Textbook defaults | The base project as it is. The baseline. | No |
| B. One global calibrated set | Tune once on all training regions | No |
| C. Per-region tuning | Tune on the region itself. The upper bound. | Yes |
| D. Nearest similar region | k-NN on region features; borrow the parameters of the closest calibrated regions | No |
| E. Feature-to-parameter model | Regression from region features to the best parameters | No |
| F. Physics + residual ML | LightGBM learns the physics model's leftover error from cell features | No |

### Evaluation protocol

- **Leave-one-region-out:** for each region C, calibrate without C, predict C's parameters, and score on C's Ookla tiles.
- **Metrics:** tested-tile recall, predicted-coverage share of empty tiles, and placement stability (do the greedy picks change?).
- **Rule:** never score on tiles used for tuning. Refit on all regions only for the final released parameters.
- **Data caveats:** Ookla tests cluster in towns and along roads. Empty tiles are weak negatives.

### Running the researcher in parallel with the marathon

Two Claude Code sessions run side by side in two terminals. They use separate folders and separate git branches, so they never edit the same files. The researcher does preparation (Phase 2A) while you build the base, and runs experiments (Phase 2B) once the Stage 6 hook exists.

1. **Finish the one-time setup** and commit it on `main`: `git add -A && git commit -m "setup"`. The `CLAUDE.md` above already holds the researcher exception.
2. **Create the research worktree:** a second folder on its own branch, sharing the same repo.

```bash
cd ~/coverage-gap-sim
git worktree add ../covergap-research -b phase2-research
cd ../covergap-research
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt optuna lightgbm
mkdir -p research params data/research
ln -s ~/coverage-gap-sim/data/raw data/raw   # share the India-wide files; researcher only reads them
```

3. **Add the researcher's files:** `research/CLAUDE.md` (below), `research/BRIEF.md` (paste the brief at the end of this section) and an empty `research/PHASE2.md`. Commit them on `phase2-research`.
4. **Open two WSL tabs** in Windows Terminal:
   - **Tab 1, marathon:** `cd ~/coverage-gap-sim && source .venv/bin/activate && claude`, then `/stage 0`
   - **Tab 2, researcher:** `cd ~/covergap-research && source .venv/bin/activate && claude`, then the kickoff prompt below
5. **Sync once, after Stage 6:** when the marathon commits the hook, run `git merge main` in tab 2 and tell the researcher: "The base hook is merged. Start Phase 2B." The merge is clean because the researcher never touches base files.
6. **The marathon always wins.** If you get close to your Claude usage limits or the PC slows down, pause tab 2. Run the researcher's downloads and terrain jobs overnight.
7. **After submission:** read `research/REPORT.md`, check the predicted parameters on one district the researcher never used, then merge `phase2-research` into `main`.

**Kickoff prompt for tab 2**

```text
You are the Phase 2 researcher. Read research/CLAUDE.md and research/BRIEF.md.
Start Phase 2A, step 1. Before downloading anything, propose your district list
and a time plan in research/PHASE2.md and wait for my ok.
```

### File: `research/CLAUDE.md` (phase2-research branch only)

```markdown
# research/CLAUDE.md - CoverGap Phase 2 researcher

## Role
You are the Phase 2 researcher on branch phase2-research (a git worktree).
Another session is building the base simulator on main at the same time.
Your task: region-specific parameter calibration (see research/BRIEF.md).

## Hard rules
- Write only inside research/, params/ and data/research/.
  Never touch src/covergap/ or data/raw/ (read data/raw only).
- Use the base only through load_params() and score_against_ookla().
  Until they exist, code against research/stubs.py with the same signatures.
- Be polite with the shared PC: run heavy jobs with `nice -n 10`, ask before
  any download over 1 GB, and suggest overnight runs for long jobs.
- Never score on Ookla tiles used for tuning. Use leave-one-region-out.
- Log every decision and result in research/PHASE2.md.

## Phase 2A (now, while the base is being built)
1. Literature notes: how propagation models are calibrated with measurements,
   and how region similarity is measured. Save to research/notes.md with sources.
2. Propose 10-12 Indian districts (hills, plains, coast, city, forest) with
   enough Ookla tiles. Justify each one. Wait for Venkatesh's ok.
3. Download their data into data/research/ and compute region features.
4. Write the experiment harness for approaches A-F against the stubs.

## Phase 2B (after `git merge main` brings the real hook)
5. Cache terrain path loss once per district. Tune clutter and offset by
   shifting dB; tune k over a few fixed values only.
6. Run approaches A-F with leave-one-region-out. Deliver the results table,
   params/*.yaml, predict_params() and research/REPORT.md.

## Stop and ask Venkatesh before
- changing the goal in the brief, adding a GPU or deep-learning approach,
  or anything that would need changes to the base code.
```

### Brief to hand to Claude

```text
Research task: region-specific parameter calibration for CoverGap.
Repo: coverage-gap-sim (read CLAUDE.md section 7 for the hook).
Goal: for a region C with no own tuning, find the best way to choose radio
parameters (clutter_loss_db, offset_db, optionally k) so that predicted
coverage agrees best with Ookla mobile test tiles.
Compare approaches A-F from the plan (defaults, global, per-region,
nearest similar region, feature-to-parameter model, physics + residual ML).
Use 8-12 Indian districts of different types. Engineer region features
(terrain, land cover, population, climate zone) and test which matter.
Evaluate with leave-one-region-out; never score on tuning tiles.
Deliver: a results table per approach, the chosen method, params/*.yaml
for all studied districts, predict_params(), and a short report.
Do not modify base modules; only use load_params() and
score_against_ookla().
```
