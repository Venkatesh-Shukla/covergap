"""CoverGap website.  # claude: Streamlit UI

    .venv/Scripts/python -m streamlit run app/streamlit_app.py

One scrolling page: landing -> configure -> live simulation facts -> map -> results.
Locally (raw data present) it can also build a new district; deployed, it serves the
prebuilt districts in deploy_data/.
"""

from __future__ import annotations

import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))  # works without `pip install -e .` (cloud)

import altair as alt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
import streamlit as st  # noqa: E402
import yaml  # noqa: E402
from streamlit_folium import st_folium  # noqa: E402

from covergap import cloud  # noqa: E402
from covergap.config import DEPLOY_DIR, load_params, region_slug  # noqa: E402
from covergap.evaluate.metrics import covered_share  # noqa: E402
from covergap.optimize.placement import greedy_max_coverage  # noqa: E402
from covergap.pipeline import Scenario  # noqa: E402
from covergap.viz.maps import coverage_map  # noqa: E402

BLUE, ORANGE = "#257de0", "#f47230"
CAN_BUILD = not cloud.is_cloud()  # raw data only exists on the local machine
CLOUD_BUILD = not CAN_BUILD and cloud.cloud_ready()  # server: remote DEM + shipped population

st.set_page_config(page_title="CoverGap: 4G coverage gaps in India", page_icon="📶", layout="wide")

st.markdown(
    """
<style>
.block-container {max-width: 1180px; padding-top: 2.4rem; padding-bottom: 4rem;}
section[data-testid="stSidebar"] {display: none;}
.hero {padding: 3.2rem 2.6rem 2.8rem; border-radius: 18px; color: white;
       background: radial-gradient(circle at 85% 20%, #2f8cf0 0%, #1757ac 45%, #0e3d7e 100%);}
.hero h1 {font-size: 3rem; margin: 0 0 .4rem; color: white; letter-spacing: -0.02em;}
.hero .tag {font-size: 1.25rem; opacity: .95; max-width: 760px; line-height: 1.5;}
.hero .cta {display: inline-block; margin-top: 1.6rem; padding: .7rem 1.4rem; border-radius: 999px;
            background: white; color: #1757ac !important; font-weight: 600; text-decoration: none;}
.kicker {text-transform: uppercase; letter-spacing: .12em; font-size: .78rem; font-weight: 700;
         color: #257de0; margin: 2.6rem 0 .2rem;}
.card {border: 1px solid rgba(128,128,128,.25); border-radius: 14px; padding: 1.2rem 1.3rem;
       height: 100%; background: rgba(128,128,128,.04);}
.card h4 {margin: .3rem 0 .4rem; font-size: 1.05rem;}
.card p {margin: 0; font-size: .92rem; line-height: 1.5; opacity: .85;}
.card .ico {font-size: 1.6rem;}
.fact {border-radius: 14px; padding: 1rem 1.1rem; background: rgba(37,125,224,.08);
       border: 1px solid rgba(37,125,224,.25); height: 100%;}
.fact .v {font-size: 1.75rem; font-weight: 700; line-height: 1.2;}
.fact .l {font-size: .82rem; opacity: .8; margin-top: .2rem;}
.fact.warn {background: rgba(244,114,48,.09); border-color: rgba(244,114,48,.35);}
.fact.good {background: rgba(0,184,148,.09); border-color: rgba(0,184,148,.35);}
.note {font-size: .82rem; opacity: .7;}
</style>
""",
    unsafe_allow_html=True,
)


# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------
def fact(col, value: str, label: str, kind: str = "") -> None:
    col.markdown(
        f'<div class="fact {kind}"><div class="v">{value}</div><div class="l">{label}</div></div>',
        unsafe_allow_html=True,
    )


