"""Home — the product story: Understand → Evaluate → Optimize → Measure."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from .. import viz
from ..pareto import pareto_mask
from .components import hero_banner, tile
from .state import get_data, get_engine
from .theme import PALETTE


def render() -> None:
    data = get_data()
    engine = get_engine()
    if data is None:
        st.stop()

    hero_banner(
        "EcoPilot",
        "Smarter AI. Lower impact.",
        "Environmental intelligence for AI model selection — one deterministic decision system across routing, Pareto exploration, and fleet simulation.",
    )

    st.markdown(
        "AI users and organisations select models with almost no visibility "
        "into the environmental cost of their choices. Models differ widely "
        "in capability, speed, energy, water and carbon — **EcoPilot turns "
        "those trade-offs into an explicit, quality-constrained decision**.")
    st.markdown("")

    # ---- the logic: one system, four steps ---------------------------------
    c1, c2, c3, c4 = st.columns(4)
    sec_col = PALETTE["text_secondary"]
    with c1:
        st.markdown(f"""
<div class="eco-step-card">
<b>1 · Understand</b><br><span style="color:{sec_col};font-size:0.9rem;">
Analyse model quality and environmental data, with provenance.</span></div>
""", unsafe_allow_html=True)
    with c2:
        st.markdown(f"""
<div class="eco-step-card">
<b>2 · Evaluate</b><br><span style="color:{sec_col};font-size:0.9rem;">
Filter models with quality and operational constraints. Quality is a
requirement, never a currency.</span></div>
""", unsafe_allow_html=True)
    with c3:
        st.markdown(f"""
<div class="eco-step-card">
<b>3 · Optimize</b><br><span style="color:{sec_col};font-size:0.9rem;">
Find the most environmentally efficient eligible option — per task, per
priority.</span></div>
""", unsafe_allow_html=True)
    with c4:
        st.markdown(f"""
<div class="eco-step-card">
<b>4 · Measure</b><br><span style="color:{sec_col};font-size:0.9rem;">
Quantify savings and uncertainty against clearly defined baselines.</span></div>
""", unsafe_allow_html=True)
    st.markdown("")

    # ---- headline numbers from the data ------------------------------------
    view = data.model_view("Medium")
    carb = view["carbon_gco2e__combined__mean"].dropna()
    best_c = carb.min()
    worst_c = carb.max()
    t1, t2, t3, t4 = st.columns(4)
    with t1:
        tile("models analysed", f"{data.provenance.n_models}",
             f"{data.provenance.n_providers} providers", color=PALETTE["emerald"])
    with t2:
        tile("carbon spread per query", f"{worst_c / best_c:,.0f}×",
             f"from {best_c:.2f} g to {worst_c:.1f} g CO₂e", color=PALETTE["teal"])
    with t3:
        tile("daily snapshots", f"{data.provenance.n_snapshots}",
             f"{data.provenance.snapshot_min} → {data.provenance.snapshot_max}")
    with t4:
        n_elig = len(engine.recommend("coding", length="Medium", metric="carbon",
                                      profile="green").eligible)
        tile("pass 90% coding quality bar", f"{n_elig}",
             "models below threshold are excluded, not scored down", color=PALETTE["success"])

    st.markdown("")

    # ---- teaser: the efficiency landscape ----------------------------------
    st.markdown("### The efficiency landscape, at a glance")
    st.caption("Quality (Intelligence Index) vs carbon per query, Medium "
               "output length, per-model latest snapshot. The dotted line is "
               "the Pareto frontier — models below-left of it are dominated "
               "on both axes.")
    q = view.get("bench_intelligence_index")
    i = view.get("carbon_gco2e__combined__mean")
    df = pd.DataFrame({"q": q, "i": i}).dropna()
    if not df.empty:
        df["frontier"] = pareto_mask(df["q"], df["i"])
        fig = viz.pareto_scatter(
            df, quality_col="q", impact_col="i", frontier_col="frontier",
            impact_label="Carbon", impact_unit="gCO₂e", quality_label="Intelligence Index")
        st.plotly_chart(fig, width="stretch")

    st.markdown("### Where to start")
    cols = st.columns(5)
    with cols[0]:
        st.markdown(f"<div class='eco-card'><a href='/router' target='_self' style='color:{PALETTE['emerald']};font-weight:700;text-decoration:none;'>🧭 Smart Router</a><br><span style='color:{sec_col};font-size:0.85rem'>Primary decision engine</span></div>", unsafe_allow_html=True)
    with cols[1]:
        st.markdown(f"<div class='eco-card'><a href='/explorer' target='_self' style='color:{PALETTE['emerald']};font-weight:700;text-decoration:none;'>🔭 EcoExplorer</a><br><span style='color:{sec_col};font-size:0.85rem'>Pareto frontier analysis</span></div>", unsafe_allow_html=True)
    with cols[2]:
        st.markdown(f"<div class='eco-card'><a href='/simulator' target='_self' style='color:{PALETTE['emerald']};font-weight:700;text-decoration:none;'>🏢 EcoSimulator</a><br><span style='color:{sec_col};font-size:0.85rem'>Organisational savings</span></div>", unsafe_allow_html=True)
    with cols[3]:
        st.markdown(f"<div class='eco-card'><a href='/agent' target='_self' style='color:{PALETTE['emerald']};font-weight:700;text-decoration:none;'>🤖 EcoAgent</a><br><span style='color:{sec_col};font-size:0.85rem'>Budgeted escalation demo</span></div>", unsafe_allow_html=True)
    with cols[4]:
        st.markdown(f"<div class='eco-card'><a href='/methodology' target='_self' style='color:{PALETTE['emerald']};font-weight:700;text-decoration:none;'>🔬 Data & Methodology</a><br><span style='color:{sec_col};font-size:0.85rem'>Validation & provenance</span></div>", unsafe_allow_html=True)
