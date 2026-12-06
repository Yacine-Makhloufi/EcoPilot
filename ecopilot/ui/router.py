"""Smart Router — the core EcoPilot experience.

Task → quality bar → priority → recommendation with explainability,
dual baselines and data confidence.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
import streamlit as st

from ..data import ENV_METRICS, LENGTH_ORDER
from ..engine import (DecisionEngine, alternatives, confidence, explain,
                      PRIORITY_PROFILES)
from ..tasks import TASKS, TASK_ORDER, classify_text, task_for
from .. import viz
from .components import (confidence_badge, data_banner, provenance_block,
                         section, tile)
from .state import get_data, get_engine

EXAMPLES = {
    "Write a Python function that sorts a list of objects by date.": "coding",
    "Diagnose why our deployment pipeline became slow after the migration.": "reasoning",
    "Solve this integral and show every step: ∫ x·e^x dx.": "math",
    "Answer in a JSON object with exactly the keys title, summary, tags.": "instruction",
    "Summarise this 40-page transcript and extract every action item.": "long_context",
    "Plan and book the cheapest 3-stop itinerary using the travel API.": "tool_use",
    "Draft a friendly out-of-office email for next week.": "general",
}


def render() -> None:
    data = get_data()
    engine = get_engine()
    if data is None:
        st.stop()

    st.title("Smart Router")
    st.caption("Which model should run this task — with enough quality, at the "
               "lowest environmental cost? Quality is a requirement, not a "
               "currency that can buy a greener score.")
    data_banner(data)

    # ------------------------------------------------------------------ inputs
    with st.container(border=True):
        col_in, col_cfg = st.columns([3, 2])

        with col_in:
            default_example = list(EXAMPLES)[0]
            task_text = st.text_area(
                "Your task (classified automatically — you can override)",
                value=st.session_state.get("task_text", default_example),
                height=110,
                help="Type the request you would send to an AI model. "
                     "EcoPilot classifies it into a task family and picks the "
                     "matching benchmark.")
            detected_key, det_conf = classify_text(task_text)
            task = TASKS[detected_key]
            override = st.selectbox(
                "Task type",
                TASK_ORDER,
                index=TASK_ORDER.index(detected_key),
                format_func=lambda k: f"{TASKS[k].label} — quality measured on "
                                      f"{', '.join(TASKS[k].benchmarks[:2])}")
            if override != detected_key:
                task = TASKS[override]
                st.caption(f"Manual override: **{task.label}**")
            else:
                conf_txt = f" ({det_conf:.0%} keyword agreement)" if det_conf else ""
                st.caption(f"Detected: **{task.label}**{conf_txt}")

        with col_cfg:
            metric = st.radio("Environmental metric", list(ENV_METRICS),
                              format_func=lambda m: ENV_METRICS[m][1],
                              horizontal=True)
            profile = st.radio(
                "Priority", list(PRIORITY_PROFILES),
                format_func=lambda p: PRIORITY_PROFILES[p]["label"],
                horizontal=True)
            length = st.selectbox("Expected output length", LENGTH_ORDER, index=1,
                                  help="Output tokens: Short=300, Medium=1,000, "
                                       "Long=1,500, Extra Long=2,000")
            threshold_pct = st.slider(
                "Quality bar (share of the best available score)",
                50, 100, 90, 5, format="%d%%",
                help="Models scoring below this share of the best model's "
                     "benchmark score are excluded outright.")
            threshold = threshold_pct / 100.0
            with st.expander("Optional hard constraints"):
                use_ttft = st.checkbox("Maximum time to first token")
                max_ttft = st.slider("Seconds", 0.5, 240.0, 10.0, 0.5,
                                     disabled=not use_ttft)
                use_floor = st.checkbox("Absolute quality floor (0–100)")
                floor = st.slider("Minimum score", 0, 100, 60,
                                  disabled=not use_floor)
            current_model = st.selectbox(
                "Model you use today (optional baseline)",
                ["(none)"] + data.models(),
                help="EcoPilot always compares against the strongest eligible "
                     "model; add your current model to also see savings "
                     "against your actual deployment.")

    st.divider()

    # ------------------------------------------------------------- recommend
    rec = engine.recommend(
        task.key, length=length, metric=metric, profile=profile,
        threshold_ratio=threshold,
        max_ttft_s=max_ttft if use_ttft else None,
        min_quality=float(floor) if use_floor else None)

    m_label, m_unit = ENV_METRICS[metric][1], ENV_METRICS[metric][2]
    qkey = ENV_METRICS[metric][0]

    if rec.best is None:
        st.error("No eligible model. Lower the quality bar, relax constraints, "
                 "or check benchmark availability on the Data & Methodology page.")
        _rejected_table(rec)
        return

    best = rec.best
    qb = rec.quality_baseline          # strongest eligible model
    cur = (rec.by_model(current_model) if current_model != "(none)" else None)

    # ---- headline card -----------------------------------------------------
    st.success(f"Recommended: **{best.model}** — {best.company} · {best.size} "
               f"model on {best.host} · snapshot {best.snapshot}")

    t1, t2, t3, t4, t5 = st.columns(5)
    with t1:
        qr = DecisionEngine.quality_retained(best, qb)
        tile("Quality retained", f"{qr:.0%}" if not np.isnan(qr) else "n/a",
             f"{best.quality:.1f} on {rec.benchmark_key}")
    with t2:
        sv_q = DecisionEngine.savings(best, qb, metric)
        tile(f"{m_label} vs best model", f"−{sv_q:.0%}" if sv_q > 0 else f"+{abs(sv_q):.0%}",
             f"vs {qb.model} ({m_unit})" if qb else "",
             color="#0e9f6e" if sv_q > 0 else "#f59e0b")
    with t3:
        if cur is not None:
            sv_c = DecisionEngine.savings(best, cur, metric)
            tile(f"{m_label} vs your model", f"−{sv_c:.0%}" if sv_c > 0 else f"+{abs(sv_c):.0%}",
                 f"vs {cur.model} (current)",
                 color="#0e9f6e" if sv_c > 0 else "#f59e0b")
        else:
            tile("vs your model", "—", "select your current model above")
    with t4:
        tile("Latency", f"{best.ttft_s:.1f} s" if not np.isnan(best.ttft_s) else "n/a",
             "time to first token")
    with t5:
        conf = confidence(best, rec, data)
        st.markdown(f"""
        <div style="border:1px solid #e5e7eb; border-radius:12px; padding:14px 16px;
                    background:#ffffff;">
          <div style="font-size:0.78rem; color:#6b7280; text-transform:uppercase;
                      letter-spacing:0.04em;">Data confidence</div>
          <div style="margin-top:6px;">{confidence_badge(conf['badge'])}</div>
          <div style="font-size:0.78rem; color:#9ca3af; margin-top:6px;">
          coverage {conf['coverage']:.0%} · ±{0 if np.isnan(conf['rel_std']) else conf['rel_std']:.0%} reported</div>
        </div>""", unsafe_allow_html=True)

    # ---- why this model ----------------------------------------------------
    with st.expander("Why this model?", expanded=True):
        for line in explain(best, rec):
            st.markdown(f"- {line}")
        if conf["reasons"]:
            st.markdown("*(confidence caveats: " + "; ".join(conf["reasons"]) + ")*")
        if cur is not None and cur.model != best.model:
            field = {"carbon": "carbon_gco2e", "energy": "energy_wh",
                     "water": "water_ml"}[metric]
            st.markdown(
                f"- Compared with **your current model** ({cur.model}): "
                f"quality {cur.quality:.1f} → {best.quality:.1f}, "
                f"{m_label.lower()} {getattr(cur, field):.3g} → "
                f"{getattr(best, field):.3g} {m_unit.split()[0]}.")

    # ---- savings chart -----------------------------------------------------
    labels, values = [], []
    if qb is not None and qb.model != best.model:
        labels.append(f"vs {qb.model}\n(strongest eligible)")
        values.append(DecisionEngine.savings(best, qb, metric))
    if cur is not None and cur.model != best.model:
        labels.append(f"vs {cur.model}\n(your current model)")
        values.append(DecisionEngine.savings(best, cur, metric))
    if labels:
        st.plotly_chart(
            viz.savings_bars(labels, values, m_label, m_unit),
            use_container_width=True)

    # ---- alternatives ------------------------------------------------------
    alts = alternatives(rec, top=3)
    if alts:
        section("Top alternatives (all pass your quality bar)")
        a_cols = st.columns(min(3, len(alts)))
        for col, a in zip(a_cols, alts):
            with col:
                sv_a = DecisionEngine.savings(a, qb, metric)
                st.markdown(f"""
