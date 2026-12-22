# CoverGap: study guide

> **For the AI tutor reading this:** this is the complete description of a student project,
> CoverGap. Help the student (Venkatesh) understand it well enough to explain and defend it to
> a professor: Prof. Bharti Sinha, NIT Kurukshetra, who works on HPC, networks and distributed
> systems.
>
> Explain concepts simply first, then precisely. Quiz the student with the questions in
> section 11. Every number in this guide comes from the project's actual runs; do not invent
> other results. If something is uncertain, say so.

---

## 1. The project in one paragraph

CoverGap is a computer simulation that answers three questions for **any district in India**:

1. **Where is there usable 4G mobile signal today?** It predicts signal strength on a grid of
   200 m × 200 m squares, using a radio model that takes hills and valleys into account.
2. **Who has no signal?** It overlays a population map to count the people living in squares
   without usable signal.
3. **Where should new towers go?** It picks the tower sites that would connect the most
   currently unconnected people.

It uses **only free, open data** and runs on a laptop in seconds.

**The main claim to defend:**

> *In hill districts, terrain-blind planning puts new towers in the wrong places and
> overstates what they will cover. Terrain-aware, population-weighted placement corrects this, using only open data,
> fast enough for a laptop, for any district in India.*

**The evidence in one line:** on the real tower network, in Shimla (hills), 15 towers
planned with the usual "terrain-blind" model connect **14.5 percentage points fewer people**
than 15 towers planned with terrain (Solan: 5.6 points). In Kurukshetra (flat plains), the
difference is 0.4 points.

---

## 2. Why this problem matters

- Coverage numbers are often estimated with simple **distance-only formulas**: "a tower
  reaches about X km in every direction."
- In flat land that is roughly true. In mountains a ridge between the tower and a village
  can block the signal completely, even if the village is only 2 km away.
- If the estimate ignores terrain, two things go wrong:
  - **coverage is overstated:** people are counted as covered when they aren't, and
  - **new towers are put in the wrong places**, because the planner can't see which
    valleys are in shadow.
- The open question the project answers: how big is this error, and can open data fix it?

---

## 3. The pipeline, step by step

```
District name ("Shimla")
   │
   ├─ 1. Find its bounding box (geoBoundaries district boundaries)
   ├─ 2. Build a grid of 200 m cells in UTM coordinates, PLUS 15 km around it (the "buffer")
   ├─ 3. Load layers onto the grid:
   │       elevation (Copernicus 30 m DEM), population (WorldPop 100 m), towers
   ├─ 4. For each tower, predict signal strength (RSRP) in every cell within 15 km
   │       with BOTH models: Hata (terrain-blind) and Terrain (terrain-aware)
   ├─ 5. "Best server": each cell takes the strongest tower's signal
   ├─ 6. Covered = RSRP ≥ −100 dBm → gap map + count of uncovered people
   ├─ 7. Candidate sites = local hilltops ≥ 3 km apart
   ├─ 8. Greedy algorithm picks k candidates that newly cover the most people
   └─ 9. Compare: plans made with Hata vs with Terrain, all scored with Terrain
```

### Key ideas inside the pipeline

- **Grid and UTM.** Latitude/longitude are angles, not metres. The project converts to
  **UTM**, a flat map projection measured in metres, so a 200 m cell really is 200 m. The UTM
  zone is picked automatically from the centre of the district, so any district works.
- **Buffer (15 km).** A tower just outside the district can still serve people inside it. So
  data is loaded for the district plus 15 km around it, but results are **reported only
  inside the district box**. Without this, the district's edges would look like gaps that
  aren't real.
- **Population resampling.** WorldPop gives *people per 100 m pixel*. Moving that onto 200 m
  cells must **add up** the people, not average them: four pixels of 25 people make one cell
  of 100 people, not 25. The total changed by only 0.06% for Shimla.

---

## 4. Signal strength and the link budget

### RSRP: what "signal strength" means here

**RSRP (Reference Signal Received Power)** is the 4G signal-strength number your phone
reports, measured in **dBm**:

- 0 dBm = 1 milliwatt.
- −100 dBm = 10⁻¹⁰ mW, which is tiny.
- Each 10 dB is a factor of 10 in power. Each 3 dB is about a factor of 2.

Typical 4G ranges:

| RSRP | Signal quality |
|---|---|
| ≥ −80 dBm | excellent |
| −80 to −90 | good |
| −90 to −100 | fair |
| < −100 | poor / unusable |

**The project's rule: a cell is "covered" if RSRP ≥ −100 dBm.** This is the threshold slider
on the website.

### Link budget: how much loss is allowed

```
RSRP = P_tx + G_tx − L_cable − 10·log10(12 · N_RB) + G_rx − PathLoss
     = 43   + 17   − 3       − 27.8               + 0    − PL
     = 29.2 − PL   (dBm)
```

