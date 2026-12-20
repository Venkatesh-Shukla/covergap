# 5-minute demo script

**0:00 The problem (30 s).** "District coverage numbers come from distance-only models like
Hata. In the hills, a ridge between the tower and the village changes everything, and Hata
can't see it. CoverGap works for any district, uses only open data and runs on a laptop."

**0:30 The gap map (60 s).** Open `reports/coverage_map_shimla.html`.

- Turn on the terrain RSRP layer, then the Hata one: the Hata coverage is clean circles, the
  terrain coverage is broken by valleys.
- Turn on "Hata says covered, terrain says not": about 108 k people in ridge shadow. Note
  that the reverse layer exists too (about 78 k people reached by line of sight from high
  sites beyond Hata's range): the errors go both ways.
- Turn on "people without usable signal" (orange): that is who we want to reach.

**1:30 Greedy picks (60 s).**

- Open the live app (https://covergap-nnrzbrmo5j95sfm4webj8x.streamlit.app/) or run `streamlit run app/streamlit_app.py`, and move the k slider 1 → 15. The sites appear in
  order with the people each one adds. Site 1 alone adds about 103 k people.
- Mention that greedy is within 1% of the exact ILP optimum (Exp 3) and 1.9× better than
  random (Exp 1).

**2:30 The main result (60 s).** Show `figures/shimla/exp2_claimed_vs_actual.png`.

- This runs on the real OpenCelliD network (408 sites in the Shimla grid).
- Hata-planned towers claim ~100% coverage, but the terrain model gives 79%. Terrain-planned
  towers reach 93.5%, a gain of +14.5 pp with the same 15 towers.
- Then the control: Solan (lower hills) +5.6 pp, Kurukshetra plains +0.4 pp. The effect grows
  with relief. Show the two disagreement maps side by side: a uniform ring in the plains,
  valley-shaped shadows in the hills.
- Pre-empt the obvious question: for today's network Hata's population total is close (52.8%
  vs 50.0%), because its two errors cancel and towers sit in towns. But the covered *area* is
  overstated by 13.6 pp, and new towers go exactly into that terrain.

**3:30 Complexity (45 s).** Show `exp4_speedup.png`.

- A Numba parallel kernel is ~700× faster than pure Python: the whole 408-site network takes
  about 2 s instead of about 24 min.
- Max coverage is submodular, so CELF lazy greedy carries a (1 − 1/e) guarantee.
- The ILP is exact with HiGHS, after collapsing cells that share the same covering set.

**4:15 Honesty and next step (45 s).**

- The towers are real but old (OpenCelliD India cells last seen 2014-2023, all operators
  pooled). Ookla is a proxy: both models catch 72-93% of tested tiles, and it cannot rank them
  because tests cluster where they agree. So we report comparisons, not absolute coverage.
- Next is Phase 2: learning parameters from Ookla per region through the
  `load_params` / `score_against_ookla` hook, which is already built.