def available_regions() -> list[str]:
    names: dict[str, str] = {}
    for base in (ROOT / "data" / "processed", DEPLOY_DIR):
        if not base.exists():
            continue
        for d in sorted(base.iterdir()):
            if not (d / "grid.json").exists():
                continue
            name = d.name.title()
            if (d / "region.yaml").exists():
                rec = yaml.safe_load((d / "region.yaml").read_text(encoding="utf-8")) or {}
                name = rec.get("region", {}).get("name", name)
            names.setdefault(region_slug(name), name)
    return sorted(names.values())


@st.cache_resource(show_spinner=False, max_entries=4)
def base_scenario(region: str) -> Scenario:
    return Scenario.load(load_params(region))


def scenario(region: str, threshold: float, height: float, hata_env: str) -> Scenario:
    key = f"sc::{region}::{threshold}::{height}::{hata_env}"
    if key not in st.session_state:
        st.session_state[key] = base_scenario(region).with_radio(
            threshold_dbm=threshold, tower_height_m=height, hata_env=hata_env
        )
    return st.session_state[key]


def scroll_to(anchor: str) -> None:
    st.html(
        f"<script>setTimeout(() => document.getElementById('{anchor}')"
        f"?.scrollIntoView({{behavior: 'smooth'}}), 250);</script>",
        unsafe_allow_javascript=True,
    )


def people(n: float) -> str:
    return f"{n / 1e6:,.2f} M" if n >= 1e6 else f"{n / 1e3:,.0f} k"


# ---------------------------------------------------------------------------
# 1. landing
# ---------------------------------------------------------------------------
st.markdown(
    """
<div class="hero">
  <div style="opacity:.8;font-weight:600;letter-spacing:.08em;font-size:.85rem">COVERGAP</div>
  <h1>Who in India still has no 4G signal?</h1>
  <div class="tag">CoverGap predicts mobile coverage for any Indian district with a
  <b>terrain-aware</b> radio model, finds the people living in the gaps, and picks the
  tower sites that would connect the most of them, using only open data, in seconds,
  on a laptop.</div>
  <a class="cta" href="#configure">Run a simulation ↓</a>
</div>
""",
    unsafe_allow_html=True,
)

st.markdown('<div class="kicker">How it works</div>', unsafe_allow_html=True)
st.markdown("### From satellite elevation data to new tower sites")
cols = st.columns(4, gap="medium")
for col, (ico, title, text) in zip(
    cols,
    [
        (
            "🏔️",
            "1. Read the terrain",
            "30 m Copernicus elevation and 100 m WorldPop population on one grid, "
            "plus 15 km around the district so edge towers count.",
        ),
        (
            "📡",
            "2. Predict the signal",
            "For every tower and every 200 m cell: free-space loss, the highest "
            "ridge in between (knife-edge diffraction) and ground reflection.",
        ),
        (
            "🧍",
            "3. Find the gaps",
            "Cells below −100 dBm RSRP are gaps. Population tells us how many people live in them.",
        ),
        (
            "📍",
            "4. Place new towers",
            "Greedy max-coverage picks hilltop sites that connect the most uncovered "
            "people, within 1% of the exact optimum.",
        ),
    ],
    strict=True,
):
    col.markdown(
        f'<div class="card"><div class="ico">{ico}</div><h4>{title}</h4><p>{text}</p></div>',
        unsafe_allow_html=True,
    )

st.markdown('<div class="kicker">Why terrain matters</div>', unsafe_allow_html=True)
left, right = st.columns([1.15, 1], gap="large")
with left:
    st.markdown("""
Most coverage estimates use **distance-only** models such as Okumura-Hata: signal fades with
distance, the same in every direction. In the plains that is roughly right. In the hills a
ridge between the tower and a village can block the signal completely, and a distance-only
model never sees it.

In **Shimla**, plan 15 new towers with Hata and it promises almost **100%** coverage, but the
terrain model says those towers reach only **79%** of people. Planning the same 15 towers with
terrain reaches **93.5%** (+14.5 points). In the flat **Kurukshetra** plains, the two plans
differ by under 1 point. For today's network the two models' totals are close (53% vs 50%),
because Hata's errors in the hills go both ways and cancel out; they do not cancel in *where*
the coverage is, and that is what decides where new towers should go.
""")
    st.markdown(
        '<p class="note">Comparisons between models on the same network, not a measurement '
        "of any operator's coverage.</p>",
        unsafe_allow_html=True,
    )