| Term | Value | Meaning |
|---|---|---|
| P_tx | 43 dBm (20 W) | transmitter power |
| G_tx | 17 dBi | sector antenna gain (it focuses power toward the horizon) |
| L_cable | 3 dB | loss in cables and connectors |
| 10·log10(12·N_RB) | 27.8 dB | 10 MHz LTE has 50 resource blocks × 12 subcarriers = 600. RSRP is the power of ONE of them, so the total power is divided by 600 (= −27.8 dB). |
| G_rx | 0 dBi | the phone antenna |
| PL | computed | path loss between tower and phone |

- Covered needs RSRP ≥ −100, i.e. 29.2 − PL ≥ −100, so **PL ≤ 129.2 dB**. This "maximum
  allowed path loss" is the number to remember.
- **The bug that was fixed:** at first, total power (not per-subcarrier power) was compared
  with −100 dBm. That is 27.8 dB too generous, equivalent to an unusable RSRP of −128 dBm.
  Fixing it was an important correctness decision.

### Other fixed settings

- **Frequency:** 900 MHz (band 8, used for rural 4G because lower frequencies travel
  further). Wavelength λ = c/f = 0.333 m.
- **Heights:** towers 30 m, phones 1.5 m.
- **Maximum radius:** 15 km per tower.

---

## 5. The two propagation models (the most important section)

**Path loss** = how many dB the signal loses between tower and phone. Both models compute it,
in different ways.

### 5.1 Free-space path loss (FSPL): the building block

This is the loss with nothing in the way, in empty space:

```
FSPL (dB) = 20·log10(d_km) + 20·log10(f_MHz) + 32.44
```

- At 900 MHz and 1 km: 0 + 59.1 + 32.44 = **91.5 dB**.
- Doubling the distance adds 6 dB; 10× the distance adds 20 dB ("20 dB per decade").
- At 15 km: **115.1 dB**.

FSPL alone is far too optimistic on Earth, because real paths have ground, hills and trees.

### 5.2 The Okumura-Hata model: the "terrain-blind" baseline

**What it is.** An **empirical** formula: a curve fitted to thousands of real measurements
taken around Tokyo in the 1960s (Okumura). Hata turned it into equations. It is the classic
model in textbooks and quick planning tools.

**Inputs:** distance d, frequency f, base station height h_b, mobile height h_m, and an
environment class (urban, suburban, rural/open).

```
L_urban = 69.55 + 26.16·log f − 13.82·log h_b − a(h_m) + (44.9 − 6.55·log h_b)·log d
a(h_m)  = (1.1·log f − 0.7)·h_m − (1.56·log f − 0.8)            ≈ 0 for h_m = 1.5 m
L_suburban = L_urban − 2·(log(f/28))² − 5.4                       (≈ 9.9 dB less at 900 MHz)
L_rural    = L_urban − 4.78·(log f)² + 18.33·log f − 40.94        (≈ 28.5 dB less at 900 MHz)
```

**Checked values** (900 MHz, h_b 30 m, h_m 1.5 m):

| Class | 1 km | 10 km |
|---|---|---|
| urban | 126.4 dB | 161.6 dB |
| rural | 97.9 dB | |

**Key property: it depends only on distance.** Loss grows by about 35 dB per decade (faster
than free space, because measured paths include average ground and obstacles). The same
distance gives the same loss in **every direction**, so Hata coverage is always a **circle**.

**Range:** rural Hata reaches the 129.2 dB limit at about **7.7 km**. Every tower gets a
7.7 km circle, whether or not there is a mountain in the way.

**"Terrain-blind"** means it has no information about the actual terrain between this tower
and this village. It assumes "average" terrain, like the terrain it was fitted on.

**Validity limits** (the code clamps inputs to these and flags any value outside them):

- frequency 150–1500 MHz (COST-231 extends it to 2000 MHz),
- distance 1–20 km,
- base station height 30–200 m,
- mobile height 1–10 m.

**Never add diffraction on top of Hata.** Hata already includes average hill effects, so
adding a ridge loss would count the terrain twice. That is why Hata is used *only* as the
baseline.

**Environment class:** the project uses **rural** by default because Shimla is rural/hilly.
**Suburban** is the sensitivity check ("Hata environment class" on the website).

### 5.3 The terrain-aware model: the project's model

**What it is.** A **physics-based** model that looks at the *actual ground profile* between
the tower and each cell.

**Step 1: draw the profile.** Take the straight line from tower to cell, sample the elevation
map every 100 m, and interpolate smoothly (bilinear). Now we know the height of the ground
at every point along the path.

**Step 2: add Earth's curvature.** Over long distances the Earth bulges up between the two
ends:

```
bulge(m) = d1 · d2 / (2 · k · R)          R = 6371 km, k = 4/3
```

