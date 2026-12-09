"""CoverGap what-if explorer.  # claude: Streamlit UI

    .venv/Scripts/python -m streamlit run app/streamlit_app.py

Sliders change the number of new towers, the RSRP threshold and the planning model.
Path-loss windows are cached on disk, so every change only re-thresholds and re-runs
greedy (well under a second).
"""

from __future__ import annotations

import pandas as pd
import streamlit as st
from streamlit_folium import st_folium

from covergap.config import load_params
from covergap.optimize.placement import greedy_max_coverage
from covergap.pipeline import Scenario
from covergap.viz.maps import coverage_map

st.set_page_config(page_title="CoverGap", layout="wide")
st.markdown(
    """<style>
    section[data-testid="stSidebar"] {width: 230px !important; min-width: 230px !important;}
    section[data-testid="stSidebar"] > div {padding-top: 1.2rem;}
    .block-container {padding-top: 3.2rem; padding-left: 1.6rem; padding-right: 1.6rem;}
    div[data-testid="stMetricValue"] {font-size: 1.5rem;}
    div[data-testid="stMetricLabel"] p {font-size: 0.78rem;}
    .sites-title {font-size: 0.95rem; font-weight: 600; margin: 0 0 0.3rem 0;}
    </style>""",
    unsafe_allow_html=True,
)


@st.cache_resource
def scenario(region: str | None, threshold: float) -> Scenario:
    sc = Scenario.load(load_params(region))
    return sc.with_radio(threshold_dbm=threshold)


cfg0 = load_params()
with st.sidebar:
    st.header("CoverGap")
    region = st.text_input("Region (layers must exist)", cfg0.region.name)
    k = st.slider("New towers k", 0, 30, cfg0.placement.budget_towers)
    thr = st.select_slider(
        "RSRP threshold (dBm)", [-110, -105, -100, -95, -90], value=int(cfg0.radio.threshold_dbm)
    )
    model = st.radio("Plan with", ["terrain", "hata"], horizontal=True)

sc = scenario(region, float(thr))
prob = sc.problem(model)
picks, gains = greedy_max_coverage(prob.C, prob.w, k)
df = sc.candidates.iloc[picks].copy()
df["rank"] = range(1, len(picks) + 1)
df["new_people"] = gains
df["cum_people"] = df.new_people.cumsum()

before = {m: sc.stats(sc.existing_covered(m))["pop_covered_share"] for m in ("hata", "terrain")}
after_t = sc.stats(sc.with_picks_best_dbm("terrain", picks) >= thr)["pop_covered_share"]
after_h = sc.stats(sc.with_picks_best_dbm("hata", picks) >= thr)["pop_covered_share"]
c = st.columns(4)
c[0].metric("Existing, terrain model", f"{100 * before['terrain']:.1f}%")
c[1].metric("Existing, Hata claims", f"{100 * before['hata']:.1f}%")
c[2].metric(
    f"+{len(picks)} {model}-planned, terrain model",
    f"{100 * after_t:.1f}%",
    f"{100 * (after_t - before['terrain']):+.1f} pp",
)
c[3].metric(f"+{len(picks)} {model}-planned, Hata claims", f"{100 * after_h:.1f}%")
st.caption(
    "Share of people in the study area with predicted RSRP above the threshold. "
    "Model comparisons, not measured coverage."
)

left, right = st.columns([5, 1.25], gap="small")
with left:
    st_folium(
        coverage_map(sc, df, title=f"{region}: {len(picks)} new sites ({model} plan)"),
        height=620,
        use_container_width=True,
        returned_objects=[],
    )
with right:
    st.markdown('<p class="sites-title">Proposed sites</p>', unsafe_allow_html=True)
    st.dataframe(
        pd.DataFrame(
            {
                "#": df["rank"],
                "+people": (df.new_people / 1000).round(1),
                "lat": df.lat.round(3),
                "lon": df.lon.round(3),
            }
        ),
        hide_index=True,
        height=min(620, 35 * (len(df) + 1) + 3),
        column_config={
            "#": st.column_config.NumberColumn(width=28),
            "+people": st.column_config.NumberColumn("+k ppl", width=52, format="%.1f"),
            "lat": st.column_config.NumberColumn(width=56, format="%.3f"),
            "lon": st.column_config.NumberColumn(width=56, format="%.3f"),
        },
    )
