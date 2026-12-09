"""Stage 6: Experiments 1-6.  # claude: experiment driver, figures and result files

    python scripts/s04_run_experiments.py [--only 1,2,3,4,5,6] [--region R]

1 strategies vs k (terrain-scored)       4 pure Python vs NumPy vs Numba (1..16 threads)
2 terrain-blind vs terrain-aware plans   5 robustness: threshold and tower height
3 greedy vs ILP optimum (sub-window)     6 Ookla validation of both models

Writes reports/results.csv (experiment, setting, metric, value), reports/exp*.csv tables
and reports/figures/exp*.png.
"""

from __future__ import annotations

import argparse
import sys
import time

import numpy as np
import pandas as pd

from covergap.cli import add_region_args, config_from_args
from covergap.config import figures_dir
from covergap.evaluate.metrics import covered_share, overlap_share, overstatement
from covergap.optimize.placement import (
    Problem,
    greedy_max_coverage,
    greedy_naive,
    highest_point,
    ilp_max_coverage,
    kmeans_placement,
    prefix_values,
    random_placement,
)
from covergap.pipeline import Scenario
from covergap.viz import plots

ROWS: list[dict] = []


def rec(exp, setting, metric, value):
    ROWS.append({"experiment": exp, "setting": setting, "metric": metric, "value": value})


def share(sc: Scenario, model: str, picks) -> float:
    cov = sc.with_picks_best_dbm(model, picks) >= sc.cfg.radio.threshold_dbm
    return covered_share(cov, sc.pop, sc.study_mask)


# ---------------------------------------------------------------------------
def exp1(sc: Scenario, figs, rep):
    p = sc.cfg.placement
    prob = sc.problem("terrain")
    ks = np.arange(1, p.k_max + 1)
    greedy = prefix_values(prob.C, prob.w, greedy_max_coverage(prob.C, prob.w, p.k_max)[0])
    greedy = np.pad(greedy, (0, len(ks) - len(greedy)), mode="edge")
    rnd = np.array(
        [
            prefix_values(prob.C, prob.w, random_placement(prob.n_cand, p.k_max, p.seed + s))
            for s in range(p.random_runs)
        ]
    )
    high = prefix_values(prob.C, prob.w, highest_point(prob.cand.elev_m.to_numpy(), p.k_max))
    km = np.array([prefix_values(prob.C, prob.w, kmeans_placement(prob, int(k), p.seed))[-1] for k in ks])
    curves = {"greedy": greedy, "kmeans": km, "highest": high, "random": rnd.mean(0)}
    tab = pd.DataFrame({"k": ks, **curves, "random_std": rnd.std(0)})
    tab.to_csv(rep / "exp1_strategies.csv", index=False, float_format="%.0f")
    for name, y in curves.items():
        for k in (5, 10, 15, 20):
            if k <= len(y):
                rec(1, f"{name} k={k}", "people_newly_covered", float(y[k - 1]))
    plots.strategy_curves(
        figs / "exp1_strategies.png",
        ks,
        curves,
        {"random": (rnd.mean(0) - rnd.std(0), rnd.mean(0) + rnd.std(0))},
        title=f"Exp 1: people newly covered vs towers added ({sc.cfg.region.name}, terrain model;"
        f" random = mean of {p.random_runs})",
        ylabel="people newly covered",
    )
    b = p.budget_towers
    print(
        f"  Exp1 k={b}: greedy {greedy[b - 1]:,.0f}  kmeans {km[b - 1]:,.0f}  highest {high[b - 1]:,.0f}  "
        f"random {rnd.mean(0)[b - 1]:,.0f} +- {rnd.std(0)[b - 1]:,.0f}"
    )


# ---------------------------------------------------------------------------
def plan_vs_actual(sc: Scenario, k: int) -> dict:
    ph = greedy_max_coverage(sc.problem("hata").C, sc.problem("hata").w, k)[0]
    pt = greedy_max_coverage(sc.problem("terrain").C, sc.problem("terrain").w, k)[0]
    return {
        "existing_claimed_hata": share(sc, "hata", []),
        "existing_terrain": share(sc, "terrain", []),
        "hata_plan_claimed": share(sc, "hata", ph),
        "hata_plan_actual_terrain": share(sc, "terrain", ph),
        "terrain_plan_terrain": share(sc, "terrain", pt),
        "n_hata_picks": len(ph),
        "n_terrain_picks": len(pt),
        "overlap_picks": overlap_share(ph, pt),
        "hata_picks": ph,
        "terrain_picks": pt,
    }