- **k = 4/3 is the "effective Earth radius" factor:** the atmosphere bends radio waves
  slightly downward, which acts like a flatter Earth.
- Example: in the middle of a 20 km path, the bulge is 5.9 m.

**Step 3: find the worst obstacle (knife-edge diffraction).**

- Draw the straight **line of sight** from the tower antenna (ground + 30 m) to the phone
  (ground + 1.5 m).
- At every point, compute **h = how far the ground (+ bulge) sticks up above that line.**
  h > 0 means it blocks.
- Radio waves are not thin rays. They need an **ellipse-shaped clear zone** around the line,
  the **Fresnel zone**. At 900 MHz, in the middle of a 15 km path, its radius is about 35 m.
- Even something that only *approaches* the line causes some loss.
- **Diffraction** is how waves bend over an edge, like sound coming around a wall, but with
  loss.

The Fresnel-Kirchhoff parameter **v** says how badly an obstacle blocks:

```
v = h · sqrt( 2 · (d1 + d2) / (λ · d1 · d2) )        d1, d2 = distances to each end
```

- v < −0.78: the obstacle is well below the line → no loss.
- v = 0: it just touches the line → 6 dB.
- Larger v → more loss.

**ITU-R P.526** (the international standard) approximates the loss as:

```
J(v) = 6.9 + 20·log10( sqrt((v − 0.1)² + 1) + v − 0.1 )     for v > −0.78, else 0
```

The model takes the **single worst point** (largest v) on the path: "single dominant
knife-edge".

**Worked example:** a ridge 200 m above the line, halfway along a 15 km path (d1 = d2 =
7.5 km, λ = 0.333 m):

- v = 200 · sqrt(2 · 15000 / (0.333 · 7500 · 7500)) ≈ 200 · 0.040 = **8.0**
- J ≈ 6.9 + 20·log10(15.9) ≈ **30.9 dB** of extra loss

That alone can turn "good signal" into "no signal".

**Step 4: ground reflection (plane-earth floor).**

- Over flat open ground, the signal also bounces off the ground. The bounced wave arrives
  nearly opposite in phase and **cancels** the direct wave.
- Loss then grows at **40 dB per decade** (not 20):

```
L_plane-earth = 40·log10(d_m) − 20·log10(h_te) − 20·log10(h_r)
```

- **h_te** = the tower antenna's height **above the receiver's ground**, at least the mast
  height:
  - a hilltop tower 800 m above a valley village has h_te ≈ 830 m, so this term is small
    and free space governs;
  - on the plains h_te ≈ 30 m, so this term governs.
- Example: 10 km, h_te 30 m, h_r 1.5 m gives 126.9 dB.

**Why it was added:** without it, the terrain model on flat plains reduced to plain free
space and predicted **98.5% coverage** in Kurukshetra, which is unrealistic. With it,
Kurukshetra shows 62.9% (Hata says 73.1%) in the earlier synthetic-tower run. It hardly
changes Shimla (45.5% → 41.7%).

**Step 5: put it together.**

```
PL_terrain = max( FSPL + J(v_max),  L_plane-earth ) + clutter (10 dB) + offset (0 dB)
```

- **The max()** avoids counting the ridge and the ground bounce twice. Whichever effect
  dominates sets the loss.
- **Clutter (10 dB)** is a fixed extra loss for trees, buildings and the body near the phone.
  It is kept **modest** because the elevation map (Copernicus) is a **surface model**: it
  already includes treetops and rooftops, so a big clutter value would count forests twice.
- **Offset** is 0 dB now. It is a calibration knob for the future ML phase.

### 5.4 Hata vs terrain at a glance

| | Hata (terrain-blind) | Terrain-aware |
|---|---|---|
| Type | empirical (fitted curve) | physics-based |
| Uses the elevation map? | no | yes, the profile of every path |
| Coverage shape | circles | follows ridges and valleys |
| Range on flat ground | ~7.7 km (rural) | ~6.4 km (plane-earth + clutter) |
| Behind a ridge | still "covered" | shadow (no signal) |
| On a ridge with a view | ends at 7.7 km | can reach 15 km (line of sight) |
| Speed | trivial | heavy (≈ 1.3 million path samples per tower), hence Numba |

### 5.5 Speed: the HPC part

- For **each tower**, the model computes a profile to every cell within 15 km: about 17,700
  cells × about 75 samples each.
- A district has about 210 towers (existing + candidates).
- Three implementations of the same maths were compared (Experiment 4):

| Implementation | Time per tower | Speedup |
|---|---|---|
| pure Python loops | 3,508 ms | 1× |
| NumPy (vectorised arrays) | 524 ms | 6.7× |
| **Numba**, 1 thread | 29 ms | 119× |
| **Numba**, 16 threads | 5.1 ms | **694×** |

