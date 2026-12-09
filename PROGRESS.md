# PROGRESS - CoverGap
Day 1: 2026-12-08   Day 2: 2026-12-09   Deadline: end of Day 2
Region: Shimla (change with --district)

## Stages            budget   status   minutes   priority
- [x] Setup           45 min   done               P0
- [x] S0 Grid+region  2 h      done     120       P0 (region support P1)
- [ ] S1 Data layers  2 h      started            P0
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
- Decision: run natively on Windows (C:\Users\venka\Desktop\Simulation), not WSL, because the Claude Code session lives here and native NTFS has no /mnt/c I/O penalty.
- Decision: added geopandas (district lookup on geoBoundaries) and pyarrow (Ookla parquet) to the dependencies.
- Decision: added src/covergap/region.py (listed in Stage 0 but missing from the plan's file tree).
- Decision: Venkatesh writes all logic (config parsing/validation, district lookup, grid helpers included); Claude writes only I/O, plotting, CLI glue and tests, because he asked for maximum hands-on work. CLAUDE.md section 4 updated so every stage follows it.

- Decision: applied /check improvements in stage 0 (match_district suggests real names; to_index reuses xy_to_index; to_lonlat accepts lists); Claude wrote Grid.bbox_mask on request.
- Note: the --district Shimla bbox (whole district, ~126 x 106 km) needs 6 DEM tiles; config.yaml keeps the ~60 x 60 km bbox (4 tiles, already downloaded).
- Decision: 100 m WorldPop population (531 MB, approved); synthetic towers for now. REMINDER before S6-S8: get OpenCelliD 404/405.csv.gz into data/raw/towers and rerun s01/s02.
- Decision: all layers live on the BUFFERED grid (study bbox + max_radius_km, EPSG from the study centre); results are reported inside the study box via Grid.bbox_mask. Added data/layers.py (save/load + grid.json) and a towers: config section (TowersCfg), because later stages need them.
- Decision (2026-12-09): code-marathon mode dropped. Submission moved to the morning of 2026-12-10, so Claude writes all remaining logic (stages 1-8). Phase 2 (ML calibration) comes after submission.
- Decision: the coverage threshold is RSRP (per resource element): RSRP = EIRP - 10log10(12 N_RB) - PL, with N_RB 50 (10 MHz), because comparing -100 dBm with TOTAL carrier power is the same as an RSRP of about -128 dBm, which is unusable. Max path loss becomes 129.2 dB.
- Decision: the 0.3 dB knife-edge loss on flat ground is kept. A 1.5 m receiver really does get the ground into its Fresnel zone, so the test now asserts < 0.5 dB instead of 0.
- Decision: layers and caches now live in data/processed/<region>/, and every script reads parameters through load_params(region) and --district / --bbox / --model, so any region can run side by side (Phase 2 needs this).
- Decision: candidates are local high points (1 km window) spaced 3 km apart and at least 3 km from existing sites. That gives 170 candidates for Shimla, not 400, because the spacing caps them.
## Findings (one line per experiment)
## Future work