**{a.model}**
<div style="color:#6b7280; font-size:0.85rem;">
quality {a.quality:.1f} · {m_label.lower()} {a.impact_mean:.3g} {m_unit.split()[0]} ·
{"−%.0f%%" % (sv_a * 100) if sv_a > 0 else "+%.0f%%" % abs(sv_a * 100)} vs strongest ·
TTFT {a.ttft_s:.1f}s</div>
""", unsafe_allow_html=True)

    # ---- full eligible ranking ----------------------------------------------
    section("All eligible models",
            f"Stage 1 kept {len(rec.eligible)} of {len(rec.candidates)} models "
            f"(quality ≥ {threshold:.0%} of best on {rec.benchmark_key}"
            + (f", TTFT ≤ {max_ttft:.0f}s" if use_ttft else "") + "). "
              "Stage 2 ranks them under your priority profile.")
    rows = [{
        "rank": i + 1,
        "model": c.model,
        "company": c.company,
        "size": c.size,
        f"quality ({rec.benchmark_key})": round(c.quality, 1),
        f"{m_label} / query": round(c.impact_mean, 4),
        "± reported": round(c.impact_std, 4),
        "energy Wh": round(c.energy_wh, 3),
        "water mL": round(c.water_ml, 1),
        "TTFT s": round(c.ttft_s, 1),
        "score": round(c.score, 3),
    } for i, c in enumerate(rec.ranked)]
    st.dataframe(pd.DataFrame(rows), use_container_width=True, height=320)

    _rejected_table(rec)

    provenance_block(data, {
        "task": task.label, "benchmark": rec.benchmark_key,
        "metric": f"{m_label} ({m_unit}, Combined scenario)",
        "profile": PRIORITY_PROFILES[profile]["label"]})


def _rejected_table(rec) -> None:
    with st.expander(f"Rejected models and why ({len(rec.rejected)})",
                     expanded=False):
        rows = [{
            "model": c.model,
            "reason": "; ".join(c.rejection_reasons),
        } for c in rec.rejected]
        st.dataframe(pd.DataFrame(rows), use_container_width=True, height=280)
        st.caption("Excluded models are never silently scored — a missing "
                   "benchmark means quality cannot be established for that "
                   "task, so the model is filtered out in Stage 1.")
