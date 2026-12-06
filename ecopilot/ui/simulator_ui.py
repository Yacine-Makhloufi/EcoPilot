"""EcoSimulator — organisational-scale projections with a traceable calc."""

from __future__ import annotations

import numpy as np
import pandas as pd
import streamlit as st

from .. import simulator, viz
from ..data import ENV_METRICS, LENGTH_ORDER
from ..engine import PRIORITY_PROFILES
from ..tasks import TASKS, TASK_ORDER
from .components import data_banner, provenance_block, section
from .state import get_data, get_engine

DEFAULT_MIX = {           # task_key -> (share %, output length)
    "coding": (40, "Medium"),
    "general": (30, "Short"),
    "reasoning": (20, "Long"),
    "tool_use": (10, "Long"),
}

_HORIZONS = {
    "daily": ("Daily", "day"),
    "monthly": ("Monthly", "month"),
    "annual": ("Annual", "year"),
}

_METRIC_SPEC = {
    "carbon": ("CO₂e", "kg CO₂e", "carbon_kg", "carbon_std_kg", "annual_carbon_std_systematic_kg"),
    "energy": ("Energy", "kWh", "energy_kwh", "energy_std_kwh", "annual_energy_std_systematic_kwh"),
    "water": ("Water", "L", "water_l", "water_std_l", "annual_water_std_systematic_l"),
}


def _fmt_qty(val: float, unit: str) -> str:
    if val is None or not np.isfinite(val):
        return "n/a"
    if abs(val) < 10:
        return f"{val:,.2f} {unit}"
    if abs(val) < 100:
        return f"{val:,.1f} {unit}"
    return f"{val:,.0f} {unit}"