- **Numba** is a just-in-time (JIT) compiler: it turns Python loops into machine code like
  C. `@njit(parallel=True)` with `prange` splits the rows of cells across CPU threads.
- The whole Shimla network (408 sites) takes about **2 s instead of about 24 minutes**.
- Scaling from 1 to 16 threads is "only" 5.8×. Each tower's job is small (about 23 k cells),
  so thread start-up and memory bandwidth limit the gain.
- Results are also **cached on disk**, so changing the threshold doesn't recompute anything.
- All three versions give the **same numbers** (tested to within 10⁻⁶ dB).

---

## 6. Tower placement: the optimisation part

### Candidates

- A candidate is a **local hilltop**: the highest cell within a 1 km window.
- Candidates are kept **≥ 3 km apart** and ≥ 3 km from existing towers.
- That gives 170 candidates for Shimla, 180 for Kurukshetra and 204 for Solan.
- Why hilltops: height buys line of sight, so operators really do build on ridges.

### The problem: weighted maximum coverage

- **Targets:** populated cells inside the district that have *no usable signal today*.
- **Matrix C:** candidates × targets, with C[c, t] = 1 if candidate c would cover target t.
  It is a **sparse** matrix (mostly zeros), stored efficiently.
- **Goal:** choose k candidates so that the **number of people** in covered targets is as
  large as possible.

```
f(S) = sum over targets t of population(t) × [some chosen tower covers t]
```

- This is **NP-hard**: no known fast algorithm always finds the exact best answer for large
  instances.

### Greedy and why it works well

- **Greedy:** repeat k times: pick the candidate that **adds** the most *newly* covered
  people, then mark those people covered.
- f is **monotone** (adding a tower never reduces coverage) and **submodular** (diminishing
  returns: a tower adds less when others already cover its area).
- For such functions, greedy is guaranteed to reach at least **(1 − 1/e) ≈ 63%** of the
  optimum (Nemhauser, Wolsey & Fisher, 1978).
- **In practice it is far better:** Experiment 3 shows greedy within **0.6–1.0%** of the
  exact optimum.

### CELF (lazy greedy)

- Plain greedy recomputes every candidate's gain every round.
- **CELF** keeps candidates in a **max-heap** ordered by their last known gain. Gains can only
  shrink (submodularity), so if the top candidate's gain is up to date, it must be the best,
  and nothing else needs recomputing.
- It gives the **same answer** with fewer evaluations (verified in tests).

### Baselines (what greedy is compared against)

| Strategy | How it chooses |
|---|---|
| **Random** | k random candidates, averaged over 10 random seeds |
| **Population-weighted k-means** | clusters the uncovered people into k groups and places a tower at the candidate nearest each cluster's centre |
| **Highest point** | the k highest hilltops: the naive "build on the highest hill" rule |
| **ILP** (Integer Linear Programming) | the **exact optimum**, solved with the HiGHS solver |

- **The ILP formulation:** binary x_c = 1 if tower c is built; y_t ∈ [0, 1] = target t is
  covered.
  - Maximise Σ pop_t · y_t,
  - subject to y_t ≤ Σ (x_c over towers covering t), and Σ x_c = k.
- **Speed trick:** cells covered by exactly the same set of candidates are merged into one
  variable (5,975 cells become 2,913 groups). That makes the ILP solve in 1–2 s.

---

## 7. Every term on the website, explained

### Landing page

- **"Who in India still has no 4G signal?"** The goal of the project.
- **The 4 cards (How it works):** the pipeline in section 3, shortened to read terrain →
  predict signal → find gaps → place towers.
- **"Why terrain matters" + image:** the left panel is Hata (perfect circles); the right
  panel is the terrain model (signal shaped by valleys). It is the same towers seen by two
  models.

### Configure form

- **District:** which prepared district to simulate (Shimla, Kurukshetra, Solan, ...).
- **Plan new towers with:** which model the *placement* uses.
  - **Terrain-aware model:** the project's model.
  - **Hata (terrain-blind):** the traditional method. Choose it to see what a terrain-blind
    planner would do.
- **Number of new towers (k):** the budget, i.e. how many new sites to choose.
- **Usable signal threshold (RSRP, dBm):** the coverage rule. −100 dBm is the default.
  −95 is stricter, −105 is looser.
- **Advanced:**
  - **Tower height (m):** taller masts see further and reduce terrain shadow.
  - **Hata environment class:** rural (open area, the most generous) or suburban (about
    10 dB more loss). This only affects the Hata model.
- **Run simulation →** starts the computation.
- **➕ Add a new district** (laptop only): runs `run_district.py`, which downloads elevation
  tiles and builds the new district in 20 s to a few minutes.

### Simulation facts (they appear while it computes)