with right:
    img = ROOT / "reports" / "figures" / "shimla" / "s02_rsrp.png"
    if img.exists():
        st.image(str(img), caption="Shimla: Hata (left) draws circles; terrain (right) sees the valleys.")

# ---------------------------------------------------------------------------
# 2. configure
# ---------------------------------------------------------------------------
st.markdown('<div id="configure"></div><div class="kicker">Configure</div>', unsafe_allow_html=True)
st.markdown("### Set up your simulation")
regions = available_regions()
if not regions:
    st.error("No prepared districts found (data/processed or deploy_data).")
    st.stop()

_active = st.session_state.get("run", {}).get("region") or st.query_params.get("district")
default_region = _active if _active in regions else "Shimla"

with st.form("cfg", border=True):
    a, b = st.columns(2, gap="large")
    with a:
        region = st.selectbox(
            "District",
            regions,
            index=regions.index(default_region) if default_region in regions else 0,
            help="Districts already prepared." + (" Add more below." if CAN_BUILD or CLOUD_BUILD else ""),
        )
        model = st.radio(
            "Plan new towers with",
            ["terrain", "hata"],
            horizontal=True,
            format_func={"terrain": "Terrain-aware model", "hata": "Hata (terrain-blind)"}.get,
        )
    with b:
        k = st.slider("Number of new towers", 1, 30, 15)
        thr = st.select_slider(
            "Usable signal threshold (RSRP, dBm)",
            [-110, -105, -100, -95, -90],
            value=-100,
            help="−100 dBm is a common planning threshold for usable 4G.",
        )
    with st.expander("Advanced"):
        x, y = st.columns(2)
        height = x.select_slider("Tower height (m)", [20, 25, 30, 35, 40, 50], value=30)
        hata_env = y.radio("Hata environment class", ["rural", "suburban"], horizontal=True)
    go = st.form_submit_button("Run simulation  →", type="primary", width="stretch")

if CAN_BUILD:
    with st.expander("➕ Add a new district (1–5 minutes: downloads elevation tiles, then builds)"):
        n1, n2 = st.columns([3, 1])
        new_name = n1.text_input(
            "District name", placeholder="e.g. Kinnaur, Dehradun, Kodagu", label_visibility="collapsed"
        )
        if n2.button("Build district", width="stretch") and new_name.strip():
            with st.status(f"Building {new_name} …", expanded=True) as status:
                log = st.empty()
                lines: list[str] = []
                proc = subprocess.Popen(
                    [
                        sys.executable,
                        str(ROOT / "scripts" / "run_district.py"),
                        new_name.strip(),
                        "--no-open",
                    ],
                    cwd=ROOT,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.STDOUT,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                )
                for line in proc.stdout:
                    if "Warning" not in line:
                        lines.append(line.rstrip())
                        log.code("\n".join(lines[-14:]), language=None)
                proc.wait()
                if proc.returncode == 0:
                    status.update(
                        label=f"{new_name} is ready: pick it in the District list above", state="complete"
                    )
                    time.sleep(1)
                    st.rerun()
                else:
                    status.update(label=f"Could not build {new_name} (see the log)", state="error")

