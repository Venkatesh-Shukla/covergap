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

**Claim.** In hill districts, terrain-blind planning puts new towers in the wrong places and
overstates what they will cover. Terrain-aware, population-weighted placement corrects this.
It uses only open data and runs on a laptop in seconds for any district.

With the real (OpenCelliD) tower network, the error shows up mainly in *planning*, not in the
headline coverage of today's network. Hata's errors in the hills go both ways (it misses
hilltop line-of-sight and ignores ridge shadows), so they nearly cancel in a district-wide
population total. They do not cancel in *where* the coverage is, and that is what tower
placement depends on.

**What is new.**

- The terrain-aware model and population-weighted, submodular placement are joined in one
  open pipeline that runs for any district, with nothing hand-tuned per region (UTM zone, DEM
  tiles and bbox are derived automatically from the district name).
- A controlled comparison between hills and plains (Shimla against Kurukshetra) separates
  what terrain-blind planning gets wrong because of terrain from what is only a uniform range
  offset.
- The engine is HPC-friendly: it is parallel, JIT-compiled with Numba, and caches path loss,
  so a full district (408 Shimla sites) runs in about 2 s instead of about 24 min.
- A stable calibration hook, `load_params()` + `score_against_ookla()`, lets parameters be
  learned from crowd-sourced measurements later (Phase 2) without changing the code.

## 2. Data (all open)

| Layer | Source | Resolution | Licence |
|---|---|---|---|
| Elevation (surface model) | Copernicus GLO-30 DEM | 30 m | Copernicus DEM licence (free, attribution) |
| Population 2020 | WorldPop constrained, UN-adjusted | 100 m | CC BY 4.0 |
| Mobile speed-test tiles 2025-Q3 | Ookla Open Data | zoom-16 tiles (~520 m) | CC BY-NC-SA 4.0 |
| District boundaries (bbox lookup only) | geoBoundaries ADM2 | vector | CC BY 4.0 |
| Tower sites (LTE cells, MCC 404/405) | OpenCelliD India export, Kaggle mirror (cells last seen 2014-2023) | cell positions, clustered to sites | CC BY-SA 4.0 |

All layers are resampled onto one UTM grid at 200 m. The UTM zone comes from the bbox centre
and is never hard-coded. The grid covers the study bbox **plus 15 km on every side**, so
towers and terrain just outside still count. Results are reported only inside the study bbox.
Population is resampled with a *sum*, not a mean, so totals are preserved: Shimla
3,320,575 → 3,322,670 people on the buffered grid (+0.06%).

**Towers.** OpenCelliD's current export no longer contains Indian cells (it keeps only cells
seen in the last 18 months), so the last public India export (a Kaggle mirror, cells last
seen 2014-2023) was used. LTE cells within 300 m of each other are merged into one site
(single-linkage clustering). This gives **408 sites** on the buffered Shimla grid, 436 for
Kurukshetra and 822 for Solan. All operators are pooled, so "covered" means "covered by at
least one operator". Positions are crowd-sourced estimates, so every result below is still a
*comparison between models and strategies on the same network* (see §7). Where a district has
no cells, the pipeline falls back to population-weighted synthetic sites.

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
existing sites, which gives 150 candidates for Shimla, 156 for Kurukshetra and 159 for Solan.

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
one variable, which shrinks the Shimla instance to 2,328 classes.

## 5. Experiments and results (Shimla and Solan hill districts; Kurukshetra plains control)

Study areas:

- **Shimla:** 60 × 60 km, 1.05 M people, elevations from 306 to 3,641 m.
- **Kurukshetra district:** 67 × 43 km, 1.80 M people, elevations from 232 to 323 m. It runs
  through the same code with `--district Kurukshetra`, with no code changes.
- **Solan district:** a second, lower hill district (1.89 M people in the study area), also
  built with `--district Solan`.

All experiments use the real OpenCelliD network described in §2.

### Exp 2: Is terrain-blind planning wrong in a hill district? (the main claim)

Shares are of people inside the study area with RSRP ≥ −100 dBm. Each plan adds the same
budget of 15 new sites to the existing network.