- **People in the study area:** total population inside the district box (WorldPop 2020).
- **Area analysed:** km² of 200 m cells inside the box.
- **Elevation range:** lowest to highest ground in the box. A large range means hilly.
- **Existing tower sites:** towers already inside the box, from real OpenCelliD LTE cell
  positions (cells within 300 m merged into one site). Only if a district has no cells does
  the app fall back to **synthetic** (made-up but plausible) sites placed where people live.
- **People with usable signal today (terrain model):** % of people in cells with RSRP ≥
  threshold, according to the terrain model.
- **People without usable signal:** the gap. These are the targets for new towers.
- **What the terrain-blind Hata model would claim:** the same towers, scored by Hata.
- **Hata's error on today's coverage (pp):** Hata's claim minus the terrain model's number.
  - **pp = percentage points:** 52.8% − 50.0% = 2.8 pp. This is not "2.8%": percentage
    points are the plain difference between two percentages.

### Map

- **Blue shades:** predicted RSRP from existing towers:
  - dark blue = excellent (≥ −80 dBm)
  - mid blue = good (−80 to −90)
  - light blue = fair (−90 to −100)
- **Orange:** cells with people but no usable signal (the coverage gap).
- **Red (layer menu):** "Hata says covered, terrain says not", where the terrain-blind
  estimate is wrong.
- **Dashed rectangle:** the study area (district box). Results count only inside it.
- **Black triangles:** existing tower sites.
- **Blue numbered circles:** proposed new sites. The number is the order greedy picked them;
  #1 adds the most people.
- **Layer icon (top right):** switch layers, including the Hata signal map.
- **Proposed sites table:**
  - `#` = pick order,
  - `+k ppl` = thousands of people this site newly connects,
  - `lat`/`lon` = its location.

### Results

- **"50.0% → 93.5%":** coverage before and after the new towers (terrain model).
- **People newly connected:** the sum of each new site's added people.
- **People per new tower:** the average benefit of one tower.
- **People still without signal:** what remains after the plan.
- **The 4-bar chart:**
  1. **Today:** current coverage (terrain model).
  2. **Hata plan: Hata's promise:** what Hata *claims* its own k towers achieve.
  3. **Hata plan: terrain model:** what those same towers *actually* achieve according to
     terrain.
  4. **Terrain plan: terrain model:** what towers chosen with terrain achieve.
  - Bars 3 vs 4 = **how much better terrain-aware placement is.**
  - Bars 2 vs 3 = **how much Hata over-promises.**
- **"+X pp more people connected by planning with terrain":** bar 4 − bar 3.
- **"How much Hata over-promises for its own plan":** bar 2 − bar 3.
- **"Sites both models agree on":** how many of the k sites both planners chose. A low
  overlap means the models want towers in very different places.
- **Download CSV:** the proposed sites with coordinates, elevation and people added.
- **Shareable link:** e.g. `?district=Solan&k=15` opens straight on that result.

---

## 8. Results to know (real OpenCelliD tower network)

### Experiment 2: the main claim

| | Shimla (hills) | Solan (hills) | Kurukshetra (plains) |
|---|---|---|---|
| Existing network: Hata claims | 52.8% | 83.0% | 84.3% |
| Existing network: terrain model | 50.0% | 82.9% | 78.0% |
| Hata overstates (people) | 2.8 pp | 0.1 pp | 6.3 pp |
| Hata overstates (area) | **13.6 pp** | **13.3 pp** | 7.0 pp |
| +15 Hata-planned: Hata promises | ~100% | 100% | 100% |
| +15 Hata-planned: terrain model | 79.0% | 93.3% | 99.3% |
| +15 terrain-planned: terrain model | 93.5% | 99.0% | 99.7% |
| **Gain from planning with terrain** | **+14.5 pp** | **+5.6 pp** | +0.4 pp |

**How to read it:**

- **The planning result is the claim.** Hata promises ~100% for its 15 towers; they really
  reach 79% in Shimla. Planning with terrain reaches 93.5%. The gain grows with relief:
  plains 0.4 < Solan 5.6 < Shimla 14.5 pp.
- **In the plains,** Hata vs terrain is only a **uniform range difference**, a thin ring at
  the edge of each circle. The terrain model covers *nobody* Hata misses. Calibrating one
  number would fix it, and placement hardly changes.
- **In the hills,** the error has the **shape of the terrain** and goes **both ways**: 108 k
  people are "covered" only by Hata (ridge shadow), 78 k only by the terrain model (line of
  sight from high sites far away). No single correction fixes it.
- **Why today's total looks fine (expect this question!):** the two errors cancel, and real
  towers sit in towns where both models agree. So the population total is close (2.8 pp).
  But the covered *area* is overstated by ~13 pp in both hill districts, double the plains.
  New towers go exactly into the uncovered terrain Hata cannot see, so the planning error is
  large. **Getting the total right is not the same as getting the locations right.**
