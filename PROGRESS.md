# PROGRESS - CoverGap
Day 1: 2026-12-08   Day 2: 2026-12-09   Deadline: end of Day 2
Region: Shimla (change with --district)

## Stages            budget   status   minutes   priority
- [x] Setup           45 min   done               P0
- [x] S0 Grid+region  2 h      done     120       P0 (region support P1)
- [x] S1 Data layers  2 h      done (Claude)      P0
- [x] S2 Path loss    1.5 h    done (Claude)      P0 (Hata P1)
- [x] S3 Terrain      3 h      done (Claude)      P0  + plane-earth floor
- [x] S4 Coverage     2.5 h    done (Claude)      P0
- [x] S5 Placement    3 h      done (Claude)      P0 (all baselines + ILP done)
- [x] S6 Evaluation   3 h      done (Claude)      Exp 1-6 + Phase 2 hook done
- [x] S7 Map/app      2 h      done (Claude)      Folium + Streamlit both done
- [x] S8 Report       1.5 h    done (Claude)      reports/report.md, README, demo script
- [x] Buffer          1 h      done: real OpenCelliD towers (Kaggle India mirror), all regions rerun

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
- Decision: the terrain model gets a plane-earth (two-ray) floor, PL = max(FSPL + J, 40log d - 20log h_te - 20log h_r) + clutter, with h_te = antenna height above the receiver's ground. Without it, flat terrain reduces to FSPL and the Kurukshetra plains control showed an implausible 98.5% coverage. With it, plains give 62.9% (Hata 73.1%) and Shimla goes from 45.5% to 41.7%. It can be switched off with radio.ground_reflection.
- Decision: Kurukshetra (plains, built with --district) is the control region for the claim, because a hills-only result cannot show that the effect comes from terrain.
- Decision: the ILP uses scipy.optimize.milp (HiGHS), because PuLP 4.3 ships no solver. Identical target columns are collapsed first (5,975 -> 2,913).
- Decision: figures and tables go to reports/figures/<region>/; s01 writes data/processed/<region>/region.yaml so that load_params(<region>) finds a district's bbox (this fixed a bug where Ookla tiles were cut from Shimla's bbox for Kurukshetra).
- Decision: Experiment 6 is reported but not used as evidence while towers are synthetic: it mainly measures synthetic vs real network density.
- Decision (2026-12-18): the website builds ANY district on the server (covergap.cloud): Copernicus COGs read over HTTP, a shipped 500 m WorldPop copy (40 MB) and a 735-row district table, synthetic towers. Big districts coarsen the grid in 50 m steps to stay under 1.5 M cells. Kodagu builds and simulates in 18 s, Kinnaur (9 tiles) in ~55 s on home internet.
- Decision (2026-12-19): real towers from the last public OpenCelliD India export (Kaggle mirror, cells last seen 2014-2023), because the live export has no MCC 404/405 cells. LTE cells within 300 m -> one site: Shimla 408, Kurukshetra 436, Solan 822 sites. Shipped to the website as deploy_data/india_lte_cells.csv.gz (CC BY-SA 4.0); synthetic only where a district has no cells.
- Decision (2026-12-20): the claim is narrowed to PLANNING ("terrain-blind planning puts new towers in the wrong places and overstates what they cover"), because with real towers the existing-network population overstatement fell from 28 pp to 2.8 pp in Shimla (smaller than the plains' 6.3 pp) and is not robust across thresholds (-1.5 to +14.4 pp), while the planning gain holds everywhere (+12 to +21 pp Shimla, +0.4 to +2.0 pp plains). Report, README, demo script and study guide rewritten.
## Findings (real OpenCelliD towers; one line per experiment)
- Exp 1 (Shimla, k=15): greedy covers 455 k new people, k-means 418 k, random 245 k +- 63 k, highest point 83 k. Greedy leads at every k from 1 to 20.
- Exp 2 (main claim): 15 Hata-planned sites claim ~100% but get 79.0% in Shimla (-21.0 pp); terrain-planned sites get 93.5% (+14.5 pp). Solan +5.6 pp, Kurukshetra plains +0.4 pp. Existing network: Hata overstates people covered by only 2.8 pp (Shimla), 0.1 (Solan), 6.3 (Kurukshetra), because hill errors go both ways (108 k Hata-only vs 78 k terrain-only people in Shimla; 0 terrain-only in the plains); covered AREA is overstated 13.6 / 13.3 / 7.0 pp. Suburban Hata: Shimla plan gain still +11.7 pp.
- Exp 3: greedy is optimal for k <= 5 on a 30x30 km window and within 0.6-1.1% of the HiGHS ILP optimum on the full Shimla instance (150 candidates, 2,328 cell classes; k = 10/15/20); worst gap 4.8% (Kurukshetra). ILP 1-2 s.
- Exp 4: per tower, pure Python 3.51 s, NumPy 0.52 s (6.7x), Numba 1 thread 29 ms (119x), 16 threads 5.1 ms (694x). The 408-site Shimla network takes ~2 s instead of ~24 min.
- Exp 5: across thresholds -95/-100/-105 dBm and a 40 m mast, the Shimla terrain-planning gain is 12.4-21.5 pp (Kurukshetra 0.4-2.0 pp); 67-100% of greedy picks unchanged. Existing-network overstatement is NOT robust (-1.5 to +14.4 pp).
- Exp 6 (Ookla 2025-Q3, real towers): tested-tile recall Hata / terrain: Shimla 75.5 / 72.2%, Solan 93.1 / 91.9%, Kurukshetra 85.8 / 81.5%. The terrain model is slightly more conservative; Ookla cannot rank the models (tests cluster where they agree).
## Future work
- Phase 2: calibrate clutter_loss_db / offset_db / k_factor per region against Ookla through score_against_ookla, and test transfer between similar districts.
- Split the OpenCelliD network by operator (MNC); Deygout multi-edge diffraction; ESA WorldCover clutter; slope and road filter for candidates; uplink budget; 100 m final run.