def exp2(sc: Scenario, figs, rep):
    k = sc.cfg.placement.budget_towers
    out = []
    for env in ("rural", "suburban"):
        s = sc if env == sc.cfg.radio.hata_env else sc.with_radio(hata_env=env)
        r = plan_vs_actual(s, k)
        r["hata_env"] = env
        out.append(r)
        for key, v in r.items():
            if isinstance(v, float | int) and not isinstance(v, bool):
                rec(2, f"hata_env={env}", key, float(v))
        rec(
            2,
            f"hata_env={env}",
            "overstatement_existing_pp",
            overstatement(r["existing_claimed_hata"], r["existing_terrain"]),
        )
        rec(
            2,
            f"hata_env={env}",
            "overstatement_plan_pp",
            overstatement(r["hata_plan_claimed"], r["hata_plan_actual_terrain"]),
        )
        rec(
            2,
            f"hata_env={env}",
            "terrain_plan_gain_over_hata_plan_pp",
            100 * (r["terrain_plan_terrain"] - r["hata_plan_actual_terrain"]),
        )
        print(
            f"  Exp2 [{env:8s}] existing: Hata claims {100 * r['existing_claimed_hata']:.1f}%, terrain "
            f"{100 * r['existing_terrain']:.1f}% | +{k} Hata-planned: "
            f"claims {100 * r['hata_plan_claimed']:.1f}%,"
            f" terrain {100 * r['hata_plan_actual_terrain']:.1f}% | +{k} terrain-planned "
            f"{100 * r['terrain_plan_terrain']:.1f}%  (shared picks {100 * r['overlap_picks']:.0f}%)"
        )
    pd.DataFrame(
        [{k2: v for k2, v in r.items() if not k2.endswith("_picks") or k2.startswith("n_")} for r in out]
    ).to_csv(rep / "exp2_terrain_blind.csv", index=False, float_format="%.4f")
    r = out[0]
    C = (plots.ORANGE, plots.BLUE)
    plots.bars(
        figs / "exp2_claimed_vs_actual.png",
        [
            "existing\nHata claims",
            "existing\nterrain model",
            f"+{k} Hata-planned\nHata claims",
            f"+{k} Hata-planned\nterrain model",
            f"+{k} terrain-planned\nterrain model",
        ],
        [
            100 * r["existing_claimed_hata"],
            100 * r["existing_terrain"],
            100 * r["hata_plan_claimed"],
            100 * r["hata_plan_actual_terrain"],
            100 * r["terrain_plan_terrain"],
        ],
        [C[0], C[1], C[0], C[1], C[1]],
        title=f"Exp 2: terrain-blind (Hata, rural) planning overstates coverage ({sc.cfg.region.name})",
        ylabel="people in study area with RSRP >= threshold (%)",
    )
    # map of where the Hata-planned network's claimed coverage fails
    ph = r["hata_picks"]
    thr = sc.cfg.radio.threshold_dbm
    plots.disagreement_map(
        figs / "exp2_disagreement_hata_plan.png",
        sc.grid,
        sc.study_mask,
        sc.dem,
        sc.with_picks_best_dbm("hata", ph) >= thr,
        sc.with_picks_best_dbm("terrain", ph) >= thr,
        sc.pop,
        title=f"Exp 2: existing + {k} Hata-planned sites, Hata vs terrain",
    )


# ---------------------------------------------------------------------------
def sub_problem(sc: Scenario, half_km: float) -> Problem:
    """Terrain problem restricted to candidates AND targets within +-half_km of the study centre."""
    prob = sc.problem("terrain")
    X, Y = sc.grid.cell_centers()
    m = sc.study_mask
    cx, cy = X[m].mean(), Y[m].mean()
    h = half_km * 1000
    cand = prob.cand
    ci = np.nonzero((np.abs(cand.x_m - cx) <= h).to_numpy() & (np.abs(cand.y_m - cy) <= h).to_numpy())[0]
    ti = np.nonzero((np.abs(prob.target_xy[:, 0] - cx) <= h) & (np.abs(prob.target_xy[:, 1] - cy) <= h))[0]
    C = prob.C[ci][:, ti].tocsr()
    return Problem(C, prob.w[ti], cand.iloc[ci].reset_index(drop=True), prob.target_xy[ti])


