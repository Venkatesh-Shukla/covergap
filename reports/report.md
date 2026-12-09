# CoverGap: terrain-aware 4G coverage-gap simulation and tower placement for Indian districts

*Venkatesh Shukla, submitted to Prof. Bharti Sinha, NIT Kurukshetra, December 2026*

## 1. Problem

India's 4G rollout reports coverage by district, but in hill districts a large share of people
still have no usable signal. Planners and regulators often estimate coverage with empirical,
distance-only models (Okumura-Hata and its COST-231 extension). These models were fitted to
average terrain and cannot see that a ridge sits between a tower and a village.

CoverGap is an open-data simulator that works for any Indian district. It:

1. predicts 4G downlink coverage (RSRP) with a terrain-aware propagation model,
2. overlays population to find the people with no usable signal, and
3. chooses new tower sites that cover the most uncovered people,

and backs each step with experiments.

**Claim.** In hill districts, terrain-blind planning overstates coverage and puts towers in
the wrong places. Terrain-aware, population-weighted placement corrects this. It uses only
open data and runs on a laptop in seconds for any district.

**What is new.**

- The terrain-aware model and population-weighted, submodular placement are joined in one
  open pipeline that runs for any district, with nothing hand-tuned per region (UTM zone, DEM
  tiles and bbox are derived automatically from the district name).
- A controlled comparison between hills and plains (Shimla against Kurukshetra) separates
  what terrain-blind planning gets wrong because of terrain from what is only a uniform range
  offset.
- The engine is HPC-friendly: it is parallel, JIT-compiled with Numba, and caches path loss,
  so a full district runs in about 1 s instead of about 13 min.
- A stable calibration hook, `load_params()` + `score_against_ookla()`, lets parameters be
  learned from crowd-sourced measurements later (Phase 2) without changing the code.

## 2. Data (all open)

| Layer | Source | Resolution | Licence |
|---|---|---|---|
| Elevation (surface model) | Copernicus GLO-30 DEM | 30 m | Copernicus DEM licence (free, attribution) |
| Population 2020 | WorldPop constrained, UN-adjusted | 100 m | CC BY 4.0 |
| Mobile speed-test tiles 2025-Q3 | Ookla Open Data | zoom-16 tiles (~520 m) | CC BY-NC-SA 4.0 |
| District boundaries (bbox lookup only) | geoBoundaries ADM2 | vector | CC BY 4.0 |
| Tower sites | OpenCelliD (CC BY-SA 4.0); **synthetic stand-in in this run** | - | - |

All layers are resampled onto one UTM grid at 200 m. The UTM zone comes from the bbox centre
and is never hard-coded. The grid covers the study bbox **plus 15 km on every side**, so
towers and terrain just outside still count. Results are reported only inside the study bbox.
Population is resampled with a *sum*, not a mean, so totals are preserved: Shimla
3,320,575 → 3,322,670 people on the buffered grid (+0.06%).

**Towers.** OpenCelliD needs a personal token. For this run, 40 synthetic sites were drawn in
proportion to population with at least 2 km spacing (fixed seed). Every result below is
therefore a *comparison between models and strategies on the same network*, not a statement
about any real operator's coverage (see §7).

## 3. Propagation models

**Link budget (downlink, 900 MHz LTE, 10 MHz).**
RSRP = P_tx + G_tx − L_cable − 10·log10(12·N_RB) + G_rx − PL
= 43 + 17 − 3 − 27.8 + 0 − PL dBm.

A cell is *covered* when RSRP ≥ −100 dBm, so the maximum path loss is **129.2 dB**. The
−27.8 dB term spreads the carrier power over its 600 resource elements. Without it, a
"−100 dBm" threshold would really mean RSRP ≈ −128 dBm, which no phone can use.

**Terrain-blind baseline: Okumura-Hata** (COST-231 above 1500 MHz). This is the rural
(open-area) class, with d clamped to 1–20 km and the heights to their validity ranges.
Hata already averages terrain, so diffraction is never added on top of it.

