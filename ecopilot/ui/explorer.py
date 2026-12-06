"""EcoExplorer — Pareto frontier and model efficiency landscape."""

from __future__ import annotations

import numpy as np
import pandas as pd
import streamlit as st

from ..data import ENV_METRICS, LENGTH_ORDER
from ..engine import DecisionEngine
from ..pareto import dominators, pareto_mask
from ..tasks import TASKS, TASK_ORDER
from .. import viz
from .components import data_banner, provenance_block, section
from .state import get_data, get_engine


def render() -> None:
    data = get_data()
    engine = get_engine()
    if data is None:
        st.stop()

    st.title("EcoExplorer")
    st.caption("Which models are genuinely efficient — and which are dominated "
               "on both quality and environmental impact? Switch metrics "
               "freely; units are never mixed into one unexplained axis.")
    data_banner(data)

    c1, c2, c3 = st.columns([2, 2, 2])
    with c1:
        task_key = st.selectbox("Task (defines the quality benchmark)",
                                TASK_ORDER,
                                format_func=lambda k: TASKS[k].label)
    with c2:
        metric = st.selectbox("Environmental metric", list(ENV_METRICS),
                              format_func=lambda m: ENV_METRICS[m][1])
    with c3:
        length = st.selectbox("Output length", LENGTH_ORDER, index=1)

    m_label, m_unit = ENV_METRICS[metric][1], ENV_METRICS[metric][2]
    qkey = ENV_METRICS[metric][0]
    mean_col = f"{qkey}__combined__mean"
    std_col = f"{qkey}__combined__std"

    view = data.model_view(length)
    bench = data.benchmark_scores(length)
    task = TASKS[task_key]
    bench_key = DecisionEngine._select_benchmark(task, bench)

    if bench_key is None:
        st.error("No benchmark data for this task.")
        st.stop()

    df = pd.DataFrame({
        "quality": bench.get(bench_key, pd.Series(dtype=float)),
        "impact": view.get(mean_col, pd.Series(dtype=float)),
        "std": view.get(std_col, pd.Series(dtype=float)),
        "company": view.get("company", ""),
        "size": view.get("size", ""),
    }).dropna(subset=["quality", "impact"])

    if df.empty:
        st.error("No models with both a quality score and impact data for "
                 "this combination.")
        st.stop()

    df["frontier"] = pareto_mask(df["quality"], df["impact"])

    t1, t2, t3 = st.columns(3)
    with t1:
        st.metric("Models on the frontier", int(df["frontier"].sum()))
    with t2:
        st.metric("Dominated models", int((~df["frontier"]).sum()))
    with t3:
        st.metric("Quality benchmark", bench_key)

    fig = viz.pareto_scatter(
        df.sort_index(), quality_col="quality", impact_col="impact",
        frontier_col="frontier", impact_label=m_label,
        impact_unit=m_unit.split()[0],
        quality_label=bench_key.replace("_", " ").title())
    st.plotly_chart(fig, use_container_width=True)

    # ---- dominated table ---------------------------------------------------
    section("Dominated models — and what dominates them",
            "A dominated model is beaten on quality AND impact by at least "
            "one other model. These are your quick wins: replacing them "
            "costs nothing.")
    dom_rows = []
    for model in df.index[~df["frontier"]]:
        doms = dominators(model, df["quality"], df["impact"])
        if doms:
            best_dom = doms[0]
            imp_gain = (df.at[model, "impact"] - df.at[best_dom, "impact"]) \
                / df.at[model, "impact"]
            dom_rows.append({
                "model": model,
                "quality": round(df.at[model, "quality"], 1),
                f"{m_label} / query": round(df.at[model, "impact"], 4),
                "dominated by": best_dom,
                "its quality": round(df.at[best_dom, "quality"], 1),
                "its impact": round(df.at[best_dom, "impact"], 4),
                f"{m_label} saved": f"{imp_gain:.0%}",
            })
    if dom_rows:
        st.dataframe(pd.DataFrame(dom_rows), use_container_width=True,
                     height=300)
    else:
        st.info("No dominated models for this combination — every model "
                "offers a distinct quality/impact trade-off.")

    # ---- model comparison ----------------------------------------------------
    section("Compare models side by side")
    selected = st.multiselect(
        "Pick 2–6 models", list(df.index),
        default=list(df.index[df["frontier"]])[:3])
    if len(selected) >= 2:
        comp = df.loc[selected].copy()
        comp_out = pd.DataFrame({
            "model": comp.index,
            "company": comp["company"].values,
            "size": comp["size"].values,
            f"quality ({bench_key})": comp["quality"].round(1).values,
            f"{m_label} / query": comp["impact"].round(4).values,
            "± reported std": comp["std"].round(4).values,
            "on frontier": ["yes" if f else "no" for f in comp["frontier"]],
        })
        c_left, c_right = st.columns([3, 2])
        with c_left:
            st.dataframe(comp_out.set_index("model"), use_container_width=True)
        with c_right:
            fig2 = viz.savings_bars(
                [m for m in comp.index],
                [max(0.0, 1 - comp.at[m, "impact"] / comp["impact"].max())
                 for m in comp.index],
                m_label, m_unit)
            fig2.update_layout(yaxis_title=f"vs most impactful selected")
            st.plotly_chart(fig2, use_container_width=True)

    provenance_block(data, {
        "task": task.label, "benchmark": bench_key,
        "metric": f"{m_label} ({m_unit}, Combined scenario)",
        "length": length})
