"""Home — the product story: Understand → Evaluate → Optimize → Measure."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from ..pareto import pareto_mask
from .state import get_data, get_engine
from .. import viz


def render() -> None:
    data = get_data()
    engine = get_engine()
    if data is None:
        st.stop()

    st.markdown(
        """
        <div style="padding:2.2rem 2rem; border-radius:16px; margin-bottom:1.5rem;
             background:linear-gradient(120deg,#052e22 0%,#0b4a35 55%,#0e9f6e 160%);">
          <h1 style="color:#ffffff; margin:0; font-size:2.6rem;">EcoPilot</h1>
          <p style="color:#d3f5e6; font-size:1.25rem; margin:0.4rem 0 0;">
            Smarter AI. Lower impact.</p>
          <p style="color:#9fd8bf; font-size:0.95rem; margin:0.7rem 0 0;">
            Environmental intelligence for AI model selection — one decision
            system, not five dashboards.</p>
        </div>
        """, unsafe_allow_html=True)

    st.markdown(
        "AI users and organisations select models with almost no visibility "
        "into the environmental cost of their choices. Models differ widely "
        "in capability, speed, energy, water and carbon — **EcoPilot turns "
        "those trade-offs into an explicit, quality-constrained decision**.")
    st.markdown("")

    # ---- the logic: one system, four steps ---------------------------------
    c1, c2, c3, c4 = st.columns(4)
    with c1:
        st.markdown("""
<div style="border-top:4px solid #0e9f6e; padding-top:10px;">
<b>1 · Understand</b><br><span style="color:#6b7280;font-size:0.9rem;">
Analyse model quality and environmental data, with provenance.</span></div>
""", unsafe_allow_html=True)
    with c2:
        st.markdown("""
<div style="border-top:4px solid #0e9f6e; padding-top:10px;">
<b>2 · Evaluate</b><br><span style="color:#6b7280;font-size:0.9rem;">
Filter models with quality and operational constraints. Quality is a
requirement, never a currency.</span></div>
""", unsafe_allow_html=True)
    with c3:
        st.markdown("""
<div style="border-top:4px solid #0e9f6e; padding-top:10px;">
<b>3 · Optimize</b><br><span style="color:#6b7280;font-size:0.9rem;">
Find the most environmentally efficient eligible option — per task, per
priority.</span></div>
""", unsafe_allow_html=True)
    with c4:
        st.markdown("""
<div style="border-top:4px solid #0e9f6e; padding-top:10px;">
<b>4 · Measure</b><br><span style="color:#6b7280;font-size:0.9rem;">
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
        viz_tile(f"{data.provenance.n_models}", "models analysed",
                 f"{data.provenance.n_providers} providers")
    with t2:
        viz_tile(f"{worst_c / best_c:,.0f}×", "carbon spread per query",
                 f"from {best_c:.2f} g to {worst_c:.1f} g CO₂e")
    with t3:
        viz_tile(f"{data.provenance.n_snapshots}", "daily snapshots",
                 f"{data.provenance.snapshot_min} → {data.provenance.snapshot_max}")
    with t4:
        n_elig = len(engine.recommend("coding", length="Medium", metric="carbon",
                                      profile="green").eligible)
        viz_tile(f"{n_elig}", "models pass a 90% coding quality bar",
                 "the rest are excluded, not scored down")

    st.markdown("")

    # ---- teaser: the efficiency landscape ----------------------------------
    st.markdown("### The efficiency landscape, at a glance")
    st.caption("Quality (Intelligence Index) vs carbon per query, Medium "
               "output length, per-model latest snapshot. The dotted line is "
               "the Pareto frontier — models below-left of it are dominated "
               "on both axes.")
    from ..pareto import pareto_mask
    import pandas as pd
    q = view.get("bench_intelligence_index")
    i = view.get("carbon_gco2e__combined__mean")
    df = pd.DataFrame({"q": q, "i": i}).dropna()
    if not df.empty:
        df["frontier"] = pareto_mask(df["q"], df["i"])
        fig = viz.pareto_scatter(
            df, quality_col="q", impact_col="i", frontier_col="frontier",
            impact_label="Carbon", impact_unit="gCO₂e", quality_label="Intelligence Index")
        st.plotly_chart(fig, use_container_width=True)

    st.markdown("### Where to start")
    cols = st.columns(5)
    with cols[0]:
        st.markdown("[🧭 **Smart Router**](/router)\n\n<span style='color:#6b7280;font-size:0.85rem'>Get a recommendation</span>", unsafe_allow_html=True)
    with cols[1]:
        st.markdown("[🔭 **EcoExplorer**](/explorer)\n\n<span style='color:#6b7280;font-size:0.85rem'>Pareto analysis</span>", unsafe_allow_html=True)
    with cols[2]:
        st.markdown("[🏢 **EcoSimulator**](/simulator)\n\n<span style='color:#6b7280;font-size:0.85rem'>Organisational savings</span>", unsafe_allow_html=True)
    with cols[3]:
        st.markdown("[🤖 **EcoAgent**](/agent)\n\n<span style='color:#6b7280;font-size:0.85rem'>Budgeted escalation demo</span>", unsafe_allow_html=True)
    with cols[4]:
        st.markdown("[🔬 **Data & Methodology**](/methodology)\n\n<span style='color:#6b7280;font-size:0.85rem'>Validation & provenance</span>", unsafe_allow_html=True)


def viz_tile(value: str, label: str, hint: str) -> None:
    st.markdown(
        f"""
        <div style="border:1px solid #e5e7eb; border-radius:12px; padding:14px 16px;">
          <div style="font-size:1.9rem; font-weight:800; color:#052e22;">{value}</div>
          <div style="font-size:0.85rem; color:#374151;">{label}</div>
          <div style="font-size:0.75rem; color:#9ca3af;">{hint}</div>
        </div>
        """, unsafe_allow_html=True)