if CLOUD_BUILD:
    with st.expander("➕ Add any Indian district (about 1 minute: reads satellite elevation, then builds)"):
        table = cloud.districts()
        have = {region_slug(r) for r in regions}
        options = [lab for lab in table.label if region_slug(lab) not in have]
        n1, n2 = st.columns([3, 1])
        pick = n1.selectbox(
            "District", options, index=None, placeholder="Type to search 700+ districts, e.g. Kinnaur",
            label_visibility="collapsed",
        )
        if n2.button("Build district", width="stretch", disabled=pick is None):
            with st.status(f"Building {pick} …", expanded=True) as status:
                lines: list[str] = []
                log = st.empty()

                def show(msg: str) -> None:
                    lines.append(msg)
                    log.code("\n".join(lines[-12:]), language=None)

                try:
                    t_build = time.perf_counter()
                    built = cloud.build_district(pick, log=show)
                    status.update(
                        label=f"{built} is ready ({time.perf_counter() - t_build:.0f} s): running it now",
                        state="complete",
                    )
                    st.session_state.run = dict(
                        region=built, model="terrain", k=15, thr=-100.0, height=30.0, hata_env="rural"
                    )
                    st.session_state.scroll = True
                    st.query_params.update({"district": built, "model": "terrain", "k": "15", "thr": "-100"})
                    time.sleep(1)
                    st.rerun()
                except Exception as exc:  # network hiccups, sea-only boxes, ...
                    status.update(label=f"Could not build {pick}: {exc}", state="error")

if go:
    st.session_state.run = dict(
        region=region, model=model, k=k, thr=float(thr), height=float(height), hata_env=hata_env
    )
    st.session_state.scroll = True
    st.query_params.update({"district": region, "model": model, "k": str(k), "thr": str(thr)})
elif "run" not in st.session_state and st.query_params.get("district") in regions:
    # shareable link: ?district=Solan&model=terrain&k=15&thr=-100 opens straight on the results
    q = st.query_params
    st.session_state.run = dict(
        region=q["district"],
        model=q.get("model", "terrain") if q.get("model") in ("terrain", "hata") else "terrain",
        k=int(q.get("k", 15)),
        thr=float(q.get("thr", -100)),
        height=30.0,
        hata_env="rural",
    )
    st.session_state.scroll = True

run = st.session_state.get("run")
if not run:
    st.markdown(
        '<p class="note" style="margin-top:2rem">Data: Copernicus GLO-30 DEM, WorldPop 2020, '
        "Ookla Open Data, geoBoundaries.</p>",
        unsafe_allow_html=True,
    )
    st.stop()

# ---------------------------------------------------------------------------
# 3. simulate, with facts appearing as they are computed
# ---------------------------------------------------------------------------
st.markdown('<div id="results"></div><div class="kicker">Simulation</div>', unsafe_allow_html=True)
plan_name = "terrain-aware" if run["model"] == "terrain" else "Hata (terrain-blind)"
st.markdown(f"### {run['region']}: {run['k']} new towers planned with the {plan_name} model")
if st.session_state.pop("scroll", False):
    scroll_to("results")

