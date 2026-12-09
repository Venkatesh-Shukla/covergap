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

left, right = st.columns([3, 1])
with left:
    st_folium(
        coverage_map(sc, df, title=f"{region}: {len(picks)} new sites ({model} plan)"),
        height=640,
        use_container_width=True,
    )
with right:
    st.subheader("Proposed sites")
    st.dataframe(
        pd.DataFrame(
            {
                "#": df["rank"],
                "lat": df.lat.round(4),
                "lon": df.lon.round(4),
                "elev m": df.elev_m.round(0),
                "+people": df.new_people.round(0),
            }
        ),
        hide_index=True,
    )