**Terrain-aware model.** For every tower → cell path, the DEM is sampled every 100 m with
bilinear interpolation and the Earth bulge (k = 4/3) is added. The dominant obstacle then
gives the ITU-R P.526 knife-edge loss:

v = h·sqrt(2(d1+d2) / (λ·d1·d2)),  J(v) = 6.9 + 20·log10(sqrt((v−0.1)² + 1) + v − 0.1) for v > −0.78

Over open ground the ground-reflected ray makes loss grow at 40 dB/decade (plane-earth model).
It is applied with the effective antenna height h_te = height of the transmit antenna above
the receiver's ground:

**PL = max(FSPL + J(v_max), 40·log d − 20·log h_te − 20·log h_r) + clutter (10 dB)**

A hilltop mast above a valley has a large h_te, so free space plus diffraction governs there.
On the plains, h_te is about the mast height and plane-earth governs. Clutter is kept modest
because Copernicus is a *surface* model: treetops and roofs are already in the DEM.

Verified against hand-computed values:

- FSPL at 1 km is 91.5 dB.
- Hata urban is 126.4 dB at 1 km and 161.6 dB at 10 km; Hata rural is 97.9 dB at 1 km.
- J(0) is 6.0 dB.
- A 200 m ridge midway on a 4 km path adds more than 25 dB.
- The Numba, NumPy and pure-Python kernels agree to within 1e-6 dB.

## 4. Coverage and placement

**Coverage engine.** Each tower gets a path-loss window: every cell within 15 km, which is
151 × 151 cells. Windows are computed once per (model, parameters) and cached, so changing
the threshold or transmit power only needs re-thresholding. The best-server map is the
cell-wise maximum RSRP over all towers.

**Candidates.** A candidate is a local high point: the highest cell within a 1 km window,
inside the study area. Candidates are kept at least 3 km apart and at least 3 km from
existing sites, which gives 170 candidates for Shimla and 180 for Kurukshetra.

**Placement as weighted maximum coverage.** The matrix C (candidates × uncovered populated
cells) is a sparse boolean matrix. The objective is f(S) = Σ_t pop_t · [S covers t], which is
monotone submodular. So greedy is guaranteed to reach at least (1 − 1/e) ≈ 63% of the optimum.

The method is **lazy greedy (CELF)** with a max-heap. It gives the same picks as plain greedy
(verified in tests), because a candidate's gain can only shrink as towers are added.

Baselines:

- random (mean of 10 seeds),
- population-weighted k-means (centroids snapped to the nearest candidate),
- highest point,
- the exact **ILP** optimum, solved with HiGHS through `scipy.optimize.milp`.

Before the ILP is solved, cells covered by exactly the same set of candidates are merged into
one variable. This roughly halves its size: 5,975 cells become 2,913 classes.

## 5. Experiments and results (Shimla hill district; Kurukshetra plains control)

Study areas:

- **Shimla:** 60 × 60 km, 1.05 M people, elevations from 306 to 3,641 m.
- **Kurukshetra district:** 67 × 43 km, 1.80 M people, elevations from 232 to 323 m. It runs
  through the same code with `--district Kurukshetra`, with no code changes.

### Exp 2: Is terrain-blind planning wrong in a hill district? (the main claim)

Shares are of people inside the study area with RSRP ≥ −100 dBm. Each row places the same
budget of 15 new sites.

| | Shimla (hills) | Kurukshetra (plains) |
|---|---|---|
| Existing network, Hata claims | 69.7% | 73.1% |
| Existing network, terrain model | 41.7% | 62.9% |
| **Overstatement by Hata** | **28.0 pp** | 10.1 pp |
| +15 Hata-planned sites, Hata claims | 99.7% | 99.7% |
| +15 Hata-planned sites, terrain model | 68.7% | 97.4% |
| +15 terrain-planned sites, terrain model | 90.0% | 98.1% |
| **Gain from planning with terrain** | **+21.3 pp** | +0.7 pp |
| Sites the two plans share | 20% | 53% |