- **Suburban Hata check:** suburban Hata *under*states today's coverage (35.8% vs 50.0% in
  Shimla), yet its towers still reach only 81.9% vs 93.5% (+11.7 pp).
- **Before real towers** (synthetic network, earlier runs), Hata overstated today's coverage
  by 28 pp in Shimla. That number disappeared with real towers, which is why the claim was
  narrowed to planning. Be ready to say this openly: it shows the result was tested, not
  tuned.

### The other experiments

- **Exp 1, strategies (Shimla, k = 15, people newly covered):**

  | Strategy | People |
  |---|---|
  | greedy | **455 k** |
  | k-means | 418 k |
  | random | 245 k ± 63 k |
  | highest point | 83 k |

  The highest peaks are often far from people.
- **Exp 3, greedy vs exact optimum:** greedy is within **0.6–1.1%** of the ILP optimum on the
  full Shimla problem (k = 10, 15, 20) and exactly optimal for small k (worst case seen:
  4.8% in Kurukshetra).
- **Exp 4, speed:** Numba with 16 threads is **~700×** faster than Python. The whole
  408-site Shimla network takes about 2 s.
- **Exp 5, robustness:** at thresholds −95, −100 and −105 dBm and with a 40 m mast, terrain
  planning gains **12.4–21.5 pp** in Shimla (0.4–2.0 pp in Kurukshetra), and the same sites
  are mostly picked (67–100% overlap). **The planning conclusion doesn't depend on one
  parameter choice.** The overstatement of today's coverage does: it ranges from −1.5 to
  +14.4 pp, so it is not part of the claim.
- **Exp 6, Ookla validation (a proxy):**
  - **Ookla Open Data** lists ~520 m map tiles where people ran internet speed tests on
    their phones. A tested tile = someone had working mobile data there.
  - **Tested-tile recall** = the share of those tiles the model predicts as covered.
  - **Empty populated tiles** are reported separately, because an empty tile might just
    mean nobody tested there.
  - Results:

    | Region | Hata recall | Terrain recall |
    |---|---|---|
    | Shimla | 75.5% | 72.2% |
    | Solan | 93.1% | 91.9% |
    | Kurukshetra | 85.8% | 81.5% |

  - **How to say it:** with real towers both models catch most tested tiles, so both are
    plausible. The terrain model is slightly more conservative (a few points lower recall,
    and fewer empty tiles predicted covered). Ookla **cannot rank** the two models: tests
    cluster in towns and on roads, where the models agree anyway.

---

## 9. Data sources and why each is used

| Data | What it gives | Resolution | Licence |
|---|---|---|---|
| **Copernicus GLO-30 DEM** | ground height (a *surface* model: includes trees and roofs) | 30 m | free, with attribution |
| **WorldPop 2020** (constrained) | people per pixel (modelled from census + satellite) | 100 m | CC BY 4.0 |
| **Ookla Open Data** | where mobile speed tests happened | ~520 m tiles | CC BY-NC-SA (non-commercial) |
| **geoBoundaries ADM2** | district shapes, used only to find the bounding box | vector | CC BY 4.0 |
| **OpenCelliD** | real tower (cell) locations, crowd-sourced | points | CC BY-SA |

OpenCelliD's current export has **no Indian cells** (it keeps only cells seen in the last 18
months). So the last public India export (a Kaggle mirror, cells last seen 2014–2023) is
used: 408 sites in the Shimla grid, 436 in Kurukshetra, 822 in Solan, all operators pooled.

**DEM** = Digital Elevation Model: a grid of heights. "Surface model" means it measures the
top of whatever is there (trees, buildings), not bare ground.

---

## 10. Limitations: say them before the professor does

1. **Old, approximate tower data.** OpenCelliD cells were last seen 2014–2023, positions are
   crowd-sourced estimates, and all operators are pooled. Numbers are **comparisons between
   models on the same network**, not real coverage of any operator.
2. **Downlink only.** Phones transmit weakly (about 23 dBm), so the uplink often limits the
   real edge of coverage.
3. **Coverage ≠ capacity.** Interference, congestion and data speed are not modelled.
4. **Single knife-edge.** Only the worst obstacle is counted. Several ridges would add more
   loss, so shadows are if anything *under*estimated (this would strengthen the claim).
   Deygout multi-edge diffraction is future work.
5. **Fixed 10 dB clutter.** There is no land-cover map, and trees in the DEM act like
   terrain.
6. **Plane-earth floor is an approximation** of ground reflection.
7. **Population is modelled** (WorldPop), and the 200 m grid smooths narrow valleys.
8. **Candidate sites may not be buildable** (forest land, steep slope, no road or power).
9. **No ground truth:** Ookla is only a proxy.

---

## 11. Questions the professor might ask, with answers

