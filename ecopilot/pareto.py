"""
Pareto frontier and Quality Premium analysis for EcoPilot.

Dominance definition (multi-objective):
    Given objectives j = 1..k with directions s_j in {+1 (maximise), -1 (minimise)}:
    model Y strictly dominates model X (Y > X) if and only if:
        for all j: s_j * Y_j >= s_j * X_j
        AND there exists j: s_j * Y_j > s_j * X_j.

    A model is *non-dominated* (on the Pareto frontier) when no other valid
    model dominates it. Models with missing (NaN), non-finite (inf), or
    non-positive environmental impact values are never admitted to the frontier.

Quality Premium (comparable single-benchmark, single-length frontier steps):
    For consecutive non-dominated frontier models j-1 -> j sorted by
    increasing quality (q_j > q_{j-1}):
        Quality Premium = (impact_j - impact_{j-1}) / (q_j - q_{j-1})
    measured in impact units per benchmark point. Steps across different
    benchmarks or output lengths are never mixed.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd


def pareto_multi_mask(
    objectives: pd.DataFrame,
    maximize: dict[str, bool],
    *,
    positive_cols: tuple[str, ...] = (),
) -> pd.Series:
    """Boolean Series: True for valid, non-dominated rows across k objectives.

    Parameters
    ----------
    objectives:
        DataFrame indexed by model name with numeric objective columns.
    maximize:
        Mapping of column name -> True to maximise, False to minimise.
    positive_cols:
        Columns whose values must be strictly > 0 (e.g. environmental impacts)
        so missing/zero/negative records cannot claim the frontier.
    """
    if objectives.empty or not maximize:
        return pd.Series(False, index=objectives.index, dtype=bool)

    cols = list(maximize.keys())
    missing_cols = [c for c in cols if c not in objectives.columns]
    if missing_cols:
        raise KeyError(f"Missing objective columns: {missing_cols}")

    work = objectives[cols].apply(pd.to_numeric, errors="coerce")
    arr = work.to_numpy(dtype=float)
    valid = np.isfinite(arr).all(axis=1)

    for pcol in positive_cols:
        if pcol in cols:
            idx = cols.index(pcol)
            valid &= arr[:, idx] > 0.0

    mask = pd.Series(False, index=objectives.index, dtype=bool)
    if not valid.any():
        return mask

    signs = np.array([1.0 if maximize[c] else -1.0 for c in cols], dtype=float)
    signed = arr[valid] * signs
    n = signed.shape[0]

    # Vectorised pairwise dominance check: Y dominates X iff all(Y >= X) & any(Y > X)
    ge = signed[:, None, :] >= signed[None, :, :]
    gt = signed[:, None, :] > signed[None, :, :]
    dominates = ge.all(axis=2) & gt.any(axis=2)
    np.fill_diagonal(dominates, False)
    is_dominated = dominates.any(axis=0)

    valid_idx = objectives.index[valid]
    mask.loc[valid_idx] = ~is_dominated
    return mask


def pareto_mask(quality: pd.Series, impact: pd.Series) -> pd.Series:
    """Boolean Series: True for models on the 2D quality-vs-impact frontier.

    Rows with missing, non-finite, or non-positive impact are never on the
    frontier and are marked False.
    """
    df = pd.DataFrame({"q": quality, "i": impact})
    return pareto_multi_mask(
        df,
        maximize={"q": True, "i": False},
        positive_cols=("i",),
    )


def dominators(model: str, quality: pd.Series, impact: pd.Series) -> list[str]:
    """Models that dominate `model` (empty list if it is on the frontier or invalid)."""
    return [d["dominator"] for d in dominators_detail(model, quality, impact)]


def dominators_detail(
    model: str,
    quality: pd.Series,
    impact: pd.Series,
) -> list[dict]:
    """Detailed list of models dominating `model`, sorted by highest quality."""
    if model not in quality.index or model not in impact.index:
        return []
    q_a = pd.to_numeric(pd.Series([quality.get(model)]), errors="coerce").iloc[0]
    i_a = pd.to_numeric(pd.Series([impact.get(model)]), errors="coerce").iloc[0]
    if not (np.isfinite(q_a) and np.isfinite(i_a) and i_a > 0):
        return []

    q_all = pd.to_numeric(quality, errors="coerce")
    i_all = pd.to_numeric(impact, errors="coerce")

    out: list[dict] = []
    for other in quality.index:
        if other == model:
            continue
        q_b = q_all.get(other)
        i_b = i_all.get(other)
        if not (np.isfinite(q_b) and np.isfinite(i_b) and i_b > 0):
            continue
        if q_b >= q_a and i_b <= i_a and (q_b > q_a or i_b < i_a):
            out.append({
                "dominator": other,
                "dominator_quality": float(q_b),
                "dominator_impact": float(i_b),
                "quality_gain": float(q_b - q_a),
                "impact_saved": float(i_a - i_b),
                "impact_saved_pct": float((i_a - i_b) / i_a),
            })

    return sorted(
        out,
        key=lambda r: (-r["dominator_quality"], r["dominator_impact"], r["dominator"]),
    )


@dataclass
class QualityPremiumResult:
    """Result of Quality Premium calculation along a single-benchmark frontier."""

    benchmark_key: str
    length: str
    metric: str
    impact_unit: str
    frontier: pd.DataFrame
    steps: pd.DataFrame
    median_premium: float
    diminishing_multiplier: float
    assumptions: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


def quality_premium_table(
    df: pd.DataFrame,
    *,
    quality_col: str,
    impact_col: str,
    benchmark_key: str,
    length: str,
    metric: str,
    impact_unit: str,
    min_delta_quality: float = 1e-6,
    diminishing_multiplier: float = 2.0,
) -> QualityPremiumResult:
    """Compute marginal Quality Premium (delta_impact / delta_quality) along
    the non-dominated Pareto frontier for one benchmark and one output length.
    """
    if min_delta_quality <= 0:
        raise ValueError("min_delta_quality must be positive.")
    if diminishing_multiplier <= 1.0:
        raise ValueError("diminishing_multiplier must be > 1.0.")

    assumptions = [
        f"Single comparable benchmark: '{benchmark_key}' (never mixed across tasks).",
        f"Fixed output length category: '{length}'.",
        f"Diminishing-returns threshold: marginal premium >= {diminishing_multiplier:.1f}x median frontier step.",
        f"Minimum quality step denominator: {min_delta_quality:g} points.",
    ]
    warnings: list[str] = []

    if df.empty or quality_col not in df.columns or impact_col not in df.columns:
        return QualityPremiumResult(
            benchmark_key=benchmark_key,
            length=length,
            metric=metric,
            impact_unit=impact_unit,
            frontier=pd.DataFrame(),
            steps=pd.DataFrame(),
            median_premium=float("nan"),
            diminishing_multiplier=diminishing_multiplier,
            assumptions=assumptions,
            warnings=["No valid data rows available for Quality Premium calculation."],
        )

    work = pd.DataFrame({
        "quality": pd.to_numeric(df[quality_col], errors="coerce"),
        "impact": pd.to_numeric(df[impact_col], errors="coerce"),
    }, index=df.index)
    valid = np.isfinite(work["quality"]) & np.isfinite(work["impact"]) & (work["impact"] > 0)
    dropped = int((~valid).sum())
    if dropped > 0:
        warnings.append(
            f"Excluded {dropped} model(s) with missing or non-positive quality/impact values."
        )

    work = work.loc[valid].copy()
    if work.empty:
        return QualityPremiumResult(
            benchmark_key=benchmark_key,
            length=length,
            metric=metric,
            impact_unit=impact_unit,
            frontier=pd.DataFrame(),
            steps=pd.DataFrame(),
            median_premium=float("nan"),
            diminishing_multiplier=diminishing_multiplier,
            assumptions=assumptions,
            warnings=warnings + ["No valid models remain after filtering missing/invalid entries."],
        )

    mask = pareto_mask(work["quality"], work["impact"])
    frontier = work.loc[mask].copy()
    frontier.index = frontier.index.rename(None)
    frontier["model"] = frontier.index.astype(str)
    frontier = frontier.sort_values(
        by=["quality", "impact", "model"],
        ascending=[True, True, True],
        kind="mergesort",
    )

    if len(frontier) < 2:
        warnings.append("Fewer than 2 frontier models; marginal Quality Premium requires >= 2 steps.")
        return QualityPremiumResult(
            benchmark_key=benchmark_key,
            length=length,
            metric=metric,
            impact_unit=impact_unit,
            frontier=frontier,
            steps=pd.DataFrame(),
            median_premium=float("nan"),
            diminishing_multiplier=diminishing_multiplier,
            assumptions=assumptions,
            warnings=warnings,
        )

    base_q = float(frontier["quality"].iloc[0])
    base_i = float(frontier["impact"].iloc[0])
    rows: list[dict] = []

    for idx in range(1, len(frontier)):
        prev_row = frontier.iloc[idx - 1]
        curr_row = frontier.iloc[idx]
        dq = float(curr_row["quality"] - prev_row["quality"])
        di = float(curr_row["impact"] - prev_row["impact"])

        if dq <= min_delta_quality:
            warnings.append(
                f"Skipped step {prev_row['model']} -> {curr_row['model']}: "
                f"delta quality ({dq:.4g}) <= minimum denominator ({min_delta_quality:g})."
            )
            continue

        premium = di / dq
        pct_inc = (di / float(prev_row["impact"])) if prev_row["impact"] > 0 else float("nan")
        cum_dq = float(curr_row["quality"] - base_q)
        cum_premium = ((float(curr_row["impact"]) - base_i) / cum_dq) if cum_dq > min_delta_quality else float("nan")

        rows.append({
            "from_model": str(prev_row["model"]),
            "to_model": str(curr_row["model"]),
            "from_quality": float(prev_row["quality"]),
            "to_quality": float(curr_row["quality"]),
            "from_impact": float(prev_row["impact"]),
            "to_impact": float(curr_row["impact"]),
            "delta_quality": dq,
            "delta_impact": di,
            "impact_increase_pct": pct_inc,
            "quality_premium": premium,
            "cumulative_premium": cum_premium,
        })

    steps = pd.DataFrame(rows)
    if steps.empty:
        return QualityPremiumResult(
            benchmark_key=benchmark_key,
            length=length,
            metric=metric,
            impact_unit=impact_unit,
            frontier=frontier,
            steps=steps,
            median_premium=float("nan"),
            diminishing_multiplier=diminishing_multiplier,
            assumptions=assumptions,
            warnings=warnings,
        )

    median_prem = float(steps["quality_premium"].median())
    if len(steps) == 2:
        ref = float(steps["quality_premium"].iloc[0])
        diminishing = steps["quality_premium"] >= diminishing_multiplier * ref
    else:
        diminishing = steps["quality_premium"] >= diminishing_multiplier * median_prem
    steps["diminishing_returns"] = diminishing

    explanations: list[str] = []
    for _, r in steps.iterrows():
        flag = " [Diminishing returns]" if r["diminishing_returns"] else ""
        explanations.append(
            f"Stepping from {r['from_model']} ({r['from_quality']:.1f}, "
            f"{r['from_impact']:.3g} {impact_unit}) to {r['to_model']} "
            f"({r['to_quality']:.1f}, {r['to_impact']:.3g} {impact_unit}) "
            f"gains +{r['delta_quality']:.1f} pts for +{r['delta_impact']:.3g} "
            f"{impact_unit} ({r['quality_premium']:.3g} {impact_unit}/pt){flag}."
        )
    steps["explanation"] = explanations

    return QualityPremiumResult(
        benchmark_key=benchmark_key,
        length=length,
        metric=metric,
        impact_unit=impact_unit,
        frontier=frontier,
        steps=steps,
        median_premium=median_prem,
        diminishing_multiplier=diminishing_multiplier,
        assumptions=assumptions,
        warnings=warnings,
    )