thr = run["thr"]
with st.status("Loading elevation and population …", expanded=True) as status:
    sc = scenario(run["region"], thr, run["height"], run["hata_env"])
    m = sc.study_mask
    sites = sc.layers.sites
    tower_src = str(sites.source.iloc[0]) if len(sites) else "none"
    si, sj = sc.grid.xy_to_index(sites.x_m.to_numpy(), sites.y_m.to_numpy())
    inb = sc.grid.in_bounds(si, sj)
    n_sites_in = int(m[si[inb], sj[inb]].sum())
    pop_total = float(sc.pop[m].sum())
    f1 = st.columns(4)
    fact(f1[0], people(pop_total), "people in the study area")
    fact(f1[1], f"{m.sum() * sc.grid.cell_area_km2:,.0f} km²", f"area analysed ({sc.grid.res_m:g} m cells)")
    fact(f1[2], f"{np.nanmin(sc.dem[m]):,.0f}–{np.nanmax(sc.dem[m]):,.0f} m", "elevation range")
    fact(f1[3], f"{n_sites_in}", f"existing tower sites ({tower_src})")

    status.update(label="Predicting signal from existing towers (both models) …")
    cov_t = sc.existing_covered("terrain")
    cov_h = sc.existing_covered("hata")
    now_t = covered_share(cov_t, sc.pop, m)
    now_h = covered_share(cov_h, sc.pop, m)
    st.write("")
    f2 = st.columns(4)
    fact(f2[0], f"{100 * now_t:.1f}%", "people with usable signal today (terrain model)")
    fact(f2[1], people(pop_total * (1 - now_t)), "people without usable signal", "warn")
    fact(f2[2], f"{100 * now_h:.1f}%", "what the terrain-blind Hata model would claim")
    fact(
        f2[3],
        f"{100 * (now_h - now_t):+.1f} pp",
        "Hata's error on today's coverage",
        "warn" if now_h > now_t else "",
    )

    status.update(label="Choosing new tower sites (greedy max-coverage, both models) …")
    t0 = time.perf_counter()
    plans = {}
    for mod in ("terrain", "hata"):
        prob = sc.problem(mod)
        plans[mod] = greedy_max_coverage(prob.C, prob.w, run["k"])
    picks, gains = plans[run["model"]]
    status.update(label="Scoring both plans with the terrain model …")
    share = {
        mod: covered_share(sc.with_picks_best_dbm("terrain", plans[mod][0]) >= thr, sc.pop, m)
        for mod in plans
    }
    claim_h = covered_share(sc.with_picks_best_dbm("hata", plans["hata"][0]) >= thr, sc.pop, m)
    status.update(
        label=f"Simulation complete ({time.perf_counter() - t0:.1f} s)", state="complete", expanded=True
    )

df = sc.candidates.iloc[picks].copy()
df["rank"] = range(1, len(picks) + 1)
df["new_people"] = gains
df["cum_people"] = np.cumsum(gains)

# ---------------------------------------------------------------------------
# 4. map
# ---------------------------------------------------------------------------
st.markdown('<div class="kicker">Map</div>', unsafe_allow_html=True)
st.markdown(
    "Blue: predicted signal from existing towers. Orange: people with no usable signal. "
    "Numbered circles: proposed sites in pick order. The layer icon (top right) adds more layers."
)
mc, tc = st.columns([4, 1.1], gap="small")
with mc:
    st_folium(
        coverage_map(sc, df, title=f"{run['region']}: {len(picks)} new sites"),
        height=600,
        use_container_width=True,
        returned_objects=[],
    )
with tc:
    st.markdown("**Proposed sites**")
    st.dataframe(
        pd.DataFrame(
            {
                "#": df["rank"],
                "+k ppl": (df.new_people / 1000).round(1),
                "lat": df.lat.round(3),
                "lon": df.lon.round(3),
            }
        ),
        hide_index=True,
        height=min(600, 35 * (len(df) + 1) + 3),
        column_config={"#": st.column_config.NumberColumn(width=28)},
    )

# ---------------------------------------------------------------------------
# 5. results
# ---------------------------------------------------------------------------
st.markdown('<div class="kicker">Results</div>', unsafe_allow_html=True)
st.markdown(f"### What {len(picks)} new towers would change")
after = share[run["model"]]
new_people = float(sum(gains))
f3 = st.columns(4)
fact(f3[0], f"{100 * now_t:.1f}% → {100 * after:.1f}%", "people with usable signal (terrain model)", "good")
fact(f3[1], f"+{people(new_people)}", "people newly connected", "good")
fact(f3[2], people(new_people / max(len(picks), 1)), "people per new tower, on average")
fact(f3[3], people(pop_total * (1 - after)), "people still without signal")