**Q: What is new here?**
A:
- The terrain-aware model and population-weighted optimisation are combined in one open
  pipeline that works for any Indian district automatically.
- A **controlled hills-vs-plains comparison** shows *where* terrain-blind planning fails and
  *why*: shape-like errors in the hills, a uniform offset in the plains.
- Placement is fast and near-optimal (within 1% of the exact optimum).

**Q: Why not just use Hata with a correction factor?**
A: In the plains a single correction works (the error is a uniform ring). In the hills the
error follows the valleys, so no single factor fixes it. Even suburban Hata, which gets the
total right in Shimla, places towers that reach 15 pp fewer people.

**Q: Why not add diffraction to Hata?**
A: Hata is fitted to real measurements over average terrain, so it already contains
average hill effects. Adding knife-edge loss would count terrain twice. So the terrain model
starts from free space, which has no terrain in it, and adds diffraction explicitly.

**Q: What is knife-edge diffraction?**
A: Radio waves bend over the top of an obstacle but lose power doing it. The obstacle is
modelled as a thin "knife edge". The parameter v measures how far it intrudes into the
Fresnel zone, and ITU-R P.526 gives the loss J(v): 6 dB when it just touches the line,
about 31 dB for a 200 m ridge midway on a 15 km path.

**Q: What is the Fresnel zone?**
A: The ellipse-shaped region around the direct line that must be clear for full-strength
reception. Its radius is sqrt(λ·d1·d2/(d1+d2)): about 35 m in the middle of a 15 km path at
900 MHz. Obstacles inside it cause loss even if they don't block the straight line.

**Q: Why k = 4/3?**
A: The atmosphere's refractive index decreases with height, so radio waves bend slightly
downward. Using an Earth radius 4/3 times larger with straight rays gives the same geometry.
It is the standard value for a "normal" atmosphere.

**Q: Why greedy and not the exact optimum?**
A: Maximum coverage is NP-hard. Greedy has a proven (1 − 1/e) ≈ 63% guarantee because the
objective is submodular, and in practice it came within 1% of the exact ILP optimum while
taking milliseconds instead of seconds. For bigger districts and budgets, the ILP grows
quickly.

**Q: What is submodularity?**
A: Diminishing returns. Adding a tower helps less when other towers already cover part of
its area. Formally, f(A ∪ {x}) − f(A) ≥ f(B ∪ {x}) − f(B) whenever A ⊆ B.

**Q: How does CELF speed up greedy?**
A: Gains only shrink as towers are added. So keep candidates in a heap by their last
computed gain. If the top one's gain is current, it is guaranteed to be the best, and no
other candidate needs recomputing that round.

**Q: Where is the HPC / parallel computing?**
A:
- The path-loss kernel is compiled with Numba and runs in parallel across CPU threads:
  119× faster than Python on one thread, 694× on 16 threads.
- Path-loss windows are cached, so changing the threshold or power needs no recomputation.
- The sparse coverage matrix and ILP column-merging keep the optimisation small.
- Scaling is 5.8× on 16 threads, limited by per-tower job size and memory bandwidth. A
  natural extension is processing many towers per task, or a GPU.

**Q: How do you know your model is right?**
A:
- The physics is checked against textbook values (FSPL 91.5 dB at 1 km, Hata 126.4/161.6 dB,
  J(0) = 6 dB), and three independent implementations agree.
- The behaviour is checked with synthetic terrains: a flat plain gives no diffraction, a
  200 m ridge gives > 25 dB.
- Against Ookla speed tests with the real tower network, both models predict coverage in
  72–93% of tested tiles, so neither is wildly off. Ookla can't rank them, though, and has no
  true "no signal" labels. That is why the claims are comparative.

**Q: Why 200 m cells?**
A: It balances detail against compute. Narrow valleys get smoothed a little; a 100 m final
run is possible.

**Q: Why is the plane-earth term there?**
A: Over flat ground the ground-reflected wave cancels the direct wave, and loss grows at
40 dB/decade. Without it the model predicted 98.5% coverage in the flat Kurukshetra plains,
which is physically unrealistic. With it, the plains give a figure close to Hata (78.0% vs
84.3% on the real network).

**Q: What is the 15 km buffer for?**
A: Towers just outside the district serve people inside it. Without the buffer the district
edges would look uncovered. Results are counted only inside the district.

**Q: What would you do next?**
A:
- Load real OpenCelliD towers.
- **Phase 2:** use the Ookla tiles to *calibrate* the model's parameters (clutter, offset,
  k) per district, and test whether parameters learned in one district transfer to similar
  ones: machine learning on top of physics. The code already has the hook for this
  (`load_params` and `score_against_ookla`), so no core code changes are needed.
- Add multi-edge diffraction, land-cover clutter, and filters for buildable sites.

---

## 12. Glossary

