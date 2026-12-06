"""Smart Router — EcoPilot's primary quality-constrained green routing interface.

Single source of truth: `DecisionEngine.recommend()`, `confidence()`,
`explain()`, and `alternatives()` (with on-demand `sensitivity_analysis()`
and handoff to `EcoSimulator`).
"""

from __future__ import annotations

import html

import numpy as np
import pandas as pd
import streamlit as st

from ..analytics import sensitivity_analysis
from ..data import ENV_METRICS, LENGTH_ORDER, LENGTH_TOKENS
from ..engine import (
    PRIORITY_PROFILES,
    Candidate,
    DecisionEngine,
    Recommendation,
    alternatives,
    confidence,
    explain,
)
from ..pareto import pareto_mask
from ..tasks import TASKS, TASK_ORDER, classify_text
from .. import ai, viz
from .components import (
    confidence_card,
    data_banner,
    provenance_block,
    section,
    tile,
)
from .state import get_data, get_engine
from .theme import PALETTE

EXAMPLES = {
    "Write a Python function that sorts a list of objects by date.": "coding",
    "Diagnose why our deployment pipeline became slow after the migration.": "reasoning",
    "Solve this integral and show every step: ∫ x·e^x dx.": "math",
    "Answer in a JSON object with exactly the keys title, summary, tags.": "instruction",
    "Summarise this 40-page transcript and extract every action item.": "long_context",
    "Plan and book the cheapest 3-stop itinerary using the travel API.": "tool_use",
    "Draft a friendly out-of-office email for next week.": "general",
}

QUICK_PRESETS: tuple[tuple[str, str], ...] = (
    ("💻 Coding", "Write a Python function that sorts a list of objects by date."),
    ("🧠 Reasoning", "Diagnose why our deployment pipeline became slow after the migration."),
    ("📐 Math", "Solve this integral and show every step: ∫ x·e^x dx."),
    ("🤖 Agents", "Plan and book the cheapest 3-stop itinerary using the travel API."),
)

_REJECTION_CATEGORIES = (
    "All",
    "Below quality bar",
    "Missing benchmark",
    "Missing/invalid impact",
    "Exceeded env budget",
    "Exceeded latency (TTFT)",
)


def _fmt_num(val: float | None, unit: str, *, decimals: int = 3) -> str:
    if val is None or not np.isfinite(val):
        return "n/a"
    v = float(val)
    if abs(v) >= 100:
        return f"{v:,.1f} {unit}".strip()
    if abs(v) >= 10:
        return f"{v:,.2f} {unit}".strip()
    return f"{v:.{decimals}g} {unit}".strip()


def _fmt_std_hint(std_val: float | None, unit: str, extra: str = "") -> str:
    std_part = (
        f"±{_fmt_num(std_val, unit, decimals=2)} std"
        if std_val is not None and np.isfinite(std_val)
        else "± std n/a"
    )
    return f"{std_part} · {extra}" if extra else std_part


def _fmt_saving(sv: float | None, qb_or_cur_label: str) -> tuple[str, str]:
    if sv is None or not np.isfinite(sv):
        return "n/a", PALETTE["text_secondary"]
    v = float(sv)
    if v > 0:
        return f"−{v:.0%}", PALETTE["success"]
    if abs(v) < 0.005:
        return "0%", PALETTE["text_secondary"]
    return f"+{abs(v):.0%}", PALETTE["warning"]


def _classify_rejection(reasons: list[str]) -> str:
    joined = " ; ".join(reasons).lower()
    if "no " in joined and "score published" in joined:
        return "Missing benchmark"
    if "threshold" in joined or "absolute floor" in joined:
        return "Below quality bar"
    if "never treated as zero" in joined:
        return "Missing/invalid impact"
    if "environmental budget" in joined:
        return "Exceeded env budget"
    if "time to first token" in joined:
        return "Exceeded latency (TTFT)"
    return "Other"


def _metric_value_for(cand: Candidate, metric: str) -> float:
    return {
        "carbon": cand.carbon_gco2e,
        "energy": cand.energy_wh,
        "water": cand.water_ml,
    }[metric]


def _apply_prompt_selection(prompt_text: str) -> None:
    """Callback-safe helper: update prompt text and preset select before widgets render."""
    st.session_state["router_task_text_input"] = prompt_text
    st.session_state["router_task_text"] = prompt_text
    st.session_state["router_preset_select"] = (
        prompt_text if prompt_text in EXAMPLES else "(custom input)"
    )


def _on_preset_dropdown_change() -> None:
    """Sync text area when the user picks an option in the example dropdown."""
    chosen = st.session_state.get("router_preset_select", "(custom input)")
    if chosen != "(custom input)":
        st.session_state["router_task_text_input"] = chosen
        st.session_state["router_task_text"] = chosen


def _on_task_text_edit() -> None:
    """Sync stored task text and preset dropdown when user edits the text area."""
    val = st.session_state.get("router_task_text_input", "")
    st.session_state["router_task_text"] = val
    st.session_state["router_preset_select"] = (
        val if val in EXAMPLES else "(custom input)"
    )


def _on_ai_analyze_click() -> None:
    """Analyze the current natural-language prompt via Gemini before widgets render."""
    prompt_txt = st.session_state.get("router_task_text_input", "")
    res = ai.analyze_task_with_gemini(prompt_txt)
    st.session_state["router_ai_analysis"] = {
        "prompt": prompt_txt,
        "result": res,
    }
    if res.status == "ok":
        st.session_state["router_profile_radio"] = res.recommended_profile
        st.session_state["router_length_select"] = res.recommended_length
    st.session_state.pop("router_ai_explain", None)
    st.session_state.pop("router_ai_run", None)


