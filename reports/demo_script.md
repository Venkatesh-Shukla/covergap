# 5-minute demo script

**0:00 The problem (30 s).** "District coverage numbers come from distance-only models like
Hata. In the hills, a ridge between the tower and the village changes everything, and Hata
can't see it. CoverGap works for any district, uses only open data and runs on a laptop."

**0:30 The gap map (60 s).** Open `reports/coverage_map_shimla.html`.

- Turn on the terrain RSRP layer, then the Hata one: the Hata coverage is clean circles, the
  terrain coverage is broken by valleys.
- Turn on "Hata says covered, terrain says not": 301 k people.
- Turn on "people without usable signal" (orange): that is who we want to reach.

**1:30 Greedy picks (60 s).**

- Run `streamlit run app/streamlit_app.py` and move the k slider 1 → 15. The sites appear in
  order with the people each one adds. Site 1 alone adds 83 k people.
- Mention that greedy is within 1% of the exact ILP optimum (Exp 3) and 2.3× better than
  random (Exp 1).

**2:30 The main result (60 s).** Show `figures/shimla/exp2_claimed_vs_actual.png`.

- Hata-planned towers claim 99.7% coverage, but the terrain model gives 68.7%. Terrain-planned
  towers reach 90%, a gain of +21 pp with the same 15 towers.
- Then the control: in Kurukshetra the same comparison is +0.7 pp. Show the two disagreement
  maps side by side: a uniform ring in the plains, valley-shaped shadows in the hills.

**3:30 Complexity (45 s).** Show `exp4_speedup.png`.

- A Numba parallel kernel is 700× faster than pure Python: a whole district takes 1 s instead
  of 13 min.
- Max coverage is submodular, so CELF lazy greedy carries a (1 − 1/e) guarantee.
- The ILP is exact with HiGHS, after collapsing cells that share the same covering set.

**4:15 Honesty and next step (45 s).**

- The towers are synthetic: real OpenCelliD sites need a token. Ookla is a proxy, so we report
  comparisons, not absolute coverage.
- Next is Phase 2: learning parameters from Ookla per region through the
  `load_params` / `score_against_ookla` hook, which is already built.