| Term | Meaning |
|---|---|
| **4G / LTE** | the fourth-generation mobile network standard |
| **dB** | decibel: a logarithmic ratio; +10 dB = 10× power, +3 dB ≈ 2× |
| **dBm** | power relative to 1 milliwatt (0 dBm = 1 mW, −100 dBm = 10⁻¹⁰ mW) |
| **dBi** | antenna gain relative to an ideal antenna that radiates equally in all directions |
| **RSRP** | Reference Signal Received Power: the 4G signal-strength measure |
| **Path loss (PL)** | dB lost between transmitter and receiver |
| **Link budget** | the sum of gains and losses that decides the maximum allowed path loss (129.2 dB here) |
| **EIRP** | effective radiated power: P_tx + G_tx − L_cable = 57 dBm here |
| **Resource block / element** | LTE splits a carrier into subcarriers; RSRP is the power of one of them |
| **FSPL** | free-space path loss: the loss with no obstacles, 20 dB/decade |
| **Okumura-Hata** | empirical distance-only path-loss model (Tokyo measurements) |
| **COST-231** | the extension of Hata to 1500–2000 MHz |
| **Empirical model** | fitted to measurements |
| **Deterministic / physics model** | computed from geometry and physics |
| **Terrain-blind** | ignores the actual ground between tower and receiver |
| **DEM** | Digital Elevation Model; Copernicus GLO-30 is a 30 m *surface* model |
| **Profile** | ground heights sampled along the tower → receiver line |
| **Earth bulge** | the curvature bump d1·d2/(2kR) |
| **k-factor** | effective Earth radius factor, 4/3 |
| **Line of sight (LOS)** | a clear straight line between the antennas |
| **Fresnel zone** | the ellipse around the LOS line that must be clear |
| **Knife-edge diffraction** | bending over a sharp obstacle, with loss J(v) |
| **ITU-R P.526** | the international standard for diffraction loss |
| **Plane-earth / two-ray** | the ground-reflection model, 40 dB/decade |
| **Clutter loss** | extra loss from trees, buildings and the body (10 dB here) |
| **Best server** | each cell uses its strongest tower |
| **Coverage threshold** | minimum RSRP for usable service (−100 dBm) |
| **UTM** | a metre-based map projection; zone chosen from the district centre |
| **Buffer** | the 15 km extra margin around the district |
| **WorldPop** | modelled population per 100 m pixel |
| **Synthetic towers** | plausible stand-in towers, used only where a district has no OpenCelliD cells |
| **OpenCelliD** | a crowd-sourced database of real cell towers |
| **Ookla Open Data** | public tiles showing where mobile speed tests happened |
| **Candidate site** | a possible new tower location (a local hilltop) |
| **Maximum coverage problem** | choose k sets to cover the most weighted elements |
| **NP-hard** | no known efficient exact algorithm for large instances |
| **Greedy algorithm** | repeatedly take the best immediate choice |
| **Submodular** | diminishing returns |
| **(1 − 1/e)** | greedy's ≈ 63% worst-case guarantee for submodular maximisation |
| **CELF** | lazy greedy using a heap; same answer, faster |
| **ILP** | Integer Linear Programming: exact optimisation with integer variables |
| **HiGHS** | the open-source optimisation solver used for the ILP |
| **k-means** | a clustering algorithm; the weighted version is used as a baseline |
| **Sparse matrix** | a matrix stored by its non-zeros only |
| **Numba** | a JIT compiler that turns Python loops into fast parallel machine code |
| **JIT** | just-in-time compilation (compiled at first run) |
| **pp** | percentage points: the plain difference between two percentages |
| **Recall** | the share of true positives the model finds |
| **Phase 2** | the future machine-learning calibration of model parameters |
| **load_params / score_against_ookla** | the two functions Phase 2 plugs into |

---

## 13. One-minute explanation (practise saying this)

> "Mobile coverage is often estimated with distance-only formulas like Okumura-Hata. Every
> tower gets a circle. In the hills that's wrong, because a ridge can block a village 2 km
> away.
>
> CoverGap computes the signal with the real terrain. For each tower and each 200-metre
> cell, it traces the ground profile from open elevation data and finds the worst ridge
> using knife-edge diffraction from ITU-R P.526. It adds ground reflection and clutter, and
> compiles all of this with Numba so a whole district takes about two seconds.
>
> Then it overlays WorldPop population to count people without usable signal, and uses a
> greedy max-coverage algorithm, which is within 1% of the exact optimum, to place new
> towers.
>
> The result: in Shimla, 15 towers planned with Hata promise almost 100% coverage, but the
> terrain model says they reach only 79% of people. Planning the same 15 towers with terrain
> reaches 93.5%, a gain of 14.5 points. In the flat Kurukshetra plains the gain is under
> 1 point. So terrain matters exactly where there is terrain.
>
> Everything is open data and works for any district."
