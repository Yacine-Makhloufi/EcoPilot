"""Adaptive EcoAgent — constraint-based escalation under a carbon budget."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from .. import agent, viz
from ..tasks import TASKS
from .components import data_banner, provenance_block, section
from .state import get_data, get_engine


def render() -> None:
    data = get_data()
    engine = get_engine()
    if data is None:
        st.stop()

    st.title("Adaptive EcoAgent")
    st.caption("Escalate on validation outcomes, not on a model's "
               "self-reported confidence. Start green, validate every answer, "
               "escalate only on failure — and stop at the environmental budget.")
    data_banner(data)

    st.warning(
        "**Controlled demonstration.** The carbon cost of every attempt is a "
        "real value from the dataset. The *validation outcomes* are "
        "pre-recorded (keyed to model size class) — no live LLM is called. "
        "Swapping in a real validator (unit tests, JSON schema, rule checks) "
        "only requires replacing `validate_answer()` in `ecopilot/agent.py`.",
        icon="🎬")

    # ---- case selection ------------------------------------------------------
    case_cols = st.columns(len(agent.DEMO_CASES))
    chosen_idx = st.session_state.get("agent_case", 0)
    for i, (col, case) in enumerate(zip(case_cols, agent.DEMO_CASES)):
        with col:
            try:
                is_sel = i == chosen_idx
                st.markdown(
                    f"""
<div style="border:2px solid {'#0e9f6e' if is_sel else '#e5e7eb'};
     border-radius:12px; padding:12px 14px; height:100%;
     background:{'#f0fdf7' if is_sel else '#ffffff'}; cursor:pointer;">
  <b>{case.title}</b>
  <div style="color:#6b7280; font-size:0.82rem; margin-top:4px;">
  {TASKS[case.task_key].label} · {case.length} output</div>
</div>""", unsafe_allow_html=True)
                if st.button("Select", key=f"case_{i}",
                             use_container_width=True):
                    st.session_state["agent_case"] = i
                    st.rerun()
            except Exception:
                pass

    case = agent.DEMO_CASES[chosen_idx]

    st.markdown(f"**Task:** *{case.prompt}*")
    st.markdown(f"**Validation check:** {case.validation}")

    c1, c2 = st.columns(2)
    with c1:
        budget = st.slider("Carbon budget for this request (gCO₂e)",
                           1.0, 40.0, case.budget_default_g, 0.5)
    with c2:
        st.markdown("")
        st.markdown(
            f"<div style='color:#6b7280; font-size:0.9rem; padding-top:6px;'>"
            f"The ladder starts at the greenest model that clears a "
            f"55% quality bar and escalates until validation passes or the "
            f"budget is spent.</div>", unsafe_allow_html=True)

    # ---- run ------------------------------------------------------------------
    if st.button("▶ Run the escalation", type="primary"):
        with st.spinner("Running attempts against the validation check…"):
            st.session_state["agent_run"] = agent.run_case(
                data, engine, case, budget_g=budget)

    run = st.session_state.get("agent_run")
    if run is None or run.case.key != case.key:
        st.info("Press **Run the escalation** to trace the attempt ladder.")
    else:
        st.markdown(f"**Result:** {run.stopped_because}")
        spent = run.total_cost_g
        left, right = st.columns([1, 2])
        with left:
            st.plotly_chart(viz.budget_gauge(spent, run.budget_g),
                            use_container_width=True)
            st.markdown(
                f"""
<div style="color:#374151; font-size:0.9rem;">
<b>Total spent:</b> {spent:.2f} gCO₂e across {len(run.attempts)} attempt(s)<br>
<b>Validated by:</b> {run.validated_by or "— none —"}<br>
<b>Frontier shortcut:</b> {run.frontier_model or "—"} at
{run.frontier_cost_g:.2f} gCO₂e
</div>""", unsafe_allow_html=True)
            if run.validated_by and run.frontier_cost_g > 0:
                st.success(
                    f"Adaptive escalation delivered a **validated** answer for "
                    f"**{run.savings_vs_frontier:.0%} less carbon** than "
                    f"routing straight to the strongest model."
                    if not pd.isna(run.savings_vs_frontier) else "")
        with right:
            section("Escalation history")
            rows = [{
                "step": a.step,
                "model": a.model,
                "size": a.size,
                "carbon cost (g)": a.cost_g,
                "cumulative (g)": a.cumulative_g,
                "validation": "✔ passed" if a.passed else "✖ failed",
                "budget": "⚠ exceeded" if a.budget_exceeded else "ok",
            } for a in run.attempts]
            st.dataframe(pd.DataFrame(rows), use_container_width=True,
                         hide_index=True)

    # ---- why this design --------------------------------------------------------
    with st.expander("Why validation-based escalation instead of "
                     "self-reported confidence?"):
        st.markdown(
            "A model saying \"I'm 95% confident\" does not mean its answer "
            "has a 95% chance of being correct. EcoPilot therefore escalates "
            "on **checkable outcomes**: code that runs against unit tests, "
            "answers that parse as the required structure, required fields "
            "that are present, rules that hold. Every attempt spends real "
            "budget from the dataset, so the cost of \"try small, verify, "
            "escalate\" is explicit instead of hidden.")

    provenance_block(data, {"attempt costs": "per-query carbon, Combined "
                                             "scenario, case output length"})