def exp3(sc: Scenario, figs, rep, time_limit_s=120.0):
    sub = sub_problem(sc, 15.0)
    full = sc.problem("terrain")
    print(
        f"  Exp3 sub-window 30x30 km: {sub.C.shape[0]} candidates x {sub.C.shape[1]:,} cells; "
        f"full: {full.C.shape[0]} x {full.C.shape[1]:,}"
    )
    rows = []
    cases = [("30x30 km", sub, k) for k in range(3, 9)] + [("full", full, k) for k in (10, 15, 20)]
    for name, sub, k in cases:
        t0 = time.perf_counter()
        gp, _ = greedy_max_coverage(sub.C, sub.w, k)
        tg = time.perf_counter() - t0
        t0 = time.perf_counter()
        greedy_naive(sub.C, sub.w, k)
        tn = time.perf_counter() - t0
        gv = prefix_values(sub.C, sub.w, gp)[-1] if gp else 0.0
        ilp = ilp_max_coverage(sub.C, sub.w, k, time_limit_s, warm_start=gp)
        gap = 100 * (ilp["value"] - gv) / ilp["value"] if ilp["value"] else 0.0
        rows.append(
            {
                "instance": name,
                "k": k,
                "greedy_people": gv,
                "ilp_people": ilp["value"],
                "gap_pct": gap,
                "greedy_ratio": gv / ilp["value"] if ilp["value"] else 1.0,
                "celf_ms": 1000 * tg,
                "naive_greedy_ms": 1000 * tn,
                "ilp_s": ilp["seconds"],
                "ilp_status": ilp["status"],
                "ilp_vars": ilp["n_vars"],
            }
        )
        print(
            f"    {name} k={k}: greedy {gv:,.0f}  ILP {ilp['value']:,.0f} "
            f"({ilp['status']}, {ilp['seconds']:.1f} s)"
            f"  gap {gap:.2f}%"
        )
        for key in ("greedy_people", "ilp_people", "gap_pct", "celf_ms", "ilp_s"):
            rec(3, f"{name} k={k}", key, float(rows[-1][key]))
    pd.DataFrame(rows).to_csv(rep / "exp3_greedy_vs_ilp.csv", index=False, float_format="%.4f")


# ---------------------------------------------------------------------------
def exp4(sc: Scenario, figs, rep):
    import numba

    from covergap.propagation.terrain import terrain_window_numba, terrain_window_numpy, terrain_window_python

    cand = sc.candidates
    r = sc.cfg.radio
    # interior candidates only, so every window is the full 151 x 151 cells
    n = min(20, len(cand))
    xs, ys = cand.x_m.to_numpy()[:n], cand.y_m.to_numpy()[:n]
    terrain_window_numba(sc.dem, sc.grid, xs[0], ys[0], r)  # warm-up (JIT compile)

    def per_tower(fn, m):
        t0 = time.perf_counter()
        for q in range(m):
            fn(sc.dem, sc.grid, xs[q], ys[q], r)
        return (time.perf_counter() - t0) / m

    res = {"pure Python": per_tower(terrain_window_python, 2), "NumPy": per_tower(terrain_window_numpy, n)}
    default_threads = numba.get_num_threads()
    threads = [t for t in (1, 2, 4, 8, 16) if t <= numba.config.NUMBA_NUM_THREADS]
    for t in threads:
        numba.set_num_threads(t)
        per_tower(terrain_window_numba, 3)
        res[f"Numba {t} thr"] = min(per_tower(terrain_window_numba, n) for _ in range(3))
    numba.set_num_threads(default_threads)
    labels, secs = list(res), np.array(list(res.values()))
    for lab, s in res.items():
        rec(4, lab, "seconds_per_tower", float(s))
        rec(4, lab, "speedup_vs_python", float(secs[0] / s))
    pd.DataFrame(
        {"implementation": labels, "seconds_per_tower": secs, "speedup_vs_python": secs[0] / secs}
    ).to_csv(rep / "exp4_speedup.csv", index=False, float_format="%.6f")
    n_all = len(cand) + len(sc.layers.sites)
    print("  Exp4 per tower: " + ", ".join(f"{k} {1000 * v:.1f} ms" for k, v in res.items()))
    print(
        f"       full build ({n_all} towers): python ~{secs[0] * n_all / 60:.0f} min, "
        f"Numba {secs[-1] * n_all:.1f} s"
    )
    plots.speedup(
        figs / "exp4_speedup.png",
        labels,
        secs,
        title=f"Exp 4: terrain path loss for one tower (~{int(np.pi * 75**2):,} cells), "
        f"{len(threads) and max(threads)}-thread laptop CPU",
    )