st.markdown("#### Terrain-aware vs terrain-blind planning")
st.markdown(
    "The same number of towers placed by each model, both scored with the terrain model, next to "
    "what Hata promises for its own plan."
)
bars = pd.DataFrame(
    {
        "plan": [
            "Today",
            "Hata plan: Hata's promise",
            "Hata plan: terrain model",
            "Terrain plan: terrain model",
        ],
        "share": [100 * now_t, 100 * claim_h, 100 * share["hata"], 100 * share["terrain"]],
        "kind": ["today", "claim", "hata", "terrain"],
    }
)
chart = (
    alt.Chart(bars)
    .mark_bar(cornerRadiusTopLeft=4, cornerRadiusTopRight=4, size=56)
    .encode(
        x=alt.X("plan:N", sort=None, title=None, axis=alt.Axis(labelAngle=0, labelLimit=180)),
        y=alt.Y("share:Q", title="people with usable signal (%)", scale=alt.Scale(domain=[0, 100])),
        color=alt.Color(
            "kind:N",
            legend=None,
            scale=alt.Scale(
                domain=["today", "claim", "hata", "terrain"], range=["#9c9c9c", ORANGE, "#f8a77c", BLUE]
            ),
        ),
        tooltip=[alt.Tooltip("plan:N"), alt.Tooltip("share:Q", format=".1f", title="%")],
    )
)
labels = (
    alt.Chart(bars)
    .mark_text(dy=-9, fontSize=13)
    .encode(
        x=alt.X("plan:N", sort=None),
        y="share:Q",
        text=alt.Text("share:Q", format=".1f"),
        color=alt.value("#888888"),
    )
)
g1, g2 = st.columns([1.6, 1], gap="large")
g1.altair_chart((chart + labels).properties(height=330), width="stretch")
with g2:
    gain = 100 * (share["terrain"] - share["hata"])
    over = 100 * (claim_h - share["hata"])
    fact(
        st,
        f"{gain:+.1f} pp",
        "more people connected by planning with terrain instead of Hata",
        "good" if gain > 0 else "",
    )
    st.write("")
    fact(st, f"{over:+.1f} pp", "how much Hata over-promises for its own plan", "warn" if over > 0 else "")
    st.write("")
    overlap = len(set(plans["terrain"][0]) & set(plans["hata"][0]))
    fact(st, f"{overlap} of {run['k']}", "sites both models agree on")

st.write("")
st.download_button(
    "Download proposed sites (CSV)",
    df.drop(columns=["i", "j"]).to_csv(index=False),
    file_name=f"covergap_{region_slug(run['region'])}_{run['k']}_sites.csv",
    mime="text/csv",
)

with st.expander("Method, assumptions and limitations"):
    st.markdown(f"""
- **Link budget:** 900 MHz LTE, 10 MHz, 43 dBm, 17 dBi antenna, {run["height"]:.0f} m masts, 1.5 m phones;
  covered when RSRP ≥ {thr:.0f} dBm.
- **Terrain model:** max(free space + dominant knife-edge diffraction, plane-earth) + 10 dB clutter,
  on a DEM profile sampled every 100 m with Earth curvature.
- **Hata:** Okumura-Hata, {run["hata_env"]} class, the usual distance-only planning model.
- **Placement:** candidate sites are local hilltops at least 3 km apart; greedy (CELF) maximises newly
  covered people and is within about 1% of the exact optimum (checked with an ILP).
- **Limitations:** the tower layer is **{tower_src}**; downlink only; no capacity or interference;
  population is modelled (WorldPop; districts added on the website use a 500 m copy, elevation read live
  from the Copernicus tiles on AWS). Results compare models and plans; they are not measured coverage.
""")
st.markdown(
    '<p class="note">Data: Copernicus GLO-30 DEM © DLR/Airbus (EU Copernicus), WorldPop 2020 '
    "(CC BY 4.0), Ookla Open Data (CC BY-NC-SA 4.0), geoBoundaries (CC BY 4.0), "
    "OpenCelliD (CC BY-SA 4.0).</p>",
    unsafe_allow_html=True,
)
