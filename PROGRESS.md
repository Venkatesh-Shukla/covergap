# PROGRESS - CoverGap
Day 1: 2026-12-08   Day 2: 2026-12-09   Deadline: end of Day 2
Region: Shimla (change with --district)

## Stages            budget   status   minutes   priority
- [x] Setup           45 min   done               P0
- [ ] S0 Grid+region  2 h      43/44    ?        P0 (region support P1)  open: Grid.bbox_mask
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
- Decision: run natively on Windows (C:\Users\venka\Desktop\Simulation), not WSL, because the Claude Code session lives here and native NTFS has no /mnt/c I/O penalty.
- Decision: added geopandas (district lookup on geoBoundaries) and pyarrow (Ookla parquet) to the dependencies.
- Decision: added src/covergap/region.py (listed in Stage 0 but missing from the plan's file tree).
- Decision: Venkatesh writes all logic (config parsing/validation, district lookup, grid helpers included); Claude writes only I/O, plotting, CLI glue and tests, because he asked for maximum hands-on work. CLAUDE.md section 4 updated so every stage follows it.

## Findings (one line per experiment)
## Future work
