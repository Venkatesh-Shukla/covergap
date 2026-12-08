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
   docstrings and pytest tests. Write ONLY these yourself and mark them
   `# claude:`: file/network I/O (reading/writing files, downloads),
   plotting and printing, thin CLI glue in scripts/, and the tests.
3. Give Venkatesh AS MUCH AS POSSIBLE: every piece of logic is a
   `# TODO(you):` block, including small helpers, config parsing and
   validation, lookups, and data transforms, not only the core maths.
   Each block states: what to compute, the formula or algorithm, shapes
   and units, and one worked example value the test will check.
   Scripts must still run (e.g. downloads) while TODOs are open: give them
   a clearly marked fallback instead of filling a TODO.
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
- Python 3.14 in .venv (native Windows, not WSL), NumPy-vectorised;
  Numba only in terrain/coverage hot loops. Run tools as .venv/Scripts/python -m ...
- Unit suffixes in names: _m, _km, _mhz, _db, _dbm, _deg.
- Every parameter comes from load_params(); no magic numbers.
- src/covergap is importable; scripts/ stay thin.
- Never commit data/raw. Ask before any download over 500 MB.