![Exp 2 Shimla](figures/shimla/exp2_claimed_vs_actual.png)

**Finding 1.** In the hill district, Hata claims 15 new towers would bring coverage to 99.7%.
The terrain model gives 68.7% for those same towers: an overstatement of 31 pp. Placing the
same 15 towers with the terrain model reaches 90.0% (+21.3 pp). In the plains, both
planners pick almost equally good sites (+0.7 pp).

**Finding 2 (the shape of the error).** In the plains, the two models differ only by a thin,
uniform ring at the cell edge (`figures/kurukshetra/s02_disagreement.png`). That is a range
offset of about 6.4 km against 7.7 km, which a single calibrated constant would remove. In
Shimla, the disagreement follows the valleys and ridges
(`figures/shimla/exp2_disagreement_hata_plan.png`): 329 k people are "covered" only according
to Hata, and their pattern is terrain shadow. No constant fixes that.

**Hata class sensitivity.** With the *suburban* Hata class, Shimla's aggregate coverage
happens to match the terrain model (43.0% against 41.7%). Even so, Hata-planned sites reach
only 74.9% against 90.0% for terrain-planned sites (+15.1 pp). A terrain-blind model can
match the total and still put towers in the wrong places.

![Shimla disagreement](figures/shimla/exp2_disagreement_hata_plan.png)

### Exp 1: Which strategy covers the most people per tower? (Shimla, terrain model)

People newly covered at k = 15:

| Strategy | People newly covered |
|---|---|
| greedy | **504.8 k** |
| k-means | 438.9 k |
| random | 217.3 k ± 42.3 k |
| highest point | 96.5 k |

Greedy leads at every k from 1 to 20. Plain "build on the highest hill" placement is the
worst, because the highest peaks are far from where people live.

![Exp 1](figures/shimla/exp1_strategies.png)

### Exp 3: How close is greedy to the optimum?

The exact ILP (HiGHS) was solved for a 30 × 30 km sub-window (k = 3–8) and for the full
problem (170 candidates, 5,975 cells; k = 10, 15, 20):

- On the sub-window, greedy is optimal for k ≤ 6 and within 0.1% for k = 7 and 8.
- On the full instance, greedy is within **0.6–1.0%** of the optimum (k = 15: 504.8 k against
  509.9 k).

That is far above the 63% worst-case guarantee. Greedy takes about 2 ms; the ILP takes 1–2 s.

### Exp 4: Does the HPC work pay off?

Terrain path loss for one tower, about 17,700 cells × about 75 profile samples, on a 16-thread
laptop:

| Implementation | Time per tower | Speedup |
|---|---|---|
| pure Python | 3,652 ms | 1× |
| NumPy (vectorised) | 566 ms | 6.5× |
| Numba, 1 thread | 33.9 ms | 108× |
| Numba, 4 threads | 11.5 ms | 317× |
| Numba, 16 threads | 5.2 ms | **702×** |

The full district (210 towers) takes **1.1 s** with Numba against about 13 min in pure
Python. Numba was warmed up before timing, and each figure is the best of 3 runs. Scaling
from 1 to 16 threads is 6.5×. Each window is small (about 23 k cells), so thread start-up and
memory bandwidth limit further gains.

![Exp 4](figures/shimla/exp4_speedup.png)

### Exp 5: Are the results robust?

Shimla:

| Threshold | Mast | Hata overstatement | Terrain-plan gain | Sites shared with default |
|---|---|---|---|---|
| −95 dBm | 30 m | 26.1 pp | +19.5 pp | 80% |
| −100 dBm | 30 m | 28.0 pp | +21.3 pp | 100% |
| −105 dBm | 30 m | 32.8 pp | +23.6 pp | 67% |
| −100 dBm | 40 m | 31.9 pp | +29.4 pp | 93% |

The direction and size of the finding hold in every setting. The greedy picks are largely
stable (67–100% of sites shared). In Kurukshetra the planning gain stays between 0.7 and
2.5 pp.