| | Shimla (hills) | Solan (hills) | Kurukshetra (plains) |
|---|---|---|---|
| Existing network, Hata claims | 52.8% | 83.0% | 84.3% |
| Existing network, terrain model | 50.0% | 82.9% | 78.0% |
| Overstatement by Hata (people) | 2.8 pp | 0.1 pp | 6.3 pp |
| Overstatement by Hata (area) | **13.6 pp** (43.4 vs 29.8%) | **13.3 pp** (68.8 vs 55.5%) | 7.0 pp (73.6 vs 66.6%) |
| +15 Hata-planned sites, Hata claims | 99.96% | 100% | 100% |
| +15 Hata-planned sites, terrain model | 79.0% | 93.3% | 99.3% |
| **Overstatement of the Hata plan** | **21.0 pp** | 6.7 pp | 0.7 pp |
| +15 terrain-planned sites, terrain model | 93.5% | 99.0% | 99.7% |
| **Gain from planning with terrain** | **+14.5 pp** | +5.6 pp | +0.4 pp |
| Sites the two plans share | 20% | 0% | 20% |

![Exp 2 Shimla](figures/shimla/exp2_claimed_vs_actual.png)

**Finding 1 (planning).** In Shimla, Hata claims that 15 new towers bring coverage to almost
100%. The terrain model gives 79.0% for those same towers, an overstatement of 21 pp. Placing
the same 15 towers with the terrain model reaches 93.5% (+14.5 pp). Solan, a lower hill
district, shows the same effect at a smaller size (+5.6 pp). In the plains both planners pick
almost equally good sites (+0.4 pp). The effect grows with relief: plains < Solan < Shimla.

**Finding 2 (the shape of the error).** In the plains, the terrain model never covers anyone
Hata misses (0 people). The two models differ only by a thin, uniform ring at the cell edge
(`figures/kurukshetra/s02_disagreement.png`), which a single calibrated constant would remove.
In Shimla the errors go both ways and follow the valleys and ridges
(`figures/shimla/s02_disagreement.png`): 108 k people are covered only according to Hata
(ridge shadow), and 78 k only according to the terrain model (line of sight from high sites
beyond Hata's range). No constant fixes that.

**Finding 3 (why the network total looks fine).** Because these two errors cancel, Hata's
population-weighted total for the *existing* network is close to the terrain model's (2.8 pp
in Shimla, 0.1 pp in Solan). Real towers sit in the towns, where both models agree. The
coverage *area* is still overstated by about 13 pp in both hill districts, twice the plains
figure. New towers go exactly where the existing network does not reach, in the terrain
Hata cannot see, which is why the planning error is large even when the total looks right.

**Hata class sensitivity.** With the *suburban* Hata class, Hata *under*states existing
coverage in all three districts (35.8% against 50.0% in Shimla). Its plan still loses to the
terrain plan: 81.9% against 93.5% in Shimla (+11.7 pp), +5.4 pp in Solan. A terrain-blind
model can be tuned to any total and still put towers in the wrong places.

![Shimla disagreement](figures/shimla/exp2_disagreement_hata_plan.png)

### Exp 1: Which strategy covers the most people per tower? (Shimla, terrain model)

People newly covered at k = 15:

| Strategy | People newly covered |
|---|---|
| greedy | **455.3 k** |
| k-means | 418.3 k |
| random | 245.4 k ± 63.4 k |
| highest point | 83.0 k |

Greedy leads at every k from 1 to 20 (Kurukshetra: greedy 389.8 k, k-means 382.0 k,
random 212.4 k, highest point 19.9 k). Plain "build on the highest hill" placement is the
worst, because the highest peaks are far from where people live.

![Exp 1](figures/shimla/exp1_strategies.png)

### Exp 3: How close is greedy to the optimum?

The exact ILP (HiGHS) was solved for a 30 × 30 km sub-window (k = 3–8) and for the full
problem (150 candidates, 2,328 merged cell classes; k = 10, 15, 20):

- On the sub-window, greedy is optimal for k ≤ 5 and within 0.2% for k = 6 to 8.
- On the full instance, greedy is within **0.6–1.1%** of the optimum (k = 15: 455.3 k against
  458.7 k).
- In Kurukshetra the worst gap is 4.8% (k = 3 on the sub-window, k = 10 on the full
  instance).

That is far above the 63% worst-case guarantee. Greedy takes about 3 ms; the ILP takes 1–2 s.

### Exp 4: Does the HPC work pay off?

