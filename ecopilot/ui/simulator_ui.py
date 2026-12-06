"""EcoSimulator — organisational-scale projections with a traceable calc."""

from __future__ import annotations

import numpy as np
import pandas as pd
import streamlit as st

from .. import simulator, viz
from ..data import ENV_METRICS, LENGTH_ORDER
from ..tasks import TASKS, TASK_ORDER
from .components import data_banner, provenance_block, section
from .state import get_data, get_engine

DEFAULT_MIX = {           # task_key -> (share %, output length)
    "coding": (40, "Medium"),
    "general": (30, "Short"),
    "reasoning": (20, "Long"),
    "tool_use": (10, "Long"),
}


def render() -> None:
    data = get_data()
    engine = get_engine()
    if data is None:
        st.stop()

    st.title("EcoSimulator")
    st.caption("One request is grams. A million requests a month is tonnes. "
               "Model your workload, then compare your current deployment "
               "with quality-constrained green routing.")
    data_banner(data)

    with st.container(border=True):
        c1, c2 = st.columns([1, 2])
        with c1:
            volume = st.number_input(
                "AI requests per month", min_value=1_000, max_value=500_000_000,
                value=1_000_000, step=100_000,
                help="Total across all tasks in the table.")
            metric = st.selectbox("Environmental metric", list(ENV_METRICS),
                                  format_func=lambda m: ENV_METRICS[m][1])
            # default: the strongest model overall — the naive "route
            # everything to the flagship" deployment most organisations start from
            view = data.model_view("Medium")
            intel = view.get("bench_intelligence_index")
            if intel is not None and intel.notna().any():
                default_current = intel.idxmax()
            else:
                default_current = data.models()[0]
            current_model = st.selectbox(
                "Model you use today (everything routes to it)",
                data.models(),
                index=data.models().index(default_current))
            cons = st.slider("Conservative quality bar", 80, 100, 95, 1,
                             format="%d%%") / 100.0
            aggr = st.slider("Aggressive quality bar", 50, 95, 85, 1,
                             format="%d%%") / 100.0
        with c2:
            st.markdown("**Workload mix** — edit shares (%) and output lengths. "
                        "Shares are normalised automatically.")
            mix_df = pd.DataFrame([
                {"task": TASKS[k].label, "share %": v[0], "output length": v[1]}
                for k, v in DEFAULT_MIX.items()
            ] + [{"task": TASKS[k].label, "share %": 0, "output length": "Medium"}
                 for k in TASK_ORDER if k not in DEFAULT_MIX])
            edited = st.data_editor(
                mix_df, use_container_width=True, hide_index=True,
                column_config={
                    "task": st.column_config.TextColumn(disabled=True),
                    "share %": st.column_config.NumberColumn(
                        min_value=0, max_value=100, step=5),
                    "output length": st.column_config.SelectboxColumn(
                        options=list(LENGTH_ORDER)),
                })

    # build task lines from the editor
    label_to_key = {TASKS[k].label: k for k in TASK_ORDER}
    total_share = edited["share %"].sum()
    lines = []
    for _, row in edited.iterrows():
        key = label_to_key.get(row["task"])
        if key and row["share %"] > 0 and total_share > 0:
            lines.append(simulator.TaskLine(
                task_key=key,
                share=float(row["share %"]) / total_share,
                length=row["output length"]))
    if not lines:
        st.error("Give at least one task a non-zero share.")
        st.stop()

    results = simulator.simulate(
        data, engine, volume_per_month=int(volume), lines=lines,
        current_model=current_model, metric=metric,
        conservative=cons, aggressive=aggr)

    m_label = ENV_METRICS[metric][1]
    cur, cons_res, aggr_res = results
    best_res = min((cons_res, aggr_res),
                   key=lambda r: r.annual_carbon_kg)

    # ---- headline ----------------------------------------------------------
    sv = simulator.savings_vs_current(cur, best_res)
    t1, t2, t3, t4 = st.columns(4)
    with t1:
        st.metric("Current deployment", f"{cur.annual_carbon_kg:,.0f} kg",
                  f"CO₂e / year", border=True)
    with t2:
        st.metric("Conservative routing", f"{cons_res.annual_carbon_kg:,.0f} kg",
                  delta=f"{-simulator.savings_vs_current(cur, cons_res)['carbon']:+.0%} CO₂e",
                  border=True)
    with t3:
        st.metric("Aggressive routing", f"{aggr_res.annual_carbon_kg:,.0f} kg",
                  delta=f"{-sv['carbon']:+.0%} CO₂e", border=True)
    with t4:
        st.metric("Annual saving (best scenario)",
                  f"{sv['carbon']:.0%}", f"≈ {cur.annual_carbon_kg - best_res.annual_carbon_kg:,.0f} kg CO₂e",
                  border=True)

    for res in results:
        for w in res.warnings:
            st.warning(f"**{res.name}:** {w}")

    # ---- charts --------------------------------------------------------------
    section("Annual projections by scenario")
    chart_cols = st.columns(3)
    with chart_cols[0]:
        st.plotly_chart(viz.scenario_bars(results, "annual_carbon_kg",
                                          "Carbon emissions", "kg CO₂e"),
                        use_container_width=True)
    with chart_cols[1]:
        st.plotly_chart(viz.scenario_bars(results, "annual_energy_kwh",
                                          "Energy consumption", "kWh"),
                        use_container_width=True)
    with chart_cols[2]:
        st.plotly_chart(viz.scenario_bars(results, "annual_water_l",
                                          "Water consumption", "L"),
                        use_container_width=True)

    # ---- the calculation, shown -----------------------------------------------
    section("Show the calculation",
            "Every projection is traceable to volume × task share × per-query "
            "impact × model allocation. Nothing is a black box.")
    scenario_names = {"Current deployment": "current",
                      "Conservative optimisation": "conservative",
                      "Aggressive optimisation": "aggressive"}
    for res in results:
        key = scenario_names.get(res.name, res.name)
        with st.expander(f"{res.name}"
                         + (f" — quality bar {res.quality_bar:.0%}"
                            if res.quality_bar else " — all traffic on one model")):
            if res.trace is not None:
                st.dataframe(res.trace, use_container_width=True, hide_index=True)
                st.caption(
                    f"Annual carbon reported with reported uncertainty: "
                    f"{res.annual_carbon_kg:,.0f} ± {res.annual_carbon_std_kg:,.0f} kg CO₂e "
                    "(per-query standard deviations combined in quadrature).")

    # ---- equivalents ------------------------------------------------------------
    section("What the saving means")
    saved_kg = max(0.0, cur.annual_carbon_kg - best_res.annual_carbon_kg)
    if saved_kg > 0:
        for label, value in simulator.carbon_equivalents(saved_kg):
            st.markdown(f"- **{value}** — {label}")
        st.caption("Indicative factors: 4.6 tCO₂e per gasoline car per year; "
                   "1.0 tCO₂e per one-way transatlantic flight.")
    else:
        st.info("Your current deployment is already at or below the optimised "
                "scenarios — green routing starts from a quality bar, and "
                "there may be nothing cheaper that clears it.")

    # ---- integrity notes ----------------------------------------------------------
    with st.expander("Integrity notes — how these numbers are computed"):
        st.markdown(
            f"- Per-query impacts come from the dataset's **Combined scenario** "
            f"(50% Min + 50% Max) at each task's output length, from each "
            f"model's latest snapshot.\n"
            f"- The dataset's impact values **already include the host grid's "
            f"carbon intensity (CIF)** — EcoPilot never multiplies by a grid "
            f"factor again.\n"
            f"- Optimised scenarios route each task to the greenest model that "
            f"clears the quality bar on that task's benchmark "
            f"(conservative {cons:.0%}, aggressive {aggr:.0%}).\n"
            f"- These are **modelled projections**, not measurements: they "
            f"assume the stated volume, mix and the dataset's per-query "
            f"estimates.")
    provenance_block(data, {"metric": f"{m_label}, Combined scenario",
                            "volume": f"{volume:,}/month"})
