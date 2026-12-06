"""
EcoPilot core decision engine.

Two-stage, quality-constrained green routing:

    Stage 1 — Quality & feasibility filtering
        All models
          -> drop models without a valid score on the task's benchmark (never imputed)
          -> drop models below the minimum quality threshold (ratio and/or floor)
          -> drop models with missing or non-positive impact data (never treated as zero)
          -> drop models exceeding the optional latency constraint (TTFT)
          -> drop models exceeding the optional environmental budget (`max_impact`)
        Eligible models

    Stage 2 — Preference-based ranking
        Rank eligible models under configurable priority weights:
          * green (Eco)      : impact 70%, quality 20%, latency 10%
          * balanced         : impact 40%, quality 40%, latency 20%
          * quality (Intel.) : impact 20%, quality 70%, latency 10%
        Quality is a REQUIREMENT enforced in Stage 1, never a currency that
        lets a below-bar model win via lower energy.

Baselines:
    * quality baseline — strongest eligible model on the task benchmark
    * current baseline — user's existing model (optional comparison point)

Every recommendation surfaces explainability, rejected-model reasons,
snapshot-era reliability warnings, and a data-confidence score.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from .data import ENV_METRICS, EcoData
from .tasks import TaskType, task_for

PRIORITY_PROFILES: dict[str, dict] = {
    "green": {
        "label": "Eco / Green — minimise impact (70/20/10)",
        "weights": {"impact": 0.70, "quality": 0.20, "latency": 0.10},
    },
    "balanced": {
        "label": "Balanced — quality and impact (40/40/20)",
        "weights": {"impact": 0.40, "quality": 0.40, "latency": 0.20},
    },
    "quality": {
        "label": "Quality / Intelligence — performance first (20/70/10)",
        "weights": {"impact": 0.20, "quality": 0.70, "latency": 0.10},
    },
}

PROFILE_ALIASES: dict[str, str] = {
    "green": "green",
    "eco": "green",
    "balanced": "balanced",
    "quality": "quality",
    "intelligence": "quality",
}


def resolve_profile(profile: str) -> str:
    """Resolve profile keys and aliases ('eco' -> 'green', 'intelligence' -> 'quality')."""
    key = PROFILE_ALIASES.get(profile.strip().lower())
    if key is None:
        raise ValueError(
            f"Unknown priority profile {profile!r}. "
            f"Expected one of: {', '.join(sorted(PROFILE_ALIASES))}."
        )
    return key


def _normalise_weights(weights: dict[str, float]) -> dict[str, float]:
    keys = ("impact", "quality", "latency")
    vals = {k: float(weights.get(k, 0.0)) for k in keys}
    if any(v < 0 for v in vals.values()):
        raise ValueError("Profile weights must be non-negative.")
    total = sum(vals.values())
    if total <= 0:
        raise ValueError("Profile weights must sum to a positive value.")
    return {k: v / total for k, v in vals.items()}


# --------------------------------------------------------------------------
# Result containers
# --------------------------------------------------------------------------


@dataclass
class Candidate:
    model: str
    quality: float                    # task benchmark score
    benchmark_used: str
    impact_mean: float                # chosen metric, per query
    impact_std: float
    energy_wh: float
    carbon_gco2e: float
    water_ml: float
    ttft_s: float
    snapshot: str
    company: str
    size: str
    host: str
    eligible: bool
    rejection_reasons: list[str] = field(default_factory=list)
    score: float = 0.0                # stage-2 preference score (higher=better)
    hardware: str = ""
    tps_median: float = float("nan")
    carbon_std: float = float("nan")
    energy_std: float = float("nan")
    water_std: float = float("nan")


@dataclass
class Recommendation:
    task_key: str
    length: str
    metric: str
    profile: str
    threshold_ratio: float
    candidates: list[Candidate]
    benchmark_key: str = ""
    max_ttft_s: float | None = None
    min_quality: float | None = None
    max_impact: float | None = None
    era_warnings: list[str] = field(default_factory=list)
    weights_used: dict[str, float] = field(default_factory=dict)

    @property
    def task_label(self) -> str:
        return task_for(self.task_key).label

    @property
    def eligible(self) -> list[Candidate]:
        return [c for c in self.candidates if c.eligible]

    @property
    def rejected(self) -> list[Candidate]:
        return [c for c in self.candidates if not c.eligible]

    @property
    def ranked(self) -> list[Candidate]:
        return sorted(self.eligible, key=lambda c: c.score, reverse=True)

    @property
    def best(self) -> Candidate | None:
        return self.ranked[0] if self.ranked else None

    @property
    def quality_baseline(self) -> Candidate | None:
        """Highest task-quality eligible model."""
        elig = self.eligible
        return max(elig, key=lambda c: c.quality) if elig else None

    def by_model(self, name: str) -> Candidate | None:
        for c in self.candidates:
            if c.model == name:
                return c
        return None


# --------------------------------------------------------------------------
# Engine
# --------------------------------------------------------------------------


class DecisionEngine:
    def __init__(self, data: EcoData):
        self.data = data

    # -- public API ---------------------------------------------------------

    def recommend(
        self,
        task_key: str,
        *,
        length: str = "Medium",
        metric: str = "carbon",
        profile: str = "green",
        threshold_ratio: float = 0.9,
        max_ttft_s: float | None = None,
        min_quality: float | None = None,
        max_impact: float | None = None,
        custom_weights: dict[str, float] | None = None,
    ) -> Recommendation:
        if metric not in ENV_METRICS:
            raise ValueError(f"Unknown environmental metric {metric!r}.")
        if not (0.0 < threshold_ratio <= 1.0):
            raise ValueError("threshold_ratio must be in (0, 1].")
        if max_ttft_s is not None and max_ttft_s <= 0:
            raise ValueError("max_ttft_s must be positive when provided.")
        if min_quality is not None and min_quality < 0:
            raise ValueError("min_quality must be non-negative when provided.")
        if max_impact is not None and max_impact <= 0:
            raise ValueError("max_impact environmental budget must be positive when provided.")

        resolved_profile = resolve_profile(profile)
        weights = (
            _normalise_weights(custom_weights)
            if custom_weights is not None
            else PRIORITY_PROFILES[resolved_profile]["weights"]
        )

        task = task_for(task_key)
        view = self.data.model_view(length)
        bench = self.data.benchmark_scores(length)
        qkey, m_label, m_unit = ENV_METRICS[metric]
        unit_short = m_unit.split()[0]
        mean_col = f"{qkey}__combined__mean"
        std_col = f"{qkey}__combined__std"

        bench_key = self._select_benchmark(task, bench)

        candidates: list[Candidate] = []
        for model in view.index:
            row = view.loc[model]
            quality, used = self._quality_on(bench_key, model, bench)
            impact_mean = float(row.get(mean_col, np.nan))
            impact_std = float(row.get(std_col, np.nan))
            ttft = float(row.get("ttft", np.nan))
            snap_val = row.get("snapshot_date", pd.NaT)
            snap_str = str(snap_val.date()) if pd.notna(snap_val) else ""
            cand = Candidate(
                model=model,
                quality=quality,
                benchmark_used=used,
                impact_mean=impact_mean,
                impact_std=impact_std,
                energy_wh=float(row.get("energy_wh__combined__mean", np.nan)),
                carbon_gco2e=float(row.get("carbon_gco2e__combined__mean", np.nan)),
                water_ml=float(row.get("water_total_ml__combined__mean", np.nan)),
                ttft_s=ttft,
                snapshot=snap_str,
                company=str(row.get("company", "")),
                size=str(row.get("size", "")),
                host=str(row.get("host", "")),
                eligible=True,
                hardware=str(row.get("hardware", "")),
                tps_median=float(row.get("tps_median", np.nan)),
                carbon_std=float(row.get("carbon_gco2e__combined__std", np.nan)),
                energy_std=float(row.get("energy_wh__combined__std", np.nan)),
                water_std=float(row.get("water_total_ml__combined__std", np.nan)),
            )
            candidates.append(cand)

        # ---- Stage 1: quality, data-integrity, and feasibility filtering ---
        best_quality = max(
            (c.quality for c in candidates if not np.isnan(c.quality)),
            default=np.nan,
        )
        for c in candidates:
            if np.isnan(c.quality):
                c.eligible = False
                c.rejection_reasons.append(
                    f"no {bench_key} score published — quality cannot be "
                    "established for this task (never imputed)")
                continue
            if not np.isnan(best_quality) and c.quality < threshold_ratio * best_quality:
                c.eligible = False
                c.rejection_reasons.append(
                    f"quality {c.quality:.1f} < threshold "
                    f"{threshold_ratio * best_quality:.1f} "
                    f"({threshold_ratio:.0%} of best {best_quality:.1f})")
                continue
            if min_quality is not None and c.quality < min_quality:
                c.eligible = False
                c.rejection_reasons.append(
                    f"quality {c.quality:.1f} below absolute floor {min_quality:.1f}")
                continue
            if np.isnan(c.impact_mean) or c.impact_mean <= 0:
                c.eligible = False
                c.rejection_reasons.append(
                    f"missing or non-positive {m_label.lower()} data (never treated as zero)")
                continue
            if max_impact is not None and c.impact_mean > max_impact:
                c.eligible = False
                c.rejection_reasons.append(
                    f"{m_label.lower()} {c.impact_mean:.3g} {unit_short} > "
                    f"{max_impact:.3g} {unit_short} environmental budget")
                continue
            if max_ttft_s is not None and not np.isnan(c.ttft_s) and c.ttft_s > max_ttft_s:
                c.eligible = False
                c.rejection_reasons.append(
                    f"time to first token {c.ttft_s:.1f}s > {max_ttft_s:.1f}s limit")

        # ---- Stage 2: preference-based ranking -----------------------------
        ranked = self._rank(candidates, weights)
        era_warnings = self._snapshot_era_warnings(bench_key or "", ranked)
        return Recommendation(
            task_key=task_key,
            length=length,
            metric=metric,
            profile=resolved_profile,
            threshold_ratio=threshold_ratio,
            candidates=ranked,
            benchmark_key=bench_key or "",
            max_ttft_s=max_ttft_s,
            min_quality=min_quality,
            max_impact=max_impact,
            era_warnings=era_warnings,
            weights_used=dict(weights),
        )

    def _rank(self, candidates: list[Candidate],
              weights: dict[str, float]) -> list[Candidate]:
        elig = [c for c in candidates if c.eligible]
        if not elig:
            return candidates

        def norm(values: list[float], higher_better: bool) -> list[float]:
            arr = np.array(values, dtype=float)
            if len(arr) == 0 or np.allclose(arr, arr[0]):
                return [1.0] * len(arr)
            lo, hi = arr.min(), arr.max()
            z = (arr - lo) / (hi - lo)
            return list(z if higher_better else 1 - z)

        def norm_impact(values: list[float]) -> list[float]:
            """Log-scaled min-max, inverted (lower impact -> higher score)."""
            arr = np.array(values, dtype=float)
            if len(arr) == 0 or np.allclose(arr, arr[0]):
                return [1.0] * len(arr)
            x = np.log(arr) if (arr > 0).all() else arr
            lo, hi = x.min(), x.max()
            return list(1 - (x - lo) / (hi - lo))

        imp = norm_impact([c.impact_mean for c in elig])
        qual = norm([c.quality for c in elig], higher_better=True)
        lat = norm(
            [min(c.ttft_s, 30.0) if not np.isnan(c.ttft_s) else 30.0 for c in elig],
            higher_better=False,
        )
        for c, i, q, l in zip(elig, imp, qual, lat):
            c.score = (
                weights["impact"] * i
                + weights["quality"] * q
                + weights["latency"] * l
            )
        return candidates

    def _snapshot_era_warnings(
        self, bench_key: str, candidates: list[Candidate]
    ) -> list[str]:
        """Flag cross-era benchmark methodology shifts or wide snapshot-age gaps."""
        warnings: list[str] = []
        scored = [c for c in candidates if not np.isnan(c.quality) and c.snapshot]
        if not scored:
            return warnings

        snaps = pd.to_datetime([c.snapshot for c in scored], errors="coerce").dropna()
        if len(snaps) >= 2:
            span_days = int((snaps.max() - snaps.min()).days)
            if span_days > 90:
                warnings.append(
                    f"Scored models come from latest snapshots spanning {span_days} days "
                    f"({snaps.min().date()} to {snaps.max().date()})."
                )

            shifts = self.data.era_shifts.get(bench_key, [])
            for sh in shifts:
                sh_dt = pd.to_datetime(sh["date"])
                if snaps.min() < sh_dt <= snaps.max():
                    warnings.append(
                        f"Snapshot-era caveat: '{bench_key}' shows a methodology shift "
                        f"on {sh['date']} ({sh['models_shifted']} models, median Δ "
                        f"{sh['median_delta']:+.1f}); cross-era scores may not be "
                        "directly comparable."
                    )
        return warnings

    # -- helpers -------------------------------------------------------------

    @staticmethod
    def _select_benchmark(task: TaskType, bench: pd.DataFrame) -> str | None:
        """Pick the single benchmark that measures this task.

        Priority order wins when coverage is usable (>=50% of models);
        otherwise the best-covered benchmark of the task is used.
        """
        scored = [(b, bench[b].notna().mean()) for b in task.benchmarks
                  if b in bench.columns]
        if not scored:
            return None
        for b, cov in scored:
            if cov >= 0.5:
                return b
        return max(scored, key=lambda t: t[1])[0]

    @staticmethod
    def _quality_on(bench_key: str | None, model: str,
                    bench: pd.DataFrame) -> tuple[float, str]:
        """The model's score on the task's benchmark (NaN if unpublished)."""
        if bench_key is None or bench_key not in bench.columns:
            return float("nan"), ""
        if model not in bench.index:
            return float("nan"), ""
        val = bench.at[model, bench_key]
        if pd.isna(val):
            return float("nan"), ""
        return float(val), bench_key

    # -- comparisons ---------------------------------------------------------

    @staticmethod
    def savings(rec_model: Candidate, baseline: Candidate | None,
                metric: str = "carbon") -> float:
        """Relative saving of rec_model vs baseline for a metric; NaN if unknown."""
        if baseline is None:
            return float("nan")
        vals = {"carbon": (rec_model.carbon_gco2e, baseline.carbon_gco2e),
                "energy": (rec_model.energy_wh, baseline.energy_wh),
                "water": (rec_model.water_ml, baseline.water_ml)}
        a, b = vals[metric]
        if any(np.isnan(v) for v in (a, b)) or b == 0:
            return float("nan")
        return (b - a) / b

    @staticmethod
    def quality_retained(rec_model: Candidate,
                         baseline: Candidate | None) -> float:
        if baseline is None or np.isnan(baseline.quality) or baseline.quality == 0:
            return float("nan")
        return rec_model.quality / baseline.quality


# --------------------------------------------------------------------------
# Data confidence
# --------------------------------------------------------------------------


def confidence(candidate: Candidate, rec: Recommendation, data: EcoData) -> dict:
    """How trustworthy is this recommendation?

    Combines:
      * data coverage  — are all required metrics present for the model?
      * uncertainty    — the Std reported in the dataset for the chosen metric
      * recency        — how old is the model's snapshot vs the file's latest
    Returns components + a High/Medium/Low badge with the reasons.
    """
    required = [candidate.quality, candidate.impact_mean, candidate.carbon_gco2e,
                candidate.energy_wh, candidate.water_ml, candidate.ttft_s]
    coverage = sum(1 for v in required if not np.isnan(v)) / len(required)

    rel_std = float("nan")
    if (not np.isnan(candidate.impact_std) and candidate.impact_mean
            and not np.isnan(candidate.impact_mean)):
        rel_std = candidate.impact_std / abs(candidate.impact_mean)

    latest = data._df["snapshot_date"].max()
    snap = pd.to_datetime(candidate.snapshot, errors="coerce")
    age_days = float("nan")
    if snap is not pd.NaT and pd.notna(snap):
        age_days = float((latest - snap).days)

    unc_component = 1.0
    if not np.isnan(rel_std):
        unc_component = max(0.0, 1.0 - rel_std / 0.5)     # 0 std -> 1; 50% -> 0
    rec_component = 1.0
    if not np.isnan(age_days):
        rec_component = max(0.0, 1.0 - age_days / 120.0)  # 0 days -> 1; 120d -> 0

    composite = 0.5 * coverage + 0.3 * unc_component + 0.2 * rec_component
    if composite >= 0.8:
        badge = "High"
    elif composite >= 0.55:
        badge = "Medium"
    else:
        badge = "Low"

    reasons = []
    if coverage < 1.0:
        missing = []
        if np.isnan(candidate.ttft_s):
            missing.append("latency")
        for name, val in (("carbon", candidate.carbon_gco2e),
                          ("energy", candidate.energy_wh),
                          ("water", candidate.water_ml)):
            if np.isnan(val):
                missing.append(name)
        if missing:
            reasons.append(f"missing: {', '.join(missing)}")
    if not np.isnan(rel_std) and rel_std > 0.3:
        reasons.append(f"reported variation ±{rel_std:.0%}")
    if not np.isnan(age_days) and age_days > 60:
        reasons.append(f"snapshot {int(age_days)} days older than file latest")
    for w in rec.era_warnings:
        if "methodology shift" in w:
            reasons.append(w)

    return {
        "badge": badge,
        "composite": composite,
        "coverage": coverage,
        "rel_std": rel_std,
        "age_days": age_days,
        "reasons": reasons,
        "benchmark_used": candidate.benchmark_used,
        "snapshot": candidate.snapshot,
    }


# --------------------------------------------------------------------------
# Explainability
# --------------------------------------------------------------------------


def explain(candidate: Candidate, rec: Recommendation) -> list[str]:
    """Why this model? Human-readable justification for the recommendation."""
    task = task_for(rec.task_key)
    qb = rec.quality_baseline
    metric_label = ENV_METRICS[rec.metric][1].lower()
    unit_short = ENV_METRICS[rec.metric][2].split()[0]
    lines = []

    if qb is not None:
        lines.append(
            f"Meets your quality bar: {candidate.quality:.1f} on "
            f"{rec.benchmark_key} (your threshold: "
            f"{rec.threshold_ratio:.0%} of the best available score, "
            f"{qb.quality:.1f}).")
        ret = DecisionEngine.quality_retained(candidate, qb)
        if not np.isnan(ret):
            lines.append(f"Retains {ret:.0%} of the best eligible quality "
                         f"for {task.label.lower()}.")
    if not np.isnan(candidate.impact_mean):
        lines.append(
            f"Top-ranked under '{rec.profile}' weights for {metric_label}: "
            f"{candidate.impact_mean:.3g} {unit_short} per query (Combined scenario).")
    if rec.max_impact is not None:
        lines.append(
            f"Within environmental budget: {candidate.impact_mean:.3g} <= "
            f"{rec.max_impact:.3g} {unit_short} per query.")
    if not np.isnan(candidate.ttft_s):
        lines.append(f"Time to first token ≈ {candidate.ttft_s:.1f}s "
                     f"at {rec.length.lower()} output length.")
    lines.append(f"Data from the model's latest snapshot ({candidate.snapshot}); "
                 "measurement status: modelled estimate.")

    if qb is not None and qb.model != candidate.model:
        sv = DecisionEngine.savings(candidate, qb, rec.metric)
        if not np.isnan(sv) and sv > 0:
            lines.append(
                f"Saves ≈ {sv:.0%} {metric_label} per query versus "
                f"{qb.model}, the strongest eligible model.")
        elif not np.isnan(sv):
            lines.append(
                f"Costs ≈ {abs(sv):.0%} more {metric_label} per query than "
                f"{qb.model} — justified by the priority profile you chose.")

    lines.extend(rec.era_warnings)
    return lines


def alternatives(rec: Recommendation, top: int = 3) -> list[Candidate]:
    return rec.ranked[1:top + 1]