# ---------------------------------------------------------------------------
def exp5(sc: Scenario, figs, rep, default_picks):
    k = sc.cfg.placement.budget_towers
    base_thr, base_h = sc.cfg.radio.threshold_dbm, sc.cfg.radio.tower_height_m
    settings = [(base_thr - 5 * s, base_h) for s in (-1, 0, 1)] + [(base_thr, base_h + 10)]
    rows = []
    for thr, h in settings:
        s = sc.with_radio(threshold_dbm=thr, tower_height_m=h)
        r = plan_vs_actual(s, k)
        row = {
            "threshold_dbm": thr,
            "tower_height_m": h,
            "existing_hata": r["existing_claimed_hata"],
            "existing_terrain": r["existing_terrain"],
            "overstatement_existing_pp": overstatement(r["existing_claimed_hata"], r["existing_terrain"]),
            "hata_plan_actual": r["hata_plan_actual_terrain"],
            "terrain_plan": r["terrain_plan_terrain"],
            "terrain_plan_gain_pp": 100 * (r["terrain_plan_terrain"] - r["hata_plan_actual_terrain"]),
            "picks_shared_with_default": overlap_share(r["terrain_picks"], default_picks),
        }
        rows.append(row)
        for key, v in row.items():
            rec(5, f"thr={thr:g},h={h:g}", key, float(v))
        print(
            f"  Exp5 thr {thr:g} dBm, h {h:g} m: overstatement {row['overstatement_existing_pp']:.1f} pp, "
            f"terrain plan +{row['terrain_plan_gain_pp']:.1f} pp over Hata plan, "
            f"{100 * row['picks_shared_with_default']:.0f}% picks shared with default"
        )
    pd.DataFrame(rows).to_csv(rep / "exp5_robustness.csv", index=False, float_format="%.4f")


# ---------------------------------------------------------------------------
def exp6(sc: Scenario, figs, rep):
    from covergap.evaluate.validate import score_against_ookla

    rows = []
    for m in ("hata", "terrain"):
        try:
            r = score_against_ookla(sc.cfg.region.name, {"model": m})
        except FileNotFoundError as e:
            print(f"  Exp6 skipped: {e}")
            return
        rows.append(r)
        for key in ("tested_recall", "empty_pred_share", "n_tested_tiles", "n_empty_populated_tiles"):
            rec(6, m, key, float(r[key]))
        print(
            f"  Exp6 {m:8s}: tested-tile recall {100 * r['tested_recall']:.1f}% "
            f"(n={r['n_tested_tiles']}), empty populated tiles predicted covered "
            f"{100 * r['empty_pred_share']:.1f}% (n={r['n_empty_populated_tiles']})"
        )
    pd.DataFrame(rows).to_csv(rep / "exp6_ookla.csv", index=False, float_format="%.4f")


def main(argv=None) -> int:
    p = add_region_args(argparse.ArgumentParser(description=__doc__))
    p.add_argument("--only", default="1,2,3,4,5,6")
    p.add_argument("--ilp-time", type=float, default=120.0)
    a = p.parse_args(argv)
    cfg = config_from_args(a)
    only = {int(x) for x in a.only.split(",")}
    sc = Scenario.load(cfg)
    figs = rep = figures_dir(cfg)
    print(
        f"{cfg.region.name}: params {cfg.source_file}, towers {sc.layers.meta.get('towers_source')}, "
        f"{len(sc.candidates)} candidates"
    )
    t0 = time.perf_counter()
    default_picks = greedy_max_coverage(
        sc.problem("terrain").C, sc.problem("terrain").w, cfg.placement.budget_towers
    )[0]
    if 1 in only:
        exp1(sc, figs, rep)
    if 2 in only:
        exp2(sc, figs, rep)
    if 3 in only:
        exp3(sc, figs, rep, a.ilp_time)
    if 4 in only:
        exp4(sc, figs, rep)
    if 5 in only:
        exp5(sc, figs, rep, default_picks)
    if 6 in only:
        exp6(sc, figs, rep)
    out = cfg.paths.figures_dir.parent / "results.csv"
    new = pd.DataFrame(ROWS)
    new.insert(0, "region", cfg.region.name)
    if out.exists():
        old = pd.read_csv(out)
        old = old[~((old.region == cfg.region.name) & old.experiment.isin(new.experiment.unique()))]
        new = pd.concat([old, new], ignore_index=True)
    new.to_csv(out, index=False)
    print(f"wrote {out} ({time.perf_counter() - t0:.0f} s)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