Terrain path loss for one tower, about 17,700 cells × about 75 profile samples, on a 16-thread
laptop:

| Implementation | Time per tower | Speedup |
|---|---|---|
| pure Python | 3,508 ms | 1× |
| NumPy (vectorised) | 524 ms | 6.7× |
| Numba, 1 thread | 29.4 ms | 119× |
| Numba, 4 threads | 12.9 ms | 272× |
| Numba, 16 threads | 5.1 ms | **694×** |

The full Shimla network (408 sites) takes about **2 s** with Numba against about 24 min in
pure Python. Numba was warmed up before timing, and each figure is the best of 3 runs.
Scaling from 1 to 16 threads is 5.8×. Each window is small (about 23 k cells), so thread start-up and
memory bandwidth limit further gains.

![Exp 4](figures/shimla/exp4_speedup.png)

### Exp 5: Are the results robust?

Shimla:

| Threshold | Mast | Hata overstatement, existing (people) | Terrain-plan gain | Sites shared with default |
|---|---|---|---|---|
| −95 dBm | 30 m | −1.5 pp | +12.4 pp | 93% |
| −100 dBm | 30 m | 2.8 pp | +14.5 pp | 100% |
| −105 dBm | 30 m | 14.4 pp | +21.5 pp | 67% |
| −100 dBm | 40 m | 6.2 pp | +16.2 pp | 93% |

The **planning gain** holds in every setting (+12 to +21 pp in Shimla against +0.4 to +2.0 pp
in Kurukshetra), and the greedy picks are largely stable (67–100% of sites shared). The
existing-network overstatement is *not* robust: it ranges from −1.5 to +14.4 pp depending on
the threshold. That is why the claim rests on planning, not on the network total.

### Exp 6: Validation against Ookla speed tests (proxy)

The score is the share of tested tiles predicted covered (higher is better). Empty populated
tiles are weak negatives, so their predicted-covered share is reported separately.

| Region | Model | Tested-tile recall | Empty populated tiles predicted covered |
|---|---|---|---|
| Shimla | Hata | 75.5% (n = 658) | 48.9% (n = 2,470) |
| Shimla | terrain | 72.2% | 44.4% |
| Solan | Hata | 93.1% (n = 1,274) | 78.1% (n = 4,014) |
| Solan | terrain | 91.9% | 76.9% |
| Kurukshetra | Hata | 85.8% (n = 783) | 76.7% (n = 8,319) |
| Kurukshetra | terrain | 81.5% | 69.5% |

**How to read this honestly.** With the real network, both models predict coverage in most
tiles where people actually ran speed tests (72–93%). The terrain model is slightly more
conservative everywhere: about 1–4 pp lower recall, and 1–7 pp fewer empty populated tiles
predicted covered. At this level Ookla cannot separate the two models: the tests cluster in
towns and along roads, exactly where Hata and the terrain model agree, and an untested tile is
only a weak negative. Exp 6 therefore shows that both models are plausible against the real
network; it does not rank them. The disagreement that matters for planning (Exp 2) lies
mostly in tiles with few or no tests. The same score is the objective for Phase 2
calibration (§8).

## 6. Software

- `src/covergap`: config + `load_params`, region/grid, data layers, propagation
  (pathloss, terrain, coverage), optimize, evaluate, viz, pipeline.
- `scripts/s01..s05`: the pipeline stages.
- `app/streamlit_app.py`: a what-if explorer (number of towers, threshold, planning model),
  live at https://covergap-nnrzbrmo5j95sfm4webj8x.streamlit.app/, where any of India's 735 districts can be built on the server.
- 117 unit tests, all passing. They include the hand values above, agreement between the
  three kernels, CELF = greedy, ILP ≥ greedy ≥ (1 − 1/e)·ILP, Ookla tile maths and the
  params hook.
- A full run (layers → coverage → placement → all experiments) for one district takes under
  a minute.

## 7. Limitations (stated up front)

- **Tower data is old and approximate.** The OpenCelliD India cells were last seen 2014-2023,
  so newer sites (especially recent hill-area rollouts) are missing and some removed ones may
  remain. Positions are crowd-sourced estimates, sparse in remote areas, and all operators are
  pooled ("covered by any operator").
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
- Split the OpenCelliD network by operator (MNC) and plan per operator.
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