def render() -> None:
    data = get_data()
    engine = get_engine()
    if data is None:
        st.stop()

    st.title("EcoSimulator")
    st.caption(
        "One request is grams. Thousands of daily requests become tonnes per year. "
        "Configure daily request volume, operating days, task mix, and routing "
        "constraints to project daily, monthly, and annual impact."
    )
    data_banner(data)

    # Optional one-shot prefill from Smart Router (never overwrites subsequent user edits)
    models = data.models()
    prefill = st.session_state.get("sim_prefill")
    if isinstance(prefill, dict):
        sig = tuple(sorted((k, repr(v)) for k, v in prefill.items()))
        if st.session_state.pop("sim_prefill_pending", False) or st.session_state.get("_sim_prefill_sig") != sig:
            st.session_state["_sim_prefill_sig"] = sig
            if prefill.get("metric") in ENV_METRICS:
                st.session_state["sim_metric"] = prefill["metric"]
            if prefill.get("profile") in PRIORITY_PROFILES:
                st.session_state["sim_profile"] = prefill["profile"]
            if prefill.get("current_model") in models:
                st.session_state["sim_current_model"] = prefill["current_model"]
            if prefill.get("max_ttft_s") is not None:
                st.session_state["sim_use_ttft"] = True
                st.session_state["sim_max_ttft"] = float(np.clip(prefill["max_ttft_s"], 0.5, 120.0))
            if prefill.get("max_impact") is not None:
                st.session_state["sim_use_budget"] = True
                st.session_state["sim_max_imp"] = float(np.clip(prefill["max_impact"], 0.01, 1000.0))
            t_key = prefill.get("task_key")
            t_len = prefill.get("length")
            if t_key in TASKS and t_len in LENGTH_ORDER:
                st.session_state["sim_mix_df"] = pd.DataFrame([
                    {
                        "task": TASKS[k].label,
                        "share %": 100 if k == t_key else 0,
                        "output length": t_len if k == t_key else "Medium",
                    }
                    for k in TASK_ORDER
                ])
                st.session_state.pop("sim_mix_editor", None)

    if isinstance(prefill, dict) and st.session_state.get("_sim_prefill_sig") is not None:
        info_col, reset_col = st.columns([4, 1])
        with info_col:
            t_lbl = TASKS.get(prefill.get("task_key", "coding"), TASKS["coding"]).label
            st.info(
                f"Prefilled from Smart Router: **{t_lbl}** ({prefill.get('length', 'Medium')}) · "
                f"Baseline: **{prefill.get('current_model', '—')}** · "
                f"Recommended target: **{prefill.get('recommended_model', '—')}**.",
                icon="🧭",
            )
        with reset_col:
            if st.button("Reset mix", width="stretch"):
                st.session_state.pop("sim_prefill", None)
                st.session_state.pop("_sim_prefill_sig", None)
                st.session_state.pop("sim_mix_df", None)
                st.session_state.pop("sim_mix_editor", None)
                st.rerun()

    with st.container(border=True):
        c1, c2 = st.columns([1, 2])
        with c1:
            req_per_day = st.number_input(
                "AI requests per day",
                min_value=1,
                max_value=50_000_000,
                value=10_000,
                step=500,
                key="sim_req_per_day",
                help="Average daily request volume across all workload tasks.",
            )
            days_per_month = st.number_input(
                "Operating days per month",
                min_value=1,
                max_value=31,
                value=22,
                step=1,
                key="sim_days_per_month",
                help="Use 22 for business days/month or 30 for continuous 24/7 services.",
            )
            monthly_vol = int(req_per_day) * int(days_per_month)
            annual_vol = monthly_vol * 12
            st.caption(
                f"Projected volume: **{monthly_vol:,} / month** · **{annual_vol:,} / year**"
            )

            metric = st.selectbox(
                "Optimisation metric",
                list(ENV_METRICS),
                key="sim_metric",
                format_func=lambda m: ENV_METRICS[m][1],
            )
            profile = st.selectbox(
                "Priority profile",
                list(PRIORITY_PROFILES),
                index=0,
                key="sim_profile",
                format_func=lambda p: PRIORITY_PROFILES[p]["label"],
            )

            view = data.model_view("Medium")
            intel = view.get("bench_intelligence_index")
            if intel is not None and intel.notna().any():
                default_current = intel.idxmax()
            else:
                default_current = models[0]
            if "sim_current_model" not in st.session_state:
                st.session_state["sim_current_model"] = default_current
            current_model = st.selectbox(
                "Model you use today (everything routes to it)",
                models,
                key="sim_current_model",
            )
            cons = st.slider("Conservative quality bar", 80, 100, 95, 1, format="%d%%") / 100.0
            aggr = st.slider("Aggressive quality bar", 50, 95, 85, 1, format="%d%%") / 100.0

            with st.expander("Optional operational constraints"):
                use_ttft = st.checkbox("Max latency (TTFT)", value=False, key="sim_use_ttft")
                max_ttft = st.slider(
                    "Max TTFT (seconds)", 0.5, 120.0, 15.0, 0.5,
                    disabled=not use_ttft, key="sim_max_ttft",
                )
                use_budget = st.checkbox("Per-query impact budget cap", value=False, key="sim_use_budget")
                unit_short = ENV_METRICS[metric][2].split()[0]
                max_imp = st.number_input(
                    f"Max {ENV_METRICS[metric][1].lower()} ({unit_short}/query)",
                    min_value=0.01, max_value=1000.0, value=5.0, step=0.5,
                    disabled=not use_budget, key="sim_max_imp",
                )

        with c2:
            st.markdown(
                "**Workload mix** — edit shares (%) and output lengths. "
                "Shares are normalised automatically."
            )
            mix_df = st.session_state.get("sim_mix_df")
            if mix_df is None:
                mix_df = pd.DataFrame(
                    [{"task": TASKS[k].label, "share %": v[0], "output length": v[1]}
                     for k, v in DEFAULT_MIX.items()]
                    + [{"task": TASKS[k].label, "share %": 0, "output length": "Medium"}
                       for k in TASK_ORDER if k not in DEFAULT_MIX]
                )
            edited = st.data_editor(
                mix_df,
                width="stretch",
                hide_index=True,
                key="sim_mix_editor",
                column_config={
                    "task": st.column_config.TextColumn(disabled=True),
                    "share %": st.column_config.NumberColumn(min_value=0, max_value=100, step=5),
                    "output length": st.column_config.SelectboxColumn(options=list(LENGTH_ORDER)),
                },
            )

    label_to_key = {TASKS[k].label: k for k in TASK_ORDER}
    total_share = edited["share %"].sum()
    lines = []
    for _, row in edited.iterrows():
        key = label_to_key.get(row["task"])
        if key and row["share %"] > 0 and total_share > 0:
            lines.append(
                simulator.TaskLine(
                    task_key=key,
                    share=float(row["share %"]) / total_share,
                    length=row["output length"],
                )
            )
    if not lines:
        st.error("Give at least one task a non-zero share.")
        st.stop()

    results = simulator.simulate(
        data,
        engine,
        requests_per_day=float(req_per_day),
        operating_days_per_month=float(days_per_month),
        lines=lines,
        current_model=current_model,
        metric=metric,
        conservative=cons,
        aggressive=aggr,
        profile=profile,
        max_ttft_s=float(max_ttft) if use_ttft else None,
        max_impact=float(max_imp) if use_budget else None,
    )

    m_label = ENV_METRICS[metric][1]
    cur, cons_res, aggr_res = results
    opt_attr = {"carbon": "annual_carbon_kg", "energy": "annual_energy_kwh", "water": "annual_water_l"}[metric]
    valid_opts = [r for r in (cons_res, aggr_res) if np.isfinite(getattr(r, opt_attr))]
    best_res = min(valid_opts, key=lambda r: getattr(r, opt_attr)) if valid_opts else aggr_res

    horizon_key = st.radio(
        "Projection horizon",
        list(_HORIZONS),
        index=2,
        format_func=lambda k: _HORIZONS[k][0],
        horizontal=True,
    )
    h_label, h_unit = _HORIZONS[horizon_key]
    m_short, m_unit, m_base, m_std_base, m_sys_attr = _METRIC_SPEC[metric]
    c_attr = f"{horizon_key}_carbon_kg"
    e_attr = f"{horizon_key}_energy_kwh"
    w_attr = f"{horizon_key}_water_l"
    primary_attr = f"{horizon_key}_{m_base}"
    primary_std_attr = f"{horizon_key}_{m_std_base}"

    # ---- headline ----------------------------------------------------------
    sv_cons = simulator.savings_vs_current(cur, cons_res)
    sv_aggr = simulator.savings_vs_current(cur, aggr_res)
    sv_best = simulator.savings_vs_current(cur, best_res)

    other_parts = []
    for k in ("carbon", "energy", "water"):
        if k == metric:
            continue
        k_short, k_unit, k_base, _, _ = _METRIC_SPEC[k]
        other_parts.append(f"{k_short} {_fmt_qty(getattr(cur, f'{horizon_key}_{k_base}'), k_unit)}")

    t1, t2, t3, t4 = st.columns(4)
    with t1:
        st.metric(
            f"Current ({h_label.lower()})",
            _fmt_qty(getattr(cur, primary_attr), m_unit),
            " · ".join(other_parts),
            border=True,
        )
    with t2:
        cons_delta = (
            f"{-sv_cons[metric]:+.0%} {m_short}"
            if np.isfinite(sv_cons[metric]) else "n/a"
        )
        st.metric(
            f"Conservative ({cons:.0%})",
            _fmt_qty(getattr(cons_res, primary_attr), m_unit),
            delta=cons_delta,
            border=True,
        )
    with t3:
        aggr_delta = (
            f"{-sv_aggr[metric]:+.0%} {m_short}"
            if np.isfinite(sv_aggr[metric]) else "n/a"
        )
        st.metric(
            f"Aggressive ({aggr:.0%})",
            _fmt_qty(getattr(aggr_res, primary_attr), m_unit),
            delta=aggr_delta,
            border=True,
        )
    with t4:
        if np.isfinite(sv_best[metric]):
            cur_val = getattr(cur, primary_attr)
            best_val = getattr(best_res, primary_attr)
            saved_val = cur_val - best_val
            val_txt = f"{sv_best[metric]:.0%}"
            help_txt = f"≈ {_fmt_qty(saved_val, m_unit)} avoided / {h_unit}"
        else:
            val_txt = "n/a"
            help_txt = "unequal or missing coverage"
        metric_label = m_short if metric == "carbon" else m_short.lower()
        st.metric(
            f"{h_label} {metric_label} saving",
            val_txt,
            help_txt,
            border=True,
        )

    grouped_warnings: dict[str, list[str]] = {}
    for res in results:
        for w in res.warnings:
            grouped_warnings.setdefault(w, []).append(res.name)
    for w, owners in grouped_warnings.items():
        prefix = "All scenarios" if len(owners) == len(results) else " & ".join(owners)
        st.warning(f"**{prefix}:** {w}")

    # ---- multi-horizon summary table ---------------------------------------
    section(
        "Multi-horizon summary",
        "Daily, monthly, and annual totals reported side-by-side with explicit dataset coverage.",
    )
    summary_rows = []
    for res in results:
        summary_rows.append({
            "Scenario": res.name,
            "Daily CO₂e (kg)": round(res.daily_carbon_kg, 3) if np.isfinite(res.daily_carbon_kg) else None,
            "Monthly CO₂e (kg)": round(res.monthly_carbon_kg, 1) if np.isfinite(res.monthly_carbon_kg) else None,
            "Annual CO₂e (kg)": round(res.annual_carbon_kg, 1) if np.isfinite(res.annual_carbon_kg) else None,
            "Annual ±σ quad (kg)": round(res.annual_carbon_std_kg, 1) if np.isfinite(res.annual_carbon_std_kg) else None,
            "Annual Energy (kWh)": round(res.annual_energy_kwh, 1) if np.isfinite(res.annual_energy_kwh) else None,
            "Annual Water (L)": round(res.annual_water_l, 1) if np.isfinite(res.annual_water_l) else None,
            "Coverage (C/E/W)": f"{res.carbon_coverage:.0%} / {res.energy_coverage:.0%} / {res.water_coverage:.0%}",
        })
    st.dataframe(pd.DataFrame(summary_rows), width="stretch", hide_index=True)

    # ---- charts ------------------------------------------------------------
    section(f"{h_label} projections by scenario")
    chart_cols = st.columns(3)
    with chart_cols[0]:
        st.plotly_chart(
            viz.scenario_bars(results, c_attr, f"{h_label} carbon emissions", "kg CO₂e"),
            width="stretch",
        )
    with chart_cols[1]:
        st.plotly_chart(
            viz.scenario_bars(results, e_attr, f"{h_label} energy consumption", "kWh"),
            width="stretch",
        )
    with chart_cols[2]:
        st.plotly_chart(
            viz.scenario_bars(results, w_attr, f"{h_label} water consumption", "L"),
            width="stretch",
        )

    # ---- the calculation, shown --------------------------------------------
    section(
        "Show the calculation",
        "Measured dataset per-query inputs × calculated request counts = projected totals.",
    )
    for res in results:
        label = (
            f"{res.name} — quality bar {res.quality_bar:.0%}"
            if res.quality_bar is not None
            else f"{res.name} — all traffic on {current_model}"
        )
        with st.expander(label):
            if res.trace is not None and not res.trace.empty:
                st.dataframe(res.trace, width="stretch", hide_index=True)
                p_val = getattr(res, primary_attr)
                p_std = getattr(res, primary_std_attr)
                p_sys = getattr(res, m_sys_attr)
                st.caption(
                    f"{h_label} {m_short.lower()}: **{_fmt_qty(p_val, m_unit)} ± {_fmt_qty(p_std, m_unit)}** "
                    "(linear within each model, combined in quadrature across distinct models assuming "
                    "independence — note shared host/hardware constants create positive cross-model "
                    f"correlation; fully systematic annual upper bound: ±{_fmt_qty(p_sys, m_unit)})."
                )

    # ---- equivalents -------------------------------------------------------
    section("What the annual saving means")
    saved_kg = (
        max(0.0, cur.annual_carbon_kg - best_res.annual_carbon_kg)
        if np.isfinite(cur.annual_carbon_kg) and np.isfinite(best_res.annual_carbon_kg)
        else 0.0
    )
    if saved_kg > 0:
        for label, value in simulator.carbon_equivalents(saved_kg):
            st.markdown(f"- **{value}** — {label}")
        st.caption(
            "Indicative annual factors: 4.6 tCO₂e per gasoline car per year; "
            "1.0 tCO₂e per one-way transatlantic flight."
        )
    else:
        st.info(
            "No net annual carbon saving over the selected baseline under these settings "
            "(either your baseline already meets/beats the green allocation or metrics were incomplete)."
        )

    # ---- formulas & measured-vs-extrapolated disclosures -------------------
    with st.expander("Formulas, assumptions & measured-vs-extrapolated boundaries", expanded=False):
        st.markdown("**Measured / reported dataset inputs (never fabricated or imputed):**")
        st.markdown(
            "- Per-query `Mean` and `Std` (`Combined` scenario = 50% Min + 50% Max) from each "
            "model's latest snapshot at the selected output length (`Short` 300, `Medium` 1,000, "
            "`Long` 1,500, `Extra Long` 2,000 tokens).\n"
            "- Host grid carbon intensity (`CIF`) is already baked into the dataset's carbon columns — "
            "EcoSimulator never multiplies by CIF again."
        )
        st.markdown("**Calculated workload extrapolations:**")
        for formula in cur.formulas:
            st.markdown(f"- `{formula}`")
        st.markdown("**Active simulation assumptions:**")
        for note in cur.assumptions:
            st.markdown(f"- {note}")

    provenance_block(
        data,
        {
            "metric": f"{m_label}, Combined scenario",
            "cadence": f"{req_per_day:,}/day × {days_per_month} days/mo ({annual_vol:,}/yr)",
        },
    )