### Exp 6: Validation against Ookla speed tests (proxy)

The score is the share of tested tiles predicted covered (higher is better). Empty populated
tiles are weak negatives, so their predicted-covered share is reported separately.

| Region | Model | Tested-tile recall | Empty populated tiles predicted covered |
|---|---|---|---|
| Shimla | Hata | 48.3% (n = 658) | 54.3% (n = 2,470) |
| Shimla | terrain | 20.5% | 26.1% |
| Kurukshetra | Hata | 77.0% (n = 783) | 66.1% (n = 8,319) |
| Kurukshetra | terrain | 66.4% | 56.4% |

**How to read this honestly.** The towers are synthetic, so this mostly measures how far the
synthetic network is from the real one, which has far more sites. That is why both models
have low recall in Shimla. The terrain model is the more conservative of the two: lower
recall, but also fewer predicted-covered empty tiles. This experiment becomes meaningful once
real OpenCelliD sites are loaded, and the same function is the objective for Phase 2
calibration (§8).

## 6. Software

- `src/covergap`: config + `load_params`, region/grid, data layers, propagation
  (pathloss, terrain, coverage), optimize, evaluate, viz, pipeline.
- `scripts/s01..s05`: the pipeline stages.
- `app/streamlit_app.py`: a what-if explorer (number of towers, threshold, planning model).
- 112 unit tests, all passing. They include the hand values above, agreement between the
  three kernels, CELF = greedy, ILP ≥ greedy ≥ (1 − 1/e)·ILP, Ookla tile maths and the
  params hook.
- A full run (layers → coverage → placement → all experiments) for one district takes under
  a minute.

## 7. Limitations (stated up front)

- **Towers are synthetic** in this run. OpenCelliD positions are themselves estimates, sparse
  in remote areas, and pool all operators ("covered by any operator").
- **Downlink only.** In practice the uplink (about 23 dBm phones) often limits the cell edge.
  The stricter thresholds in Exp 5 partly cover this.
- **Coverage, not capacity.** Interference, SINR and load are not modelled.
- **Single dominant knife-edge** with no multi-edge (Deygout) diffraction. That underestimates
  loss behind several ridges, so terrain shadowing is if anything understated.
- **Fixed 10 dB clutter** and no land-cover map. The DEM is a surface model, so treetops act
  as terrain.
- **The plane-earth floor is an approximation** of ground reflection. Its effective height is
  measured against the receiver's ground, not the average terrain along the path.
- **Population is modelled** (WorldPop), not counted. The 200 m grid smooths narrow valleys.
- **Candidate sites may not be buildable** (forest land, slope, no road or power access).
- **No ground truth.** All numbers are comparisons between models and strategies, and Ookla is
  a proxy.

## 8. Future work

- **Phase 2: calibration from measurements.** Learn region-specific `clutter_loss_db`,
  `offset_db` and `k_factor` from Ookla tiles, and test whether parameters transfer between
  similar districts (k-NN on terrain and land-cover features, leave-one-region-out). The hook
  is already in place: Phase 2 only writes `params/<region>.yaml` and calls
  `score_against_ookla(region, params)`.
- Real OpenCelliD towers, split by operator (MNC).
- Deygout multi-edge diffraction, land-cover clutter (ESA WorldCover), slope and road filters
  for candidate sites, uplink budget, and a 100 m final run.

## 9. Reproduce

```
.venv/Scripts/python scripts/s00_download_data.py --district Shimla --download dem pop100m ookla --ookla-quarter 2025-Q3
.venv/Scripts/python scripts/s01_build_layers.py            # layers on the buffered grid
.venv/Scripts/python scripts/s02_existing_coverage.py       # coverage + gap maps, both models
.venv/Scripts/python scripts/s03_place_towers.py            # 15 greedy sites
.venv/Scripts/python scripts/s04_run_experiments.py         # Exp 1-6
.venv/Scripts/python scripts/s05_make_map.py                # reports/coverage_map_shimla.html
# any district: add --district "<name>" to every command
```
