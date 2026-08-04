"""IPV review dashboard (Streamlit).

Read-only over the SQLite results store: pick an as-of date, see the
adjustment headline, deviation chart, hierarchy split and the ranked
findings queue. Presentation layer only; every number comes from the
pipeline.

    streamlit run app/dashboard.py
"""
import sys
from pathlib import Path

import pandas as pd
import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from ipv_toolkit.db import get_engine, read_df  # noqa: E402

# categorical palette (validated for CVD safety; slots 1-3 all-pairs safe)
C_BLUE, C_ORANGE, C_AQUA = "#2a78d6", "#eb6834", "#1baf7a"
S_CRIT, S_WARN = "#d03b3b", "#fab219"

st.set_page_config(page_title="IPV & Fair Value Toolkit", layout="wide")
engine = get_engine()

dates = read_df(engine, "SELECT DISTINCT as_of FROM ipv_results ORDER BY as_of")
if dates.empty:
    st.warning("No results yet. Run: ipv generate && ipv run --as-of 2026-08-04")
    st.stop()

st.title("IPV & Fair Value review")
as_of = st.sidebar.selectbox("As-of date", dates["as_of"].tolist(),
                             index=len(dates) - 1)
classes = read_df(engine, "SELECT DISTINCT asset_class FROM ipv_results "
                          "WHERE as_of = :d", {"d": as_of})["asset_class"].tolist()
picked = st.sidebar.multiselect("Asset classes", classes, default=classes)

res = read_df(engine, "SELECT * FROM ipv_results WHERE as_of = :d", {"d": as_of})
res = res[res["asset_class"].isin(picked)]
fnd = read_df(engine,
              "SELECT severity_rank, check_name, severity_band, instrument_id, "
              "detail FROM v_findings_ranked WHERE as_of = :d "
              "ORDER BY severity_rank", {"d": as_of})

total_adj = res["ipv_adjustment_usd"].sum() + res["closeout_adjustment_usd"].sum()
k1, k2, k3, k4 = st.columns(4)
k1.metric("Total FV adjustment (USD)", f"{total_adj:,.0f}")
k2.metric("IPV breaches", int(res["breach"].sum()))
k3.metric("Findings", len(fnd))
k4.metric("Level 3 instruments", int((res["level"] == 3).sum()))

left, right = st.columns([3, 2])

with left:
    st.subheader("Desk mark vs consensus, deviation in bps")
    chart = res.dropna(subset=["deviation_bps"]).sort_values("deviation_bps")
    chart = chart.set_index("instrument_id")
    colors = [S_CRIT if b else C_BLUE for b in chart["breach"]]
    st.bar_chart(chart[["deviation_bps"]], color=None, height=320)
    breached = chart[chart["breach"] == 1]
    if len(breached):
        st.caption("Tolerance breaches: "
                   + ", ".join("%s (%+.0f bps)" % (i, d)
                               for i, d in breached["deviation_bps"].items()))

with right:
    st.subheader("Fair value hierarchy")
    lv = res["level"].value_counts().sort_index()
    lv.index = ["Level %d" % i for i in lv.index]
    st.bar_chart(lv, height=320)

st.subheader("Findings queue, most severe first")


def band_style(v):
    fill = {"HIGH": "#f8cbad", "MEDIUM": "#ffe699", "LOW": "#c6e0b4"}.get(v, "")
    return "background-color: %s; color: #0b0b0b" % fill if fill else ""


if len(fnd):
    st.dataframe(fnd.style.map(band_style, subset=["severity_band"]),
                 use_container_width=True, hide_index=True)
else:
    st.success("No findings for this run.")

st.subheader("IPV results")
show = res[["instrument_id", "asset_class", "desk_mark", "consensus",
            "fresh_sources", "dispersion_bps", "deviation_bps",
            "tolerance_bps", "breach", "level", "ipv_adjustment_usd",
            "closeout_adjustment_usd"]]
st.dataframe(show, use_container_width=True, hide_index=True)
