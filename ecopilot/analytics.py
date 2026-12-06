"""
EcoPilot analytical intelligence layer.

Provides:
1. Model Substitution Analysis — identifies environmentally cheaper,
   quality-preserving alternatives and distinguishes Pareto-dominating
   replacements from acceptable quality-tradeoff replacements.
2. Sensitivity Analysis — evaluates decision stability and flip boundaries
   across priority weights, quality bars, and environmental budgets by reusing
   `DecisionEngine.recommend()` directly.
3. Automatic Insight Discovery — extracts ranked, evidence-backed findings
   from the active dataset, separating measured facts, calculated metrics,
   configurable assumptions, and non-causal interpretations.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from .data import ENV_METRICS, EcoData, LENGTH_TOKENS
from .engine import DecisionEngine, PRIORITY_PROFILES, Recommendation
from .pareto import pareto_mask, quality_premium_table
from .tasks import TASKS, TASK_ORDER, task_for


# --------------------------------------------------------------------------
# 1. Model Substitution Analysis
# --------------------------------------------------------------------------


@dataclass
class SubstitutionResult:
    target_model: str
    task_key: str
    benchmark_key: str
    length: str
    metric: str
    target_quality: float
    target_impact: float
    target_ttft_s: float
    alternatives: pd.DataFrame
    assumptions: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


def _substitution_from_frames(
    view: pd.DataFrame,
    bench: pd.DataFrame,
    bench_key: str,
    task_label: str,
    *,
    target_model: str,
    task_key: str,
    length: str,
    metric: str,
    max_quality_loss_ratio: float,
    max_quality_loss_pts: float | None,
    max_ttft_s: float | None,
    max_impact: float | None,
    projection_queries: int,
) -> SubstitutionResult:
    """Core substitution evaluation on precomputed single-length `view` & `bench` frames."""
    qkey, m_label, m_unit = ENV_METRICS[metric]
    unit_short = m_unit.split()[0]

    assumptions = [
        f"Task '{task_label}' evaluated on single benchmark '{bench_key or 'none'}'.",
        f"Output length fixed at '{length}' ({LENGTH_TOKENS.get(length, '?')} tokens).",
        f"Impact metric: {m_label} (Combined scenario = 50% Min + 50% Max).",
        f"Acceptable quality loss: <= {max_quality_loss_ratio:.1%} relative"
        + (f" and <= {max_quality_loss_pts:.1f} pts" if max_quality_loss_pts is not None else "")
        + ".",
        f"Volume impact projection assumes {projection_queries:,} identical queries.",
    ]
    if max_ttft_s is not None:
        assumptions.append(f"Latency constraint: TTFT <= {max_ttft_s:.1f} s.")
    if max_impact is not None:
        assumptions.append(f"Environmental budget: <= {max_impact:.3g} {unit_short}/query.")

    empty_df = pd.DataFrame()
    if target_model not in view.index or not bench_key:
        return SubstitutionResult(
            target_model=target_model,
            task_key=task_key,
            benchmark_key=bench_key,
            length=length,
            metric=metric,
            target_quality=float("nan"),
            target_impact=float("nan"),
            target_ttft_s=float("nan"),
            alternatives=empty_df,
            assumptions=assumptions,
            warnings=[f"Target model '{target_model}' or benchmark unavailable at {length}."],
        )

    mean_col = f"{qkey}__combined__mean"
    t_row = view.loc[target_model]
    t_qual = float(bench.at[target_model, bench_key]) if bench_key in bench.columns else float("nan")
    t_imp = float(t_row.get(mean_col, np.nan))
    t_ttft = float(t_row.get("ttft", np.nan))
    t_carb = float(t_row.get("carbon_gco2e__combined__mean", np.nan))
    t_eng = float(t_row.get("energy_wh__combined__mean", np.nan))
    t_wat = float(t_row.get("water_total_ml__combined__mean", np.nan))

    if not np.isfinite(t_qual) or not np.isfinite(t_imp) or t_imp <= 0:
        return SubstitutionResult(
            target_model=target_model,
            task_key=task_key,
            benchmark_key=bench_key,
            length=length,
            metric=metric,
            target_quality=t_qual,
            target_impact=t_imp,
            target_ttft_s=t_ttft,
            alternatives=empty_df,
            assumptions=assumptions,
            warnings=[
                f"Target model '{target_model}' lacks valid benchmark quality or "
                "positive impact data; substitutions cannot be quantified."
            ],
        )

    min_allowed_q = t_qual * (1.0 - max_quality_loss_ratio)
    if max_quality_loss_pts is not None:
        min_allowed_q = max(min_allowed_q, t_qual - max_quality_loss_pts)

    rows: list[dict] = []
    for cand in view.index:
        if cand == target_model:
            continue
        c_row = view.loc[cand]
        c_qual = float(bench.at[cand, bench_key]) if bench_key in bench.columns else float("nan")
        c_imp = float(c_row.get(mean_col, np.nan))
        c_ttft = float(c_row.get("ttft", np.nan))
        if not np.isfinite(c_qual) or not np.isfinite(c_imp) or c_imp <= 0:
            continue
        if c_imp >= t_imp:
            continue

        is_dominator = (c_qual >= t_qual) and (c_imp < t_imp)
        passes_quality = c_qual >= min_allowed_q
        passes_latency = (
            max_ttft_s is None or np.isnan(c_ttft) or c_ttft <= max_ttft_s
        )
        passes_budget = max_impact is None or c_imp <= max_impact
        if not (passes_quality and passes_latency and passes_budget):
            continue

        q_diff = c_qual - t_qual
        q_ret = (c_qual / t_qual) if t_qual > 0 else float("nan")
        imp_saved = t_imp - c_imp
        imp_saved_pct = imp_saved / t_imp

        c_carb = float(c_row.get("carbon_gco2e__combined__mean", np.nan))
        c_eng = float(c_row.get("energy_wh__combined__mean", np.nan))
        c_wat = float(c_row.get("water_total_ml__combined__mean", np.nan))

        carb_diff = (t_carb - c_carb) if np.isfinite(t_carb) and np.isfinite(c_carb) else float("nan")
        eng_diff = (t_eng - c_eng) if np.isfinite(t_eng) and np.isfinite(c_eng) else float("nan")
        wat_diff = (t_wat - c_wat) if np.isfinite(t_wat) and np.isfinite(c_wat) else float("nan")
        ttft_diff = (c_ttft - t_ttft) if np.isfinite(t_ttft) and np.isfinite(c_ttft) else float("nan")

        tier = "zero_regret_dominator" if is_dominator else "quality_bounded_tradeoff"
        q_phrase = (
            f"improves {bench_key} by +{q_diff:.1f} pts"
            if q_diff > 0
            else (f"matches {bench_key} ({c_qual:.1f})"
                  if q_diff == 0
                  else f"retains {q_ret:.1%} of quality ({q_diff:+.1f} pts)")
        )
        reason = (
            f"{'Zero-regret Pareto replacement' if is_dominator else 'Quality-bounded replacement'}: "
            f"{cand} cuts {m_label.lower()} by {imp_saved_pct:.1%} "
            f"({t_imp:.3g} -> {c_imp:.3g} {unit_short}/query) and {q_phrase}."
        )

        rows.append({
            "alternative_model": cand,
            "company": str(c_row.get("company", "")),
            "size": str(c_row.get("size", "")),
            "substitution_tier": tier,
            "is_pareto_dominator": is_dominator,
            "quality": c_qual,
            "quality_diff": q_diff,
            "quality_retention": q_ret,
            "impact": c_imp,
            "impact_saved": imp_saved,
            "impact_saved_pct": imp_saved_pct,
            "carbon_saved_g": carb_diff,
            "energy_saved_wh": eng_diff,
            "water_saved_ml": wat_diff,
            "ttft_s": c_ttft,
            "ttft_diff_s": ttft_diff,
            "projected_saved_at_volume": imp_saved * projection_queries,
            "explanation": reason,
        })

    if not rows:
        return SubstitutionResult(
            target_model=target_model,
            task_key=task_key,
            benchmark_key=bench_key,
            length=length,
            metric=metric,
            target_quality=t_qual,
            target_impact=t_imp,
            target_ttft_s=t_ttft,
            alternatives=empty_df,
            assumptions=assumptions,
            warnings=[
                f"No eligible replacement for '{target_model}' satisfies the "
                "quality-loss and operational constraints."
            ],
        )

    alt_df = pd.DataFrame(rows).sort_values(
        by=["is_pareto_dominator", "impact_saved_pct", "quality_diff", "alternative_model"],
        ascending=[False, False, False, True],
        kind="mergesort",
    ).reset_index(drop=True)

    return SubstitutionResult(
        target_model=target_model,
        task_key=task_key,
        benchmark_key=bench_key,
        length=length,
        metric=metric,
        target_quality=t_qual,
        target_impact=t_imp,
        target_ttft_s=t_ttft,
        alternatives=alt_df,
        assumptions=assumptions,
    )


def substitution_analysis(
    data: EcoData,
    engine: DecisionEngine,
    *,
    target_model: str,
    task_key: str,
    length: str = "Medium",
    metric: str = "carbon",
    max_quality_loss_ratio: float = 0.05,
    max_quality_loss_pts: float | None = None,
    max_ttft_s: float | None = None,
    max_impact: float | None = None,
    projection_queries: int = 10_000,
) -> SubstitutionResult:
    """Find valid, environmentally cheaper substitutes for `target_model`.

    Distinguishes between:
      * Pareto-dominating replacements (`quality >= target` and `impact < target`)
      * Quality-bounded trade-off replacements (small quality loss within the
        configured threshold, still passing operational constraints).
    """
    if metric not in ENV_METRICS:
        raise ValueError(f"Unknown metric {metric!r}.")
    if not (0.0 <= max_quality_loss_ratio < 1.0):
        raise ValueError("max_quality_loss_ratio must be in [0, 1).")
    if max_quality_loss_pts is not None and max_quality_loss_pts < 0:
        raise ValueError("max_quality_loss_pts must be non-negative.")
    if max_ttft_s is not None and max_ttft_s <= 0:
        raise ValueError("max_ttft_s must be positive.")
    if max_impact is not None and max_impact <= 0:
        raise ValueError("max_impact must be positive.")
    if projection_queries <= 0:
        raise ValueError("projection_queries must be positive.")

    task = task_for(task_key)
    view = data.model_view(length)
    bench = data.benchmark_scores(length)
    bench_key = engine._select_benchmark(task, bench) or ""
    return _substitution_from_frames(
        view,
        bench,
        bench_key,
        task.label,
        target_model=target_model,
        task_key=task_key,
        length=length,
        metric=metric,
        max_quality_loss_ratio=max_quality_loss_ratio,
        max_quality_loss_pts=max_quality_loss_pts,
        max_ttft_s=max_ttft_s,
        max_impact=max_impact,
        projection_queries=projection_queries,
    )


def _scan_top_substitutions_from_frames(
    view: pd.DataFrame,
    bench: pd.DataFrame,
    engine: DecisionEngine,
    *,
    task_key: str,
    length: str = "Medium",
    metric: str = "carbon",
    max_quality_loss_ratio: float = 0.0,
    top_n: int = 10,
) -> pd.DataFrame:
    if metric not in ENV_METRICS:
        raise ValueError(f"Unknown metric {metric!r}.")
    if not (0.0 <= max_quality_loss_ratio < 1.0):
        raise ValueError("max_quality_loss_ratio must be in [0, 1).")
    if top_n <= 0:
        raise ValueError("top_n must be positive.")

    task = task_for(task_key)
    bench_key = engine._select_benchmark(task, bench)
    if not bench_key:
        return pd.DataFrame()

    rows: list[dict] = []
    for model in view.index:
        res = _substitution_from_frames(
            view,
            bench,
            bench_key,
            task.label,
            target_model=model,
            task_key=task_key,
            length=length,
            metric=metric,
            max_quality_loss_ratio=max_quality_loss_ratio,
            max_quality_loss_pts=None,
            max_ttft_s=None,
            max_impact=None,
            projection_queries=10_000,
        )
        if res.alternatives.empty:
            continue
        best = res.alternatives.iloc[0]
        rows.append({
            "original_model": model,
            "original_quality": res.target_quality,
            "original_impact": res.target_impact,
            "alternative_model": best["alternative_model"],
            "alternative_quality": best["quality"],
            "alternative_impact": best["impact"],
            "is_pareto_dominator": bool(best["is_pareto_dominator"]),
            "quality_diff": best["quality_diff"],
            "impact_saved": best["impact_saved"],
            "impact_saved_pct": best["impact_saved_pct"],
            "carbon_saved_g": best["carbon_saved_g"],
            "energy_saved_wh": best["energy_saved_wh"],
            "water_saved_ml": best["water_saved_ml"],
            "ttft_diff_s": best["ttft_diff_s"],
            "explanation": best["explanation"],
        })

    if not rows:
        return pd.DataFrame()
    out = pd.DataFrame(rows).sort_values(
        by=["impact_saved", "impact_saved_pct", "original_model"],
        ascending=[False, False, True],
        kind="mergesort",
    )
    return out.head(top_n).reset_index(drop=True)


def scan_top_substitutions(
    data: EcoData,
    engine: DecisionEngine,
    *,
    task_key: str,
    length: str = "Medium",
    metric: str = "carbon",
    max_quality_loss_ratio: float = 0.0,
    top_n: int = 10,
) -> pd.DataFrame:
    """Scan all scored models for a task and surface highest-saving replacements."""
    view = data.model_view(length)
    bench = data.benchmark_scores(length)
    return _scan_top_substitutions_from_frames(
        view,
        bench,
        engine,
        task_key=task_key,
        length=length,
        metric=metric,
        max_quality_loss_ratio=max_quality_loss_ratio,
        top_n=top_n,
    )


# --------------------------------------------------------------------------
# 2. Sensitivity Analysis (reusing DecisionEngine directly)
# --------------------------------------------------------------------------


@dataclass
class SensitivityResult:
    task_key: str
    benchmark_key: str
    length: str
    metric: str
    baseline_profile: str
    baseline_threshold_ratio: float
    baseline_model: str | None
    baseline_impact: float
    baseline_quality: float
    profile_sweep: pd.DataFrame
    weight_sweep: pd.DataFrame
    threshold_sweep: pd.DataFrame
    budget_sweep: pd.DataFrame
    overall_stability: float          # share of feasible sweeps selecting baseline_model
    feasible_fraction: float          # share of sweep runs with >=1 eligible model
    is_unstable: bool
    decision_boundaries: list[str] = field(default_factory=list)
    assumptions: list[str] = field(default_factory=list)
    scope: dict = field(default_factory=dict)


def sensitivity_analysis(
    engine: DecisionEngine,
    *,
    task_key: str,
    length: str = "Medium",
    metric: str = "carbon",
    baseline_profile: str = "green",
    threshold_ratio: float = 0.90,
    max_ttft_s: float | None = None,
    min_quality: float | None = None,
    max_impact: float | None = None,
    impact_weights: tuple[float, ...] = (0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9),
    threshold_ratios: tuple[float, ...] = (0.70, 0.75, 0.80, 0.85, 0.90, 0.95, 1.00),
    budget_multipliers: tuple[float, ...] = (0.25, 0.50, 0.75, 1.00, 1.25),
    quality_to_latency_ratio: float = 2.0,
) -> SensitivityResult:
    """Evaluate how recommendations change under weight, quality-bar, and budget perturbations."""
    if quality_to_latency_ratio <= 0:
        raise ValueError("quality_to_latency_ratio must be positive.")

    base_rec: Recommendation = engine.recommend(
        task_key,
        length=length,
        metric=metric,
        profile=baseline_profile,
        threshold_ratio=threshold_ratio,
        max_ttft_s=max_ttft_s,
        min_quality=min_quality,
        max_impact=max_impact,
    )
    base_best = base_rec.best
    base_model = base_best.model if base_best is not None else None
    base_impact = base_best.impact_mean if base_best is not None else float("nan")
    base_quality = base_best.quality if base_best is not None else float("nan")

    # 1) Standard profiles
    prof_rows: list[dict] = []
    for pkey, pinfo in PRIORITY_PROFILES.items():
        r = engine.recommend(
            task_key, length=length, metric=metric, profile=pkey,
            threshold_ratio=threshold_ratio, max_ttft_s=max_ttft_s,
            min_quality=min_quality, max_impact=max_impact,
        )
        w = pinfo["weights"]
        prof_rows.append({
            "profile": pkey,
            "w_impact": w["impact"],
            "w_quality": w["quality"],
            "w_latency": w["latency"],
            "recommended_model": r.best.model if r.best else None,
            "quality": r.best.quality if r.best else float("nan"),
            "impact": r.best.impact_mean if r.best else float("nan"),
            "eligible_count": len(r.eligible),
            "matches_baseline": (r.best.model == base_model) if (r.best and base_model) else False,
        })
    profile_df = pd.DataFrame(prof_rows)

    # 2) Impact weight sweep
    weight_rows: list[dict] = []
    for wi in impact_weights:
        if not (0.0 <= wi <= 1.0):
            raise ValueError("All impact_weights must be in [0, 1].")
        rem = 1.0 - wi
        wq = rem * (quality_to_latency_ratio / (quality_to_latency_ratio + 1.0))
        wl = rem - wq
        r = engine.recommend(
            task_key, length=length, metric=metric, profile=baseline_profile,
            threshold_ratio=threshold_ratio, max_ttft_s=max_ttft_s,
            min_quality=min_quality, max_impact=max_impact,
            custom_weights={"impact": wi, "quality": wq, "latency": wl},
        )
        weight_rows.append({
            "w_impact": round(wi, 3),
            "w_quality": round(wq, 3),
            "w_latency": round(wl, 3),
            "recommended_model": r.best.model if r.best else None,
            "quality": r.best.quality if r.best else float("nan"),
            "impact": r.best.impact_mean if r.best else float("nan"),
            "eligible_count": len(r.eligible),
            "matches_baseline": (r.best.model == base_model) if (r.best and base_model) else False,
        })
    weight_df = pd.DataFrame(weight_rows)

    # 3) Quality threshold sweep
    thresh_rows: list[dict] = []
    for tr in threshold_ratios:
        r = engine.recommend(
            task_key, length=length, metric=metric, profile=baseline_profile,
            threshold_ratio=tr, max_ttft_s=max_ttft_s,
            min_quality=min_quality, max_impact=max_impact,
        )
        thresh_rows.append({
            "threshold_ratio": float(tr),
            "recommended_model": r.best.model if r.best else None,
            "quality": r.best.quality if r.best else float("nan"),
            "impact": r.best.impact_mean if r.best else float("nan"),
            "eligible_count": len(r.eligible),
            "matches_baseline": (r.best.model == base_model) if (r.best and base_model) else False,
        })
    thresh_df = pd.DataFrame(thresh_rows)

    # 4) Environmental budget sweep (around baseline impact or eligible median)
    budget_rows: list[dict] = []
    ref_impact = base_impact
    if not np.isfinite(ref_impact) and base_rec.candidates:
        valid_imp = [c.impact_mean for c in base_rec.candidates if np.isfinite(c.impact_mean) and c.impact_mean > 0]
        if valid_imp:
            ref_impact = float(np.median(valid_imp))

    budgets: list[float | None] = []
    if np.isfinite(ref_impact) and ref_impact > 0:
        for mult in budget_multipliers:
            if mult > 0:
                budgets.append(round(float(ref_impact * mult), 6))
    budgets.append(None)  # unbounded reference

    for b in budgets:
        r = engine.recommend(
            task_key, length=length, metric=metric, profile=baseline_profile,
            threshold_ratio=threshold_ratio, max_ttft_s=max_ttft_s,
            min_quality=min_quality, max_impact=b,
        )
        budget_rows.append({
            "max_impact": b if b is not None else float("inf"),
            "budget_label": "Unbounded" if b is None else f"{b:.3g}",
            "recommended_model": r.best.model if r.best else None,
            "quality": r.best.quality if r.best else float("nan"),
            "impact": r.best.impact_mean if r.best else float("nan"),
            "eligible_count": len(r.eligible),
            "matches_baseline": (r.best.model == base_model) if (r.best and base_model) else False,
        })
    budget_df = pd.DataFrame(budget_rows)

    # Stability & boundaries
    all_runs = pd.concat(
        [profile_df[["recommended_model", "matches_baseline"]],
         weight_df[["recommended_model", "matches_baseline"]],
         thresh_df[["recommended_model", "matches_baseline"]],
         budget_df[["recommended_model", "matches_baseline"]]],
        ignore_index=True,
    )
    feasible = all_runs["recommended_model"].notna()
    feasible_fraction = float(feasible.mean()) if len(all_runs) else 0.0
    overall_stability = (
        float(all_runs.loc[feasible, "matches_baseline"].mean())
        if feasible.any() else 0.0
    )

    boundaries: list[str] = []
    _collect_flips(weight_df, "w_impact", "impact weight", boundaries)
    _collect_flips(thresh_df, "threshold_ratio", "quality bar", boundaries)
    _collect_flips(budget_df, "budget_label", "environmental budget", boundaries)
    n_prof_winners = profile_df["recommended_model"].dropna().nunique()
    if n_prof_winners > 1:
        mapping = ", ".join(
            f"{r['profile']}={r['recommended_model']}"
            for _, r in profile_df.iterrows() if r["recommended_model"]
        )
        boundaries.append(f"Priority profiles select different winners ({mapping}).")

    is_unstable = (overall_stability < 0.65) or (n_prof_winners > 1)

    assumptions = [
        "Every sensitivity point re-executes DecisionEngine.recommend() on the exact same benchmark and output length.",
        f"Custom weight sweep varies impact weight while splitting remaining weight in a {quality_to_latency_ratio:.1f}:1 quality-to-latency ratio.",
        "Stability score measures the share of feasible perturbed configurations that keep the baseline winner.",
    ]
    scope = {
        "task_key": task_key,
        "benchmark_key": base_rec.benchmark_key,
        "length": length,
        "metric": metric,
        "baseline_profile": baseline_profile,
        "threshold_ratio": threshold_ratio,
        "max_ttft_s": max_ttft_s,
        "min_quality": min_quality,
        "max_impact": max_impact,
    }

    return SensitivityResult(
        task_key=task_key,
        benchmark_key=base_rec.benchmark_key,
        length=length,
        metric=metric,
        baseline_profile=baseline_profile,
        baseline_threshold_ratio=threshold_ratio,
        baseline_model=base_model,
        baseline_impact=base_impact,
        baseline_quality=base_quality,
        profile_sweep=profile_df,
        weight_sweep=weight_df,
        threshold_sweep=thresh_df,
        budget_sweep=budget_df,
        overall_stability=overall_stability,
        feasible_fraction=feasible_fraction,
        is_unstable=is_unstable,
        decision_boundaries=boundaries,
        assumptions=assumptions,
        scope=scope,
    )


def _collect_flips(df: pd.DataFrame, param_col: str, label: str, out: list[str]) -> None:
    if len(df) < 2:
        return
    prev_m = df.iloc[0]["recommended_model"]
    prev_p = df.iloc[0][param_col]
    for idx in range(1, len(df)):
        cur_m = df.iloc[idx]["recommended_model"]
        cur_p = df.iloc[idx][param_col]
        if cur_m != prev_m:
            out.append(
                f"At {label} {prev_p} -> {cur_p}: winner shifts from "
                f"{prev_m or 'infeasible'} to {cur_m or 'infeasible'}."
            )
        prev_m, prev_p = cur_m, cur_p


# --------------------------------------------------------------------------
# 3. Automatic Insight Discovery
# --------------------------------------------------------------------------


@dataclass
class Insight:
    id: str
    title: str
    category: str
    measured_facts: list[str]
    calculated_metrics: list[str]
    assumptions: list[str]
    interpretation: str
    affected_models: list[str]
    score: float                      # composite ranking score (0-100)
    subscores: dict[str, float] = field(default_factory=dict)


def discover_insights(
    data: EcoData,
    engine: DecisionEngine,
    *,
    length: str = "Medium",
    metric: str = "carbon",
) -> list[Insight]:
    """Extract ranked, evidence-backed insights dynamically from the loaded dataset.

    Only insights with verified empirical support in the active data are returned.
    """
    view = data.model_view(length)
    bench = data.benchmark_scores(length)
    qkey, m_label, m_unit = ENV_METRICS[metric]
    unit_short = m_unit.split()[0]
    mean_col = f"{qkey}__combined__mean"

    insights: list[Insight] = []

    # 1. Environmental spread & top efficiency performer
    if mean_col in view.columns:
        valid_imp = view[mean_col].dropna()
        valid_imp = valid_imp[valid_imp > 0]
        if len(valid_imp) >= 5:
            lo_m = str(valid_imp.idxmin())
            hi_m = str(valid_imp.idxmax())
            lo_v = float(valid_imp.min())
            hi_v = float(valid_imp.max())
            med_v = float(valid_imp.median())
            spread = hi_v / lo_v
            p95_v = float(valid_imp.quantile(0.95))
            insights.append(Insight(
                id="env_spread",
                title=f"{spread:,.0f}x per-query {m_label.lower()} spread across models",
                category="Best environmental performers",
                measured_facts=[
                    f"Lowest {m_label.lower()} at {length}: {lo_m} = {lo_v:.4g} {unit_short}/query.",
                    f"Highest {m_label.lower()} at {length}: {hi_m} = {hi_v:.4g} {unit_short}/query.",
                    f"Median across {len(valid_imp)} scored models: {med_v:.4g} {unit_short}/query (95th pct: {p95_v:.4g}).",
                ],
                calculated_metrics=[
                    f"Max-to-min ratio: {spread:,.1f}x at fixed {length} output length.",
                    f"95th-to-median outlier ratio: {p95_v / med_v:.1f}x.",
                ],
                assumptions=[f"Per-model latest snapshot at {length} output length, Combined scenario."],
                interpretation=(
                    "Defaulting to the heaviest flagship model multiplies per-query impact by "
                    "orders of magnitude compared with smaller models; quality gating is required "
                    "to avoid routing hard tasks to ultra-small models that fail quality bars."
                ),
                affected_models=[lo_m, hi_m],
                score=94.0,
                subscores={"statistical_support": 98, "practical_importance": 95, "impact_potential": 96, "data_reliability": 87},
            ))

    # 2. Dominated models & zero-regret substitution opportunities across tasks
    total_evals = 0
    total_dom = 0
    best_sub: dict | None = None
    for tkey in TASK_ORDER:
        bk = engine._select_benchmark(TASKS[tkey], bench)
        if not bk or mean_col not in view.columns:
            continue
        sub_df = pd.DataFrame({"q": bench[bk], "i": view[mean_col]}).dropna()
        sub_df = sub_df[sub_df["i"] > 0]
        if len(sub_df) < 4:
            continue
        pm = pareto_mask(sub_df["q"], sub_df["i"])
        total_evals += len(sub_df)
        total_dom += int((~pm).sum())
        top_subs = _scan_top_substitutions_from_frames(
            view, bench, engine, task_key=tkey, length=length, metric=metric,
            max_quality_loss_ratio=0.0, top_n=1,
        )
        if not top_subs.empty:
            cand = top_subs.iloc[0].to_dict()
            cand["task_label"] = TASKS[tkey].label
            cand["benchmark"] = bk
            if best_sub is None or cand["impact_saved"] > best_sub["impact_saved"]:
                best_sub = cand

    if total_evals > 0 and best_sub is not None:
        dom_share = total_dom / total_evals
        insights.append(Insight(
            id="zero_regret_substitutions",
            title=f"{dom_share:.0%} of task evaluations are strictly Pareto-dominated",
            category="Potential substitutions",
            measured_facts=[
                f"Across evaluated tasks at {length}, {total_dom} of {total_evals} model-task pairs are dominated.",
                f"In {best_sub['task_label']} ({best_sub['benchmark']}): {best_sub['original_model']} "
                f"(quality {best_sub['original_quality']:.1f}, {best_sub['original_impact']:.3g} {unit_short}) "
                f"vs {best_sub['alternative_model']} (quality {best_sub['alternative_quality']:.1f}, "
                f"{best_sub['alternative_impact']:.3g} {unit_short}).",
            ],
            calculated_metrics=[
                f"Switching {best_sub['original_model']} -> {best_sub['alternative_model']} saves "
                f"{best_sub['impact_saved_pct']:.1%} ({best_sub['impact_saved']:.3g} {unit_short}/query) "
                f"with {best_sub['quality_diff']:+.1f} benchmark points.",
            ],
            assumptions=["Single-benchmark latest snapshot per model; Combined scenario."],
            interpretation=(
                "Dominated models consume more resources without delivering higher benchmark scores; "
                "replacing them with Pareto-dominating alternatives reduces environmental impact with zero measured quality loss."
            ),
            affected_models=[best_sub["original_model"], best_sub["alternative_model"]],
            score=92.0,
            subscores={"statistical_support": 94, "practical_importance": 95, "impact_potential": 94, "data_reliability": 85},
        ))

    # 3. Steepest Quality Premium / diminishing returns across tasks
    steepest: dict | None = None
    for tkey in TASK_ORDER:
        bk = engine._select_benchmark(TASKS[tkey], bench)
        if not bk or mean_col not in view.columns:
            continue
        frame = pd.DataFrame({"q": bench[bk], "i": view[mean_col]})
        qp = quality_premium_table(
            frame, quality_col="q", impact_col="i",
            benchmark_key=bk, length=length, metric=metric, impact_unit=unit_short,
        )
        if qp.steps.empty:
            continue
        dim = qp.steps[qp.steps["diminishing_returns"]]
        top_step = (dim if not dim.empty else qp.steps).sort_values("quality_premium", ascending=False).iloc[0]
        if steepest is None or top_step["quality_premium"] > steepest["quality_premium"]:
            steepest = dict(top_step)
            steepest["task_label"] = TASKS[tkey].label
            steepest["benchmark"] = bk
            steepest["median_premium"] = qp.median_premium

    if steepest is not None and np.isfinite(steepest["quality_premium"]):
        mult = (
            steepest["quality_premium"] / steepest["median_premium"]
            if np.isfinite(steepest["median_premium"]) and steepest["median_premium"] > 0
            else float("nan")
        )
        insights.append(Insight(
            id="diminishing_returns",
            title=f"Steep diminishing returns at the frontier in {steepest['task_label']}",
            category="Models with diminishing returns",
            measured_facts=[
                f"On {steepest['benchmark']} ({length}): {steepest['from_model']} scores {steepest['from_quality']:.1f} "
                f"at {steepest['from_impact']:.3g} {unit_short}, while {steepest['to_model']} scores "
                f"{steepest['to_quality']:.1f} at {steepest['to_impact']:.3g} {unit_short}.",
            ],
            calculated_metrics=[
                f"Marginal Quality Premium: {steepest['quality_premium']:.3g} {unit_short}/point "
                f"(+{steepest['impact_increase_pct']:.0%} {m_label.lower()} for +{steepest['delta_quality']:.1f} pts)"
                + (f" — {mult:.1f}x the task's median frontier premium." if np.isfinite(mult) else "."),
            ],
            assumptions=["Computed along consecutive non-dominated frontier models on a single benchmark."],
            interpretation=(
                "Chasing the final 1–3 percentage points at the top of a frontier carries a dramatically higher "
                "marginal environmental cost than earlier quality tiers; setting a realistic quality bar captures major savings."
            ),
            affected_models=[steepest["from_model"], steepest["to_model"]],
            score=89.0,
            subscores={"statistical_support": 90, "practical_importance": 92, "impact_potential": 88, "data_reliability": 86},
        ))

    # 4. Water breakdown: Site cooling vs upstream Source water
    ws_col = "water_site_ml__combined__mean"
    wsrc_col = "water_source_ml__combined__mean"
    wt_col = "water_total_ml__combined__mean"
    if all(c in view.columns for c in (ws_col, wsrc_col, wt_col)):
        w_sub = view[[ws_col, wsrc_col, wt_col]].dropna()
        w_sub = w_sub[w_sub[wt_col] > 0]
        if len(w_sub) >= 5:
            src_share = (w_sub[wsrc_col] / w_sub[wt_col]).median()
            site_med = float(w_sub[ws_col].median())
            src_med = float(w_sub[wsrc_col].median())
            tot_med = float(w_sub[wt_col].median())
            insights.append(Insight(
                id="water_source_dominance",
                title=f"Indirect source water drives {src_share:.0%} of median total water footprint",
                category="Environmental outliers",
                measured_facts=[
                    f"Across {len(w_sub)} models ({length}): median Site water = {site_med:.2f} mL, "
                    f"median Source water = {src_med:.2f} mL, median Total = {tot_med:.2f} mL/query.",
                ],
                calculated_metrics=[
                    f"Median Source-to-Total water share: {src_share:.1%}.",
                ],
                assumptions=["Combined scenario modelled estimates; Water Total = Water Site + Water Source."],
                interpretation=(
                    "Evaluating only on-site data-center cooling water overlooks the majority of water consumption, "
                    "which originates upstream in electricity generation."
                ),
                affected_models=[],
                score=85.0,
                subscores={"statistical_support": 95, "practical_importance": 84, "impact_potential": 78, "data_reliability": 83},
            ))

    # 5. Host infrastructure / grid intensity (CIF) differences
    if all(c in view.columns for c in ("host", "cif", "energy_wh__combined__mean", "carbon_gco2e__combined__mean")):
        h_df = view[["host", "cif", "energy_wh__combined__mean", "carbon_gco2e__combined__mean"]].dropna()
        if h_df["host"].nunique() >= 2:
            host_cif = h_df.groupby("host")["cif"].median().sort_values()
            clean_host = str(host_cif.index[0])
            dirty_host = str(host_cif.index[-1])
            clean_cif = float(host_cif.iloc[0])
            dirty_cif = float(host_cif.iloc[-1])
            if clean_cif > 0 and dirty_cif > clean_cif:
                insights.append(Insight(
                    id="host_cif_gap",
                    title=f"Host grid carbon intensity varies {dirty_cif / clean_cif:.2f}x across hosting platforms",
                    category="Quality versus environmental efficiency",
                    measured_facts=[
                        f"Lowest median host CIF: {clean_host} ({clean_cif:.3f} kgCO2e/kWh); "
                        f"highest median host CIF: {dirty_host} ({dirty_cif:.3f} kgCO2e/kWh).",
                    ],
                    calculated_metrics=[
                        f"Per-Wh carbon multiplier ratio between {dirty_host} and {clean_host}: {dirty_cif / clean_cif:.2f}x.",
                    ],
                    assumptions=["Measured from dataset CIF column at each model's latest snapshot; carbon = energy * CIF."],
                    interpretation=(
                        "Carbon emissions depend on both model compute energy and host grid carbon intensity, "
                        "so identical energy footprints produce different carbon footprints across hosts."
                    ),
                    affected_models=[],
                    score=82.0,
                    subscores={"statistical_support": 90, "practical_importance": 80, "impact_potential": 79, "data_reliability": 80},
                ))

    # 6. Output-length multiplier effect (Short 300 -> Extra Long 2,000 tokens)
    if "length" in data._df.columns and mean_col in data._df.columns:
        piv, _ = data.impact_table(metric)
        if "Short" in piv.columns and "Extra Long" in piv.columns:
            both = piv[["Short", "Extra Long"]].dropna()
            both = both[(both["Short"] > 0) & (both["Extra Long"] > 0)]
            if len(both) >= 5:
                ratios = both["Extra Long"] / both["Short"]
                med_mult = float(ratios.median())
                max_m = str(ratios.idxmax())
                max_mult = float(ratios.max())
                insights.append(Insight(
                    id="output_length_multiplier",
                    title=f"Extra Long (2,000 tok) outputs cost {med_mult:.1f}x Short (300 tok) {m_label.lower()}",
                    category="Quality versus environmental efficiency",
                    measured_facts=[
                        f"Observed across {len(both)} models with both Short (300 tok) and Extra Long (2,000 tok) data.",
                        f"Highest scaling observed: {max_m} at {max_mult:.1f}x.",
                    ],
                    calculated_metrics=[
                        f"Median Extra Long / Short {m_label.lower()} ratio: {med_mult:.2f}x (for {2000/300:.2f}x output tokens).",
                    ],
                    assumptions=["Per-model latest snapshot comparison across fixed dataset length buckets."],
                    interpretation=(
                        "Bounding generated output length is one of the strongest levers for lowering per-query impact, "
                        "often matching or exceeding model-tier switching."
                    ),
                    affected_models=[max_m],
                    score=81.0,
                    subscores={"statistical_support": 88, "practical_importance": 85, "impact_potential": 82, "data_reliability": 70},
                ))

    # 7. Temporal & benchmark coverage caveats
    shifts = data.era_shifts.get("intelligence_index", [])
    n_latest = (
        int(data._df[data._df["snapshot_date"] == data._df["snapshot_date"].max()]["model"].nunique())
        if "snapshot_date" in data._df.columns else data.provenance.n_models
    )
    n_total = data.provenance.n_models
    sparse_benches = [
        b for b in bench.columns
        if b != "chatbot_arena" and bench[b].notna().mean() < 0.25
    ] if not bench.empty else []

    if shifts or n_latest < n_total or sparse_benches:
        facts = [
            f"Global latest snapshot ({data.provenance.snapshot_max}) covers {n_latest}/{n_total} models ({n_latest / n_total:.0%}).",
        ]
        if shifts:
            sh = shifts[0]
            facts.append(
                f"Intelligence Index shows a longitudinal step change on {sh['date']} across "
                f"{sh['models_shifted']} models (median Δ {sh['median_delta']:+.1f} pts)."
            )
        if sparse_benches:
            facts.append(
                f"{len(sparse_benches)} legacy/niche benchmark(s) cover <25% of models at {length}: "
                f"{', '.join(sparse_benches[:5])}."
            )
        insights.append(Insight(
            id="temporal_and_coverage_caveats",
            title="Snapshot-era drift and sparse benchmarks require cautious cross-model comparison",
            category="Temporal data inconsistencies",
            measured_facts=facts,
            calculated_metrics=[
                f"Latest-date coverage gap: {n_total - n_latest} models rely on earlier snapshots.",
            ],
            assumptions=["Dynamic shift detection: >= 15-pt composite jump while GPQA/LiveCodeBench stay within ±2 pts."],
            interpretation=(
                "Comparing composite Intelligence Index scores across a recalibration boundary—or imputing missing "
                "legacy benchmarks—would distort model rankings; EcoPilot prefers task-specific benchmarks and never imputes."
            ),
            affected_models=[],
            score=79.0,
            subscores={"statistical_support": 86, "practical_importance": 88, "impact_potential": 62, "data_reliability": 80},
        ))

    return sorted(insights, key=lambda ins: (-ins.score, ins.id))
