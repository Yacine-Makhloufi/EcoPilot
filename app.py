"""
EcoPilot — Smarter AI. Lower Impact.
Environmental intelligence for AI model selection.

One coherent decision system (not five dashboards):
    Smart Router · EcoExplorer · EcoSimulator · Adaptive EcoAgent
    + Prompt Efficiency Assistant as a utility, and a Data & Methodology
    audit page.

Run:  streamlit run app.py
"""

from __future__ import annotations

import streamlit as st

from ecopilot.ui import (agent_ui, assistant_ui, explorer, home, methodology,
                         router, simulator_ui)
from ecopilot.ui.state import get_data

st.set_page_config(
    page_title="EcoPilot — Smarter AI. Lower Impact.",
    page_icon="🌱",
    layout="wide",
    initial_sidebar_state="expanded",
)

# Data loads once, cached; a missing file shows a clear error.
data = get_data()

if data is not None:
    # Sidebar identity + data status
    with st.sidebar:
        st.markdown(
            """
            <div style="padding:0.9rem 0.6rem; border-radius:12px;
                        background:linear-gradient(120deg,#052e22,#0b4a35);
                        margin-bottom:0.8rem;">
              <div style="color:#ffffff; font-weight:800; font-size:1.15rem;">
                🌱 EcoPilot</div>
              <div style="color:#9fd8bf; font-size:0.78rem;">
                Smarter AI. Lower impact.</div>
            </div>
            """, unsafe_allow_html=True)
        if data.is_synthetic:
            st.markdown(
                "<span style='background:#fef3c7;color:#92400e;padding:2px 8px;"
                "border-radius:999px;font-size:0.72rem;font-weight:600;'>"
                "SYNTHETIC FALLBACK DATA</span>", unsafe_allow_html=True)
        else:
            st.markdown(
                "<span style='background:#dcfce7;color:#166534;padding:2px 8px;"
                "border-radius:999px;font-size:0.72rem;font-weight:600;'>"
                "OFFICIAL DATASET</span>", unsafe_allow_html=True)
        st.caption(f"{data.provenance.n_models} models · "
                   f"{data.provenance.n_snapshots} snapshots · "
                   f"{data.provenance.n_providers} providers")
        st.caption("Quality-constrained green routing. Missing data is never "
                   "imputed; every number carries its provenance.")

    pages = {
        "EcoPilot": [
            st.Page(home.render, title="Home", icon="🏠", url_path="home",
                    default=True),
            st.Page(router.render, title="Smart Router", icon="🧭",
                    url_path="router"),
            st.Page(explorer.render, title="EcoExplorer", icon="🔭",
                    url_path="explorer"),
        ],
        "Scale & automation": [
            st.Page(simulator_ui.render, title="EcoSimulator", icon="🏢",
                    url_path="simulator"),
            st.Page(agent_ui.render, title="Adaptive EcoAgent", icon="🤖",
                    url_path="agent"),
        ],
        "Utilities & trust": [
            st.Page(assistant_ui.render, title="Prompt Assistant", icon="✂️",
                    url_path="assistant"),
            st.Page(methodology.render, title="Data & Methodology", icon="🔬",
                    url_path="methodology"),
        ],
    }
    st.navigation(pages).run()