def _reset_optional_constraints() -> None:
    for k in ("r_use_ttft", "r_use_floor", "r_use_budget", "r_use_cw"):
        st.session_state[k] = False


def _render_hero_overview() -> None:
    """First-use value proposition and three-pillar trade-off framing."""
    st.markdown(
        f"""
        <div class="eco-hero" style="padding:1.25rem 1.45rem; margin-bottom:0.9rem;">
          <div style="display:flex; flex-wrap:wrap; align-items:center; gap:0.55rem;">
            <span class="eco-pill" style="background:{PALETTE['emerald']}24; color:{PALETTE['success']}; border:1px solid {PALETTE['emerald']}55;">
              ECOPILOT · QUALITY-CONSTRAINED GREEN ROUTING
            </span>
          </div>
          <p style="color:{PALETTE['text_primary']}; font-size:1.05rem; font-weight:600; margin:0.55rem 0 0.15rem;">
            Select the highest-ranked eligible AI model under your active profile — weighting environmental impact, quality, and latency.
          </p>
          <p style="color:{PALETTE['text_secondary']}; font-size:0.88rem; margin:0;">
            Backed strictly by <code>DecisionEngine</code>: Stage 1 filters out models below your quality, speed, or budget rules, and Stage 2 picks the top-scoring eligible candidate under your chosen weights (never imputed, without fabricated USD pricing).
          </p>
          <div class="eco-pillar-grid">
            <div class="eco-pillar">
              <div class="eco-pillar-title">1 · Quality &amp; Constraint Gate (Stage 1)</div>
              <div class="eco-pillar-body">Requires published task benchmark scores and enforces your quality bar, optional TTFT latency cap, and environmental budget before ranking.</div>
            </div>
            <div class="eco-pillar">
              <div class="eco-pillar-title">2 · Weighted Ranking (Stage 2)</div>
              <div class="eco-pillar-body">Ranks every eligible model using your active profile weights across environmental impact (CO₂e, Wh, or Water), quality, and latency.</div>
            </div>
            <div class="eco-pillar">
              <div class="eco-pillar-title">3 · Audited Trade-Offs &amp; Fleet Scale</div>
              <div class="eco-pillar-body">Compares the winning candidate against alternatives and baselines, then hands off directly to EcoSimulator for fleet projections.</div>
            </div>
          </div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render() -> None:
    data = get_data()
    engine = get_engine()
    if data is None:
        st.stop()

    st.title("Smart Router")
    _render_hero_overview()
    data_banner(data)

    # ------------------------------------------------------------------ A. Main Router Panel
    default_example = list(EXAMPLES)[0]
    if "router_task_text_input" not in st.session_state:
        st.session_state["router_task_text_input"] = st.session_state.get(
            "router_task_text", st.session_state.get("task_text", default_example)
        )
    if "router_preset_select" not in st.session_state:
        st.session_state["router_preset_select"] = "(custom input)"
    if "router_profile_radio" not in st.session_state:
        st.session_state["router_profile_radio"] = "green"
    if "router_length_select" not in st.session_state:
        st.session_state["router_length_select"] = "Medium"

    api_configured = bool(ai.get_gemini_api_key())
    rt_gemini_model = ai.configured_gemini_model()

    with st.container(border=True):
        col_in, col_cfg = st.columns([3, 2])

        with col_in:
            st.markdown("**1 · Describe your task**")
            for row_start in (0, 2):
                qp_cols = st.columns(2)
                for offset in (0, 1):
                    idx = row_start + offset
                    qp_label, qp_prompt = QUICK_PRESETS[idx]
                    qp_cols[offset].button(
                        qp_label,
                        key=f"r_qp_{idx}",
                        width="stretch",
                        on_click=_apply_prompt_selection,
                        args=(qp_prompt,),
                    )

            st.selectbox(
                "Load example prompt (optional)",
                ["(custom input)"] + list(EXAMPLES),
                key="router_preset_select",
                on_change=_on_preset_dropdown_change,
                help="Pick any sample task prompt across all seven EcoPilot task families.",
            )

            task_text = st.text_area(
                "Your task (classified automatically — you can override)",
                height=105,
                key="router_task_text_input",
                on_change=_on_task_text_edit,
                placeholder="Paste or describe your AI task (e.g. 'Debug a failing pytest fixture' or 'Summarise a 30-page contract')…",
                help="Describe the request to classify it into an EcoPilot task family.",
            )
            st.session_state["router_task_text"] = task_text

            ai_btn_col, ai_stat_col = st.columns([2, 3])
            with ai_btn_col:
                st.button(
                    "✨ Analyze task with Gemini AI",
                    key="router_ai_analyze_btn",
                    width="stretch",
                    on_click=_on_ai_analyze_click,
                )
            with ai_stat_col:
                if api_configured:
                    st.caption(f"Gemini connected (`{rt_gemini_model}`)")
                else:
                    st.caption(
                        "Rule-based classifier active — set `GEMINI_API_KEY` to enable live Gemini analysis."
                    )

            clean_text = task_text.strip()
            detected_key, det_conf = classify_text(task_text)
            ai_cached = st.session_state.get("router_ai_analysis")
            ai_res: ai.AIAnalysisResult | None = None
            if isinstance(ai_cached, dict) and ai_cached.get("prompt") == task_text:
                cand_res = ai_cached.get("result")
                if isinstance(cand_res, ai.AIAnalysisResult):
                    ai_res = cand_res
                    if ai_res.status == "ok":
                        detected_key = ai_res.task_key

            if ai_res is not None:
                if ai_res.status == "ok":
                    req_pills = " ".join(
                        f"<span class='eco-pill' style='background:{PALETTE['emerald']}22;"
                        f"color:{PALETTE['success']};border:1px solid {PALETTE['emerald']}55;"
                        f"margin-right:0.3rem;'>{html.escape(r)}</span>"
                        for r in ai_res.requirements
                    )
                    st.markdown(
                        f"""
                        <div class="eco-card" style="margin:0.35rem 0 0.55rem; padding:0.75rem 0.9rem;">
                          <div style="font-size:0.8rem; font-weight:700; color:{PALETTE['success']};">
                            GEMINI AI TASK ANALYSIS ({html.escape(ai_res.model_used)})
                          </div>
                          <div style="color:{PALETTE['text_primary']}; font-size:0.88rem; margin-top:0.25rem;">
                            {html.escape(ai_res.summary)}
                          </div>
                          {f'<div style="margin-top:0.4rem;">{req_pills}</div>' if req_pills else ''}
                          <div style="color:{PALETTE['text_secondary']}; font-size:0.8rem; margin-top:0.35rem;">
                            Suggested: <b>{html.escape(TASKS[ai_res.task_key].label)}</b> ·
                            {html.escape(ai_res.recommended_length)} output ·
                            {html.escape(PRIORITY_PROFILES[ai_res.recommended_profile]['label'])}
                            {f' — {html.escape(ai_res.rationale)}' if ai_res.rationale else ''}
                          </div>
                        </div>
                        """,
                        unsafe_allow_html=True,
                    )
                else:
                    st.warning(ai_res.error_detail)

            override = st.selectbox(
                "Task type",
                TASK_ORDER,
                index=TASK_ORDER.index(detected_key),
                format_func=lambda k: (
                    f"{TASKS[k].label} — benchmarks: {', '.join(TASKS[k].benchmarks[:2])}"
                ),
            )
            task = TASKS[override]
            if not clean_text:
                st.info(
                    "Prompt input is blank — evaluating with **General assistance** (`intelligence_index`) fallback, "
                    "or choose a specific task type above."
                )
            elif override != detected_key:
                st.caption(f"Manual override: **{task.label}** (auto-detected: {TASKS[detected_key].label})")
            elif ai_res is not None and ai_res.status == "ok":
                st.caption(f"AI-classified: **{task.label}** (Gemini `{ai_res.model_used}`)")
            elif det_conf:
                st.caption(f"Auto-classified: **{task.label}** ({det_conf:.0%} keyword match)")
            else:
                st.caption(
                    f"Auto-classified: **{task.label}** (no domain keyword matched — defaulted to General assistance)"
                )

            current_model = st.selectbox(
                "Baseline model you use today (optional)",
                ["(none)"] + data.models(),
                help="EcoPilot always compares against the strongest eligible model; add "
                     "your current model to quantify savings vs your live setup.",
            )

        with col_cfg:
            st.markdown("**2 · Set priorities & constraints**")
            metric = st.radio(
                "Environmental metric",
                list(ENV_METRICS),
                format_func=lambda m: ENV_METRICS[m][1],
                horizontal=True,
            )
            profile = st.radio(
                "Priority profile",
                list(PRIORITY_PROFILES),
                key="router_profile_radio",
                format_func=lambda p: PRIORITY_PROFILES[p]["label"],
                horizontal=False,
            )
            length = st.selectbox(
                "Expected output length",
                LENGTH_ORDER,
                key="router_length_select",
                format_func=lambda l: f"{l} ({LENGTH_TOKENS.get(l, '?')} tokens)",
                help="Dataset measurements correspond to fixed output token buckets.",
            )
            threshold_pct = st.slider(
                "Quality bar (% of strongest model score)",
                50, 100, 90, 5, format="%d%%",
                help="Stage 1 excludes models scoring below this share of the highest benchmark score.",
            )
            threshold = threshold_pct / 100.0

        m_qkey, m_label, m_unit = ENV_METRICS[metric]
        unit_short = m_unit.split()[0]

        with st.expander("Optional hard constraints & custom optimisation weights", expanded=False):
            c_lat, c_qfl, c_bud, c_wt = st.columns(4)
            with c_lat:
                use_ttft = st.checkbox("Max TTFT latency", key="r_use_ttft")
                max_ttft = st.slider(
                    "Max TTFT (s)", 0.5, 240.0, 15.0, 0.5,
                    disabled=not use_ttft, key="r_max_ttft",
                )
            with c_qfl:
                use_floor = st.checkbox("Absolute quality floor", key="r_use_floor")
                floor = st.slider(
                    "Min benchmark score", 0, 100, 60,
                    disabled=not use_floor, key="r_floor",
                )
            with c_bud:
                use_budget = st.checkbox("Environmental budget cap", key="r_use_budget")
                default_bud = {"carbon": 5.0, "energy": 15.0, "water": 60.0}[metric]
                max_imp = st.number_input(
                    f"Max {unit_short}/query",
                    min_value=0.001, max_value=10000.0,
                    value=float(default_bud), step=0.5, format="%.3g",
                    disabled=not use_budget, key=f"r_budget_{metric}",
                )
            with c_wt:
                use_custom_w = st.checkbox("Custom Stage-2 weights", key="r_use_cw")
                prof_w = PRIORITY_PROFILES[profile]["weights"]
                w_imp = st.slider(
                    "Impact weight", 0, 100, int(round(prof_w["impact"] * 100)), 5,
                    disabled=not use_custom_w, key="r_w_imp",
                )
                w_qual = st.slider(
                    "Quality weight", 0, 100, int(round(prof_w["quality"] * 100)), 5,
                    disabled=not use_custom_w, key="r_w_qual",
                )
                w_lat = st.slider(
                    "Latency weight", 0, 100, int(round(prof_w["latency"] * 100)), 5,
                    disabled=not use_custom_w, key="r_w_lat",
                )

        custom_weights: dict[str, float] | None = None
        if use_custom_w:
            w_sum = w_imp + w_qual + w_lat
            if w_sum <= 0:
                st.error("Custom weights must sum to a positive value.")
                st.stop()
            custom_weights = {
                "impact": float(w_imp),
                "quality": float(w_qual),
                "latency": float(w_lat),
            }
            st.caption(
                f"Active normalised Stage-2 weights: Impact {w_imp / w_sum:.0%} · "
                f"Quality {w_qual / w_sum:.0%} · Latency {w_lat / w_sum:.0%}"
            )

        has_opt_constraints = bool(use_ttft or use_floor or use_budget or use_custom_w)
        p_left, p_right = st.columns([5, 2])
        with p_left:
            st.caption(
                "🔄 **Live evaluation active** — recommendations update automatically whenever you change your task, profile, or constraints."
            )
        with p_right:
            st.button(
                "↺ Reset constraints",
                on_click=_reset_optional_constraints,
                width="stretch",
                disabled=not has_opt_constraints,
                key="router_reset_constraints_btn",
            )

    st.divider()

    # ------------------------------------------------------------------ Recommend (Single Source of Truth)
    rec: Recommendation = engine.recommend(
        task.key,
        length=length,
        metric=metric,
        profile=profile,
        threshold_ratio=threshold,
        max_ttft_s=float(max_ttft) if use_ttft else None,
        min_quality=float(floor) if use_floor else None,
        max_impact=float(max_imp) if use_budget else None,
        custom_weights=custom_weights,
    )

    if rec.era_warnings:
        for ew in rec.era_warnings:
            st.warning(ew, icon="⚠️")

    if rec.best is None:
        st.error(
            "No eligible model satisfies all active Stage-1 constraints. "
            "Relax the quality bar, TTFT latency limit, or environmental budget below."
        )
        _render_empty_eligible_recovery(rec, has_opt_constraints)
        _render_applied_constraints(rec)
        _render_pricing_disclosure()
        _render_rejected_section(rec)
        provenance_block(data, {
            "task": task.label,
            "benchmark": rec.benchmark_key or "none",
            "metric": f"{m_label} ({m_unit}, Combined scenario)",
            "length": length,
        })
        return

    best = rec.best
    qb = rec.quality_baseline
    cur = rec.by_model(current_model) if current_model != "(none)" else None
    conf = confidence(best, rec, data)

    # ------------------------------------------------------------------ B. Recommended Model Panel
    st.success(
        f"**Recommended:** **{best.model}** ({best.company} · {best.size or 'n/a'} · "
        f"Host `{best.host or 'n/a'}` · Benchmark `{rec.benchmark_key}` · Snapshot `{best.snapshot or 'n/a'}`)"
    )
    _render_winner_rationale(best, cur, rec, task.label, m_label, unit_short, bool(custom_weights))

    # Row 1: Quality, Baseline Savings, Confidence
    r1c1, r1c2, r1c3, r1c4 = st.columns(4)
    with r1c1:
        qr = DecisionEngine.quality_retained(best, qb)
        qr_txt = f"{qr:.0%}" if np.isfinite(qr) else "n/a"
        tile(
            f"Quality ({rec.benchmark_key})",
            f"{best.quality:.1f}" if np.isfinite(best.quality) else "n/a",
            f"{qr_txt} of strongest eligible" + (f" ({qb.model})" if qb else ""),
            color=PALETTE["success"],
        )
    with r1c2:
        sv_q = DecisionEngine.savings(best, qb, metric)
        sv_q_txt, sv_q_col = _fmt_saving(sv_q, "best")
        tile(
            f"{m_short(metric)} vs strongest eligible",
            sv_q_txt,
            f"vs {qb.model}" if qb else "no quality baseline",
            color=sv_q_col,
        )
    with r1c3:
        if cur is not None:
            sv_c = DecisionEngine.savings(best, cur, metric)
            sv_c_txt, sv_c_col = _fmt_saving(sv_c, "current")
            tile(
                f"{m_short(metric)} vs your baseline",
                sv_c_txt,
                f"vs {cur.model}",
                color=sv_c_col,
            )
        else:
            tile("vs your baseline", "—", "select a baseline model above")
    with r1c4:
        confidence_card(conf)

    # Row 2: Per-query environmental & latency telemetry (never 0 on missing)
    r2c1, r2c2, r2c3, r2c4 = st.columns(4)
    with r2c1:
        tile(
            "Carbon footprint / query",
            _fmt_num(best.carbon_gco2e, "gCO₂e"),
            _fmt_std_hint(best.carbon_std, "g", f"Host: {best.host or 'n/a'}"),
        )
    with r2c2:
        tile(
            "Energy / query",
            _fmt_num(best.energy_wh, "Wh"),
            _fmt_std_hint(best.energy_std, "Wh", f"HW: {best.hardware or 'n/a'}"),
        )
    with r2c3:
        tile(
            "Water / query",
            _fmt_num(best.water_ml, "mL"),
            _fmt_std_hint(best.water_std, "mL", "Site + Source"),
        )
    with r2c4:
        tps_txt = f"Speed: {best.tps_median:.0f} tok/s" if np.isfinite(best.tps_median) else "Speed: n/a"
        tile(
            "Latency (TTFT)",
            _fmt_num(best.ttft_s, "s", decimals=2),
            tps_txt,
        )

    _render_pricing_disclosure()
    _render_ai_execution_panel(
        task_text=task_text,
        rec=rec,
        conf=conf,
        api_configured=api_configured,
        runtime_model=rt_gemini_model,
    )

    # ------------------------------------------------------------------ F. Scale in EcoSimulator CTA
    with st.container(border=True):
        act_l, act_r = st.columns([2, 3])
        with act_l:
            if st.button("🏢 Scale in EcoSimulator", type="primary", width="stretch"):
                st.session_state["sim_prefill"] = {
                    "task_key": task.key,
                    "length": length,
                    "metric": metric,
                    "profile": rec.profile,
                    "current_model": cur.model if cur is not None else (qb.model if qb is not None else best.model),
                    "recommended_model": best.model,
                    "threshold_pct": int(threshold_pct),
                    "max_ttft_s": float(max_ttft) if use_ttft else None,
                    "max_impact": float(max_imp) if use_budget else None,
                }
                st.session_state["sim_prefill_pending"] = True
                nav_pages = st.session_state.get("_nav_pages", {})
                if "simulator" in nav_pages:
                    st.switch_page(nav_pages["simulator"])
                else:
                    st.info("Saved configuration to `st.session_state['sim_prefill']` for EcoSimulator.")
        with act_r:
            handoff_base = cur.model if cur is not None else (qb.model if qb is not None else best.model)
            st.markdown("**Ready to quantify team or organisational savings?**")
            st.caption(
                f"Transfers **{task.label}** (`{length}`), metric **{m_label}**, baseline **{handoff_base}**, "
                "and active constraints directly into EcoSimulator without altering unrelated defaults."
            )

    # ------------------------------------------------------------------ C. Alternatives & Trade-offs
    section(
        "Alternatives & trade-offs",
        f"Top eligible models evaluated on `{rec.benchmark_key}` at `{length}` output length.",
    )

    # Build Pareto status across all scored models with finite quality & >0 impact
    scored_rows = []
    for c in rec.candidates:
        imp_val = _metric_value_for(c, metric)
        scored_rows.append({
            "model": c.model,
            "quality": c.quality,
            "impact": imp_val,
            "eligible": c.eligible,
        })
    scatter_df = pd.DataFrame(scored_rows).set_index("model")
    valid_p = (
        scatter_df["quality"].notna()
        & scatter_df["impact"].notna()
        & (scatter_df["impact"] > 0)
    )
    p_mask = pd.Series(False, index=scatter_df.index, dtype=bool)
    if valid_p.any():
        p_mask.loc[valid_p] = pareto_mask(
            scatter_df.loc[valid_p, "quality"],
            scatter_df.loc[valid_p, "impact"],
        )

    # Comparison table: Winner + Top 5 Alternatives
    comp_cands = rec.ranked[:6]
    comp_rows = []
    for idx, c in enumerate(comp_cands):
        role = "★ Winner" if idx == 0 else f"#{idx}"
        if c.model == current_model:
            role += " (Base)"
        sv_vs_best = DecisionEngine.savings(c, best, metric)
        sv_txt = "0%" if idx == 0 else _fmt_saving(sv_vs_best, "winner")[0]
        comp_rows.append({
            "rank": role,
            "model": c.model,
            "quality": round(c.quality, 1) if np.isfinite(c.quality) else None,
            "carbon (g)": round(c.carbon_gco2e, 3) if np.isfinite(c.carbon_gco2e) else None,
            "energy (Wh)": round(c.energy_wh, 3) if np.isfinite(c.energy_wh) else None,
            "water (mL)": round(c.water_ml, 1) if np.isfinite(c.water_ml) else None,
            "TTFT (s)": round(c.ttft_s, 1) if np.isfinite(c.ttft_s) else None,
            "Pareto": "Frontier" if bool(p_mask.get(c.model, False)) else "Dominated",
            f"vs winner": sv_txt,
        })
    st.dataframe(pd.DataFrame(comp_rows), width="stretch", hide_index=True)

    # Visualizations: Trade-off scatter + Baseline savings bars
    chart_left, chart_right = st.columns([3, 2])
    with chart_left:
        best_q = max(
            (c.quality for c in rec.candidates if np.isfinite(c.quality)),
            default=np.nan,
        )
        eff_floor = (
            max(
                threshold * best_q if np.isfinite(best_q) else -np.inf,
                float(floor) if use_floor else -np.inf,
            )
        )
        fig_scatter = viz.router_tradeoff_scatter(
            scatter_df,
            winner=best.model,
            quality_baseline=qb.model if qb is not None else None,
            current_model=cur.model if cur is not None else None,
            quality_floor=eff_floor if np.isfinite(eff_floor) else None,
            max_impact=float(max_imp) if use_budget else None,
            impact_label=m_label,
            impact_unit=unit_short,
            quality_label=rec.benchmark_key.replace("_", " ").title(),
        )
        st.plotly_chart(fig_scatter, width="stretch")
    with chart_right:
        labels, values = [], []
        if qb is not None and qb.model != best.model:
            labels.append(f"vs {qb.model}\n(strongest eligible)")
            values.append(DecisionEngine.savings(best, qb, metric))
        if cur is not None and cur.model != best.model:
            labels.append(f"vs {cur.model}\n(your baseline)")
            values.append(DecisionEngine.savings(best, cur, metric))
        if labels:
            st.plotly_chart(
                viz.savings_bars(labels, values, m_label, m_unit),
                width="stretch",
            )
        else:
            st.info(
                "Recommended model equals the strongest eligible baseline"
                + (" and your selected baseline." if cur is not None and cur.model == best.model else ".")
            )

    with st.expander(f"Full Stage-2 eligible ranking ({len(rec.eligible)} of {len(rec.candidates)} models)", expanded=False):
        full_rows = [{
            "rank": i + 1,
            "model": c.model,
            "company": c.company,
            "size": c.size,
            f"quality ({rec.benchmark_key})": round(c.quality, 1) if np.isfinite(c.quality) else None,
            f"{m_label} / query": round(c.impact_mean, 4) if np.isfinite(c.impact_mean) else None,
            "± std": round(c.impact_std, 4) if np.isfinite(c.impact_std) else None,
            "carbon gCO₂e": round(c.carbon_gco2e, 4) if np.isfinite(c.carbon_gco2e) else None,
            "energy Wh": round(c.energy_wh, 4) if np.isfinite(c.energy_wh) else None,
            "water mL": round(c.water_ml, 2) if np.isfinite(c.water_ml) else None,
            "TTFT s": round(c.ttft_s, 2) if np.isfinite(c.ttft_s) else None,
            "Pareto": "Frontier" if bool(p_mask.get(c.model, False)) else "Dominated",
            "score": round(c.score, 3),
        } for i, c in enumerate(rec.ranked)]
        st.dataframe(pd.DataFrame(full_rows), width="stretch", hide_index=True, height=320)

    _render_rejected_section(rec)

    # ------------------------------------------------------------------ D. Decision Explanation
    with st.expander("Decision explanation & applied rules", expanded=True):
        _render_applied_constraints(rec)
        st.markdown("**Why this model won (`DecisionEngine.explain`):**")
        for line in explain(best, rec):
            st.markdown(f"- {line}")
        if cur is not None and cur.model != best.model:
            cur_val = _metric_value_for(cur, metric)
            best_val = _metric_value_for(best, metric)
            cur_q_txt = f"{cur.quality:.1f}" if np.isfinite(cur.quality) else "n/a"
            st.markdown(
                f"- Compared with **your baseline ({cur.model})**: "
                f"quality {cur_q_txt} → {best.quality:.1f}, "
                f"{m_label.lower()} {_fmt_num(cur_val, unit_short)} → {_fmt_num(best_val, unit_short)}."
            )
        st.markdown("**Data coverage, uncertainty & limitations (`confidence`):**")
        rel_std_disp = f"±{conf['rel_std']:.0%}" if np.isfinite(conf["rel_std"]) else "n/a"
        st.markdown(
            f"- Confidence badge: **{conf['badge']}** (composite `{conf['composite']:.2f}`, "
            f"metric coverage `{conf['coverage']:.0%}`, relative std `{rel_std_disp}`)."
        )
        if conf["reasons"]:
            st.markdown("- Confidence caveats: " + "; ".join(conf["reasons"]))
        st.markdown(
            "- Measurements are dataset Combined estimates (50% Min + 50% Max) with CIF already "
            "included in carbon; USD pricing data is not available in the current dataset."
        )

    # ------------------------------------------------------------------ E. Sensitivity Analysis (On-Demand)
    with st.expander("Decision stability & sensitivity analysis (on-demand)", expanded=False):
        st.caption(
            "Tests whether this recommendation holds across priority profiles, weight sweeps, "
            "quality bars, and environmental budgets using `analytics.sensitivity_analysis()`. "
            "Runs only when clicked to keep routing interactive."
        )
        cfg_sig = (
            task.key,
            length,
            metric,
            rec.profile,
            round(threshold, 4),
            float(max_ttft) if use_ttft else None,
            float(floor) if use_floor else None,
            float(max_imp) if use_budget else None,
        )
        if st.button("Run sensitivity analysis", key="router_run_sens"):
            st.session_state["router_sens_cache"] = {
                "sig": cfg_sig,
                "result": sensitivity_analysis(
                    engine,
                    task_key=task.key,
                    length=length,
                    metric=metric,
                    baseline_profile=rec.profile,
                    threshold_ratio=threshold,
                    max_ttft_s=float(max_ttft) if use_ttft else None,
                    min_quality=float(floor) if use_floor else None,
                    max_impact=float(max_imp) if use_budget else None,
                ),
            }

        cached = st.session_state.get("router_sens_cache")
        if cached is not None:
            if cached["sig"] != cfg_sig:
                st.info("Router inputs changed since the last sweep — click **Run sensitivity analysis** to refresh.")
            sres = cached["result"]
            sc1, sc2, sc3 = st.columns(3)
            with sc1:
                tile("Stability across feasible sweeps", f"{sres.overall_stability:.0%}", "share keeping current winner")
            with sc2:
                tile("Feasible parameter space", f"{sres.feasible_fraction:.0%}", "sweeps with ≥1 eligible model")
            with sc3:
                tile(
                    "Decision robustness",
                    "Sensitive" if sres.is_unstable else "Stable",
                    "changes under weight/bar shifts" if sres.is_unstable else "consistent across profiles",
                    color=PALETTE["warning"] if sres.is_unstable else PALETTE["success"],
                )
            st.markdown("**Winner by standard priority profile:**")
            prof_tbl = sres.profile_sweep.copy()
            prof_tbl["impact"] = prof_tbl["impact"].map(lambda v: round(v, 4) if pd.notna(v) else None)
            prof_tbl["quality"] = prof_tbl["quality"].map(lambda v: round(v, 1) if pd.notna(v) else None)
            st.dataframe(prof_tbl, width="stretch", hide_index=True)
            if sres.decision_boundaries:
                st.markdown("**Detected decision boundaries:**")
                for b in sres.decision_boundaries:
                    st.markdown(f"- {b}")

    provenance_block(
        data,
        {
            "task": task.label,
            "benchmark": rec.benchmark_key,
            "metric": f"{m_label} ({m_unit}, Combined scenario)",
            "profile": f"{PRIORITY_PROFILES[rec.profile]['label']}" + (" (custom weights)" if custom_weights else ""),
        },
    )


def m_short(metric: str) -> str:
    return {"carbon": "Carbon", "energy": "Energy", "water": "Water"}[metric]


def _render_winner_rationale(
    best: Candidate,
    cur: Candidate | None,
    rec: Recommendation,
    task_label: str,
    m_label: str,
    unit_short: str,
    has_custom_weights: bool,
) -> None:
    """Summarize why the recommended model won directly from DecisionEngine.explain()."""
    why_lines = explain(best, rec)
    key_points = [
        line for line in why_lines
        if not line.startswith("Data from the model's latest snapshot")
    ][:4]
    if cur is not None and cur.model != best.model:
        cur_val = _metric_value_for(cur, rec.metric)
        best_val = _metric_value_for(best, rec.metric)
        cur_q_txt = f"{cur.quality:.1f}" if np.isfinite(cur.quality) else "n/a"
        key_points.append(
            f"Compared with your baseline ({cur.model}): quality {cur_q_txt} -> "
            f"{best.quality:.1f}, {m_label.lower()} {_fmt_num(cur_val, unit_short)} -> "
            f"{_fmt_num(best_val, unit_short)}."
        )
    profile_lbl = PRIORITY_PROFILES[rec.profile]["label"] + (
        " (custom weights)" if has_custom_weights else ""
    )
    items_html = "".join(f"<li>{html.escape(pt)}</li>" for pt in key_points)
    st.markdown(
        f"""
        <div class="eco-card-selected" style="margin:0.35rem 0 0.85rem;">
          <div style="display:flex; flex-wrap:wrap; align-items:center; justify-content:space-between; gap:0.5rem;">
            <span style="font-weight:700; color:{PALETTE['text_primary']}; font-size:0.95rem;">
              Why {html.escape(best.model)} was selected
            </span>
            <span class="eco-pill" style="background:{PALETTE['emerald']}22; color:{PALETTE['success']}; border:1px solid {PALETTE['emerald']}55;">
              {html.escape(task_label)} · {html.escape(rec.length)} · {html.escape(m_label)} · {html.escape(profile_lbl)}
            </span>
          </div>
          <ul class="eco-rationale-list">{items_html}</ul>
        </div>
        """,
        unsafe_allow_html=True,
    )


def _render_empty_eligible_recovery(rec: Recommendation, has_opt_constraints: bool) -> None:
    """Show why all models failed Stage 1 and provide a clean reset path."""
    counts: dict[str, int] = {}
    for c in rec.rejected:
        cat = _classify_rejection(c.rejection_reasons)
        counts[cat] = counts.get(cat, 0) + 1
    if counts:
        chips = " ".join(
            f"<span class='eco-pill' style='background:{PALETTE['warning']}20;"
            f"color:{PALETTE['warning']};border:1px solid {PALETTE['warning']}55;"
            f"margin-right:0.35rem;'>{html.escape(cat)}: {n}</span>"
            for cat, n in sorted(counts.items(), key=lambda kv: -kv[1])
        )
        st.markdown(
            f"<div class='eco-card' style='margin:0.5rem 0 0.75rem;'>"
            f"<div class='eco-tile-label' style='margin-bottom:0.45rem;'>Eliminated candidates by rule ({len(rec.rejected)} rejected)</div>"
            f"<div>{chips}</div></div>",
            unsafe_allow_html=True,
        )
    if has_opt_constraints:
        st.button(
            "↺ Clear optional constraints",
            on_click=_reset_optional_constraints,
            type="primary",
            key="router_recover_reset_btn",
        )


def _render_pricing_disclosure() -> None:
    st.caption(
        "Cost note: **USD pricing data is not available in the current dataset.** "
        "All trade-offs strictly compare quality, latency (TTFT), and environmental costs "
        "(carbon gCO₂e, energy Wh, water mL)."
    )


def _render_ai_execution_panel(
    *,
    task_text: str,
    rec: Recommendation,
    conf: dict,
    api_configured: bool,
    runtime_model: str,
) -> None:
    """Honest provider boundary + optional grounded AI explanation & live Gemini run."""
    best = rec.best
    if best is None:
        return

    cap = ai.execution_capability_for(
        best.model,
        best.company,
        api_configured=api_configured,
        runtime_model=runtime_model,
    )
    badge_col = PALETTE["success"] if cap.executable else PALETTE["info"]
    with st.container(border=True):
        st.markdown(
            f"""
            <div style="display:flex; flex-wrap:wrap; align-items:center; justify-content:space-between; gap:0.5rem;">
              <span style="font-weight:700; color:{PALETTE['text_primary']}; font-size:0.95rem;">
                Live AI Execution &amp; Provider Scope
              </span>
              <span class="eco-pill" style="background:{badge_col}22; color:{badge_col}; border:1px solid {badge_col}55;">
                {html.escape(cap.provider_label)}
              </span>
            </div>
            <p style="color:{PALETTE['text_secondary']}; font-size:0.84rem; margin:0.45rem 0 0.7rem;">
              {html.escape(cap.message)}
            </p>
            """,
            unsafe_allow_html=True,
        )

        btn_exp, btn_run = st.columns(2)
        exp_sig = (task_text, best.model, rec.metric, rec.profile, rec.length)
        with btn_exp:
            if st.button(
                "🧠 Explain recommendation with Gemini AI",
                key="router_ai_explain_btn",
                width="stretch",
            ):
                st.session_state["router_ai_explain"] = {
                    "sig": exp_sig,
                    "result": ai.explain_recommendation_with_gemini(task_text, rec, conf),
                }
        with btn_run:
            if st.button(
                f"▶ Run prompt via Gemini ({runtime_model})",
                key="router_ai_run_btn",
                width="stretch",
            ):
                st.session_state["router_ai_run"] = {
                    "prompt": task_text,
                    "result": ai.run_prompt_with_gemini(task_text),
                }

        exp_cached = st.session_state.get("router_ai_explain")
        if isinstance(exp_cached, dict) and exp_cached.get("sig") == exp_sig:
            eres = exp_cached.get("result")
            if isinstance(eres, ai.AITextResult):
                if eres.status == "ok":
                    st.info(
                        f"**Gemini explanation ({eres.model_used}, grounded in DecisionEngine):** {eres.text}"
                    )
                else:
                    st.warning(eres.error_detail)

        run_cached = st.session_state.get("router_ai_run")
        if isinstance(run_cached, dict) and run_cached.get("prompt") == task_text:
            rres = run_cached.get("result")
            if isinstance(rres, ai.AITextResult):
                if rres.status == "ok":
                    if not cap.executable:
                        st.caption(
                            f"Executed via Google Gemini (`{rres.model_used}`). Recommended benchmark model "
                            f"**{best.model}** ({best.company}) is benchmark-only because its provider API is not connected."
                        )
                    st.markdown(
                        f"""
                        <div class="eco-card" style="margin-top:0.35rem;">
                          <div class="eco-tile-label">Live response from {html.escape(rres.model_used)}</div>
                          <div style="color:{PALETTE['text_primary']}; font-size:0.88rem; margin-top:0.4rem; white-space:pre-wrap;">
{html.escape(rres.text)}</div>
                        </div>
                        """,
                        unsafe_allow_html=True,
                    )
                else:
                    st.warning(rres.error_detail)


def _render_applied_constraints(rec: Recommendation) -> None:
    w = rec.weights_used or PRIORITY_PROFILES[rec.profile]["weights"]
    unit_short = ENV_METRICS[rec.metric][2].split()[0]
    parts = [
        f"Benchmark `{rec.benchmark_key or 'none'}` (no imputation)",
        f"Quality bar ≥ `{rec.threshold_ratio:.0%}` of best",
        "Impact `> 0` (missing/zero excluded)",
    ]
    if rec.min_quality is not None:
        parts.append(f"Quality floor ≥ `{rec.min_quality:.1f}`")
    if rec.max_ttft_s is not None:
        parts.append(f"Max TTFT ≤ `{rec.max_ttft_s:.1f}s`")
    if rec.max_impact is not None:
        parts.append(f"Budget ≤ `{rec.max_impact:.3g} {unit_short}`")
    st.markdown(
        f"- **Stage-1 constraints applied:** {' · '.join(parts)}\n"
        f"- **Stage-2 scoring weights ({rec.profile}):** "
        f"impact `{w['impact']:.0%}` · quality `{w['quality']:.0%}` · latency `{w['latency']:.0%}`"
    )


def _render_rejected_section(rec: Recommendation) -> None:
    with st.expander(f"Rejected models and why ({len(rec.rejected)})", expanded=False):
        if not rec.rejected:
            st.info("All evaluated models passed Stage-1 constraints.")
            return
        cat_filter = st.selectbox(
            "Filter rejections by reason",
            _REJECTION_CATEGORIES,
            index=0,
            key="router_reject_filter",
        )
        rows = []
        for c in rec.rejected:
            cat = _classify_rejection(c.rejection_reasons)
            if cat_filter != "All" and cat != cat_filter:
                continue
            rows.append({
                "model": c.model,
                "category": cat,
                "quality": round(c.quality, 1) if np.isfinite(c.quality) else None,
                "impact": round(c.impact_mean, 4) if np.isfinite(c.impact_mean) else None,
                "TTFT (s)": round(c.ttft_s, 2) if np.isfinite(c.ttft_s) else None,
                "reason": "; ".join(c.rejection_reasons),
            })
        if rows:
            st.dataframe(pd.DataFrame(rows), width="stretch", hide_index=True, height=280)
        else:
            st.info(f"No rejected models in category '{cat_filter}'.")
        st.caption(
            "Excluded models are never silently scored — missing benchmarks or missing/zero "
            "environmental impacts fail Stage-1 integrity filtering."
        )
