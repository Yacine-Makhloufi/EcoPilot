"""
EcoSimulator — organisational-scale workload what-if engine.

Projects daily, monthly, and annual environmental impacts (carbon, energy,
water) and uncertainty bounds for a multi-task AI workload under:
    * Current deployment  — 100% of queries routed to a user-chosen model
    * Conservative routing — green routing with a high quality bar (default 95%)
    * Aggressive routing   — green routing with a lower quality bar (default 85%)

Scientific integrity rules:
    1. Per-query impact means and standard deviations come from each model's
       latest snapshot at each task's output length (Combined scenario = 50% Min
       + 50% Max). Grid carbon intensity (CIF) is already included in the
       dataset's carbon columns — EcoSimulator never multiplies by CIF again.
    2. Missing or non-positive impact data is never imputed or silently treated
       as zero. Scenario metrics record explicit workload coverage (0.0–1.0);
       zero-coverage metrics return NaN and partial coverage emits a warning.
    3. Uncertainty aggregation: empirical checks on the dataset show per-query
       `Std Combined` tracks systematic hardware/utilization/rate estimation
       uncertainty (~21–26% median relative std, r=0.74–0.85 across lengths for
       the same model), NOT i.i.d. per-request noise that shrinks as 1/sqrt(N).
       Therefore, EcoSimulator aggregates queries sharing the SAME model
       linearly (partition-invariant within a model), then combines distinct
       models in quadrature:
           sigma_quad = sqrt( sum_{m} ( sum_{k in m} n_k * sigma_k )^2 ).
       We also compute `annual_carbon_std_systematic_kg` = sum_k (n_k * sigma_k)
       as the conservative fully-correlated upper bound.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from .data import EcoData, ENV_METRICS, LENGTH_ORDER, LENGTH_TOKENS
from .engine import DecisionEngine
from .tasks import task_for

# Indicative equivalence factors for annual carbon (documented in UI & report).
EQUIV_FACTORS = {
    "gasoline_car_t": 4.6,        # tCO2e per car per year
    "atlantic_flight_t": 1.0,     # tCO2e per one-way transatlantic flight
    "household_energy_mwh": 10.5, # MWh electricity per household per year
}

EXPLICIT_FORMULAS = [
    "Daily queries = requests_per_day (or volume_per_month / operating_days_per_month).",
    "Monthly queries = daily_queries × operating_days_per_month.",
    "Annual queries = monthly_queries × 12.",
    "Per-task impact (horizon H) = (queries_H × task_share) × per_query_combined_mean.",
    "Scenario total impact = sum over valid covered task lines of per-task impact (NaN if 0% coverage).",
    "Uncertainty (model-grouped quadrature) = sqrt( sum_m ( sum_{k in m} n_k × per_query_std )^2 ).",
    "Uncertainty upper bound (fully systematic) = sum_k (n_k × per_query_std).",
    "Cross-model dependence caveat: shared host/hardware constants induce positive cross-model correlation (quadrature is lower bound; systematic is upper bound).",
    "No double counting: carbon_gco2e__combined__mean already incorporates host CIF.",
]


@dataclass
class TaskLine:
    task_key: str
    share: float            # fraction of the workload, 0-1
    length: str             # output length category


@dataclass
class ScenarioResult:
    name: str
    quality_bar: float | None        # threshold ratio used (None = n/a)
    allocation: dict[str, str] = field(default_factory=dict)

    # Query volumes across horizons
    daily_queries: float = 0.0
    monthly_queries: float = 0.0
    annual_queries: float = 0.0
    operating_days_per_month: float = 22.0

    # Carbon (kg CO2e)
    daily_carbon_kg: float = 0.0
    monthly_carbon_kg: float = 0.0
    annual_carbon_kg: float = 0.0
    daily_carbon_std_kg: float = 0.0
    monthly_carbon_std_kg: float = 0.0
    annual_carbon_std_kg: float = 0.0
    annual_carbon_std_systematic_kg: float = 0.0

    # Energy (kWh)
    daily_energy_kwh: float = 0.0
    monthly_energy_kwh: float = 0.0
    annual_energy_kwh: float = 0.0
    daily_energy_std_kwh: float = 0.0
    monthly_energy_std_kwh: float = 0.0
    annual_energy_std_kwh: float = 0.0
    annual_energy_std_systematic_kwh: float = 0.0

    # Water (L)
    daily_water_l: float = 0.0
    monthly_water_l: float = 0.0
    annual_water_l: float = 0.0
    daily_water_std_l: float = 0.0
    monthly_water_std_l: float = 0.0
    annual_water_std_l: float = 0.0
    annual_water_std_systematic_l: float = 0.0

    # Workload share (0..1) backed by valid positive dataset values
    carbon_coverage: float = 0.0
    energy_coverage: float = 0.0
    water_coverage: float = 0.0
    covered_lines: dict[str, set[tuple[str, str]]] = field(default_factory=dict, repr=False)

    # Audit & explainability metadata
    line_allocations: list[str] = field(default_factory=list)
    allocation_benchmarks: dict[str, str] = field(default_factory=dict)
    allocation_qualities: dict[str, float] = field(default_factory=dict)
    trace: pd.DataFrame | None = None
    warnings: list[str] = field(default_factory=list)
    formulas: list[str] = field(default_factory=lambda: list(EXPLICIT_FORMULAS))
    assumptions: list[str] = field(default_factory=list)


def _resolve_volumes(
    *,
    volume_per_month: int | float | None,
    requests_per_day: float | None,
    operating_days_per_month: float,
) -> tuple[float, float, float, float]:
    """Validate horizon cadence and return (daily, monthly, annual, days_per_month)."""
    days = float(operating_days_per_month)
    if not np.isfinite(days) or not (0.0 < days <= 31.0):
        raise ValueError("operating_days_per_month must be finite and in (0, 31].")

    if requests_per_day is not None:
        daily = float(requests_per_day)
        if not np.isfinite(daily) or daily <= 0.0:
            raise ValueError("requests_per_day must be finite and positive.")
        monthly = daily * days
        annual = monthly * 12.0
        if not (np.isfinite(monthly) and np.isfinite(annual)):
            raise ValueError("Projected query volume exceeds finite floating-point range.")
        return daily, monthly, annual, days

    if volume_per_month is not None:
        monthly = float(volume_per_month)
        if not np.isfinite(monthly) or monthly <= 0.0:
            raise ValueError("volume_per_month must be finite and positive.")
        daily = monthly / days
        annual = monthly * 12.0
        if not (np.isfinite(daily) and np.isfinite(annual)):
            raise ValueError("Projected query volume exceeds finite floating-point range.")
        return daily, monthly, annual, days

    raise ValueError("Either requests_per_day or volume_per_month must be provided.")


def _normalise_lines(lines: list[TaskLine]) -> tuple[list[TaskLine], list[str]]:
    """Validate and normalize non-negative task workload shares to sum to 1.0."""
    if not lines:
        raise ValueError("At least one TaskLine is required.")

    cleaned: list[TaskLine] = []
    for line in lines:
        if line.length not in LENGTH_ORDER:
            raise ValueError(
                f"Unknown output length {line.length!r}; expected one of {LENGTH_ORDER}."
            )
        share = float(line.share)
        if not np.isfinite(share) or share < 0.0:
            raise ValueError(f"Task share must be finite and non-negative, got {line.share}.")
        if share > 0.0:
            cleaned.append(TaskLine(task_key=line.task_key, share=share, length=line.length))

    if not cleaned:
        raise ValueError("At least one TaskLine must have positive share.")

    total = sum(line.share for line in cleaned)
    notes: list[str] = []
    if abs(total - 1.0) > 1e-6:
        notes.append(
            f"Workload task shares summed to {total:.2%}; automatically normalised to 100%."
        )
        cleaned = [
            TaskLine(task_key=l.task_key, share=l.share / total, length=l.length)
            for l in cleaned
        ]
    return cleaned, notes


def _allocation_keys(lines: list[TaskLine]) -> list[str]:
    """Generate collision-free keys for `ScenarioResult.allocation`.

    Unique `task_key` values keep plain `line.task_key` for backward compatibility;
    repeated `task_key` entries receive length-disambiguated keys (`task:length`
    or `task:length#idx`) so no allocation is silently overwritten.
    """
    task_counts = Counter(l.task_key for l in lines)
    pair_counts = Counter((l.task_key, l.length) for l in lines)
    pair_seen: Counter[tuple[str, str]] = Counter()
    keys: list[str] = []
    for l in lines:
        if task_counts[l.task_key] == 1:
            keys.append(l.task_key)
        elif pair_counts[(l.task_key, l.length)] == 1:
            keys.append(f"{l.task_key} ({l.length})")
        else:
            pair_seen[(l.task_key, l.length)] += 1
            keys.append(f"{l.task_key} ({l.length}) #{pair_seen[(l.task_key, l.length)]}")
    return keys


def _allocations_for_threshold(
    engine: DecisionEngine,
    lines: list[TaskLine],
    metric: str,
    threshold: float,
    result: ScenarioResult,
    *,
    profile: str = "green",
    max_ttft_s: float | None = None,
    max_impact: float | None = None,
) -> None:
    seen_era: set[str] = set()
    alloc_keys = _allocation_keys(lines)
    result.line_allocations = []
    for akey, line in zip(alloc_keys, lines):
        rec = engine.recommend(
            line.task_key,
            length=line.length,
            metric=metric,
            profile=profile,
            threshold_ratio=threshold,
            max_ttft_s=max_ttft_s,
            max_impact=max_impact,
        )
        if rec.benchmark_key:
            result.allocation_benchmarks[akey] = rec.benchmark_key
        for w in rec.era_warnings:
            if w not in seen_era:
                seen_era.add(w)
                result.warnings.append(w)

        best = rec.best
        if best is not None:
            result.allocation[akey] = best.model
            result.allocation_qualities[akey] = best.quality
            result.line_allocations.append(best.model)
        else:
            qb = rec.quality_baseline
            if qb is not None:
                result.allocation[akey] = qb.model
                result.allocation_qualities[akey] = qb.quality
                result.line_allocations.append(qb.model)
                result.warnings.append(
                    f"{task_for(line.task_key).label} ({line.length}): no eligible model at "
                    f"{threshold:.0%} quality with current constraints — fell back "
                    f"to strongest available model ({qb.model})."
                )
            else:
                result.allocation[akey] = ""
                result.allocation_qualities[akey] = float("nan")
                result.line_allocations.append("")
                result.warnings.append(
                    f"{task_for(line.task_key).label} ({line.length}): no eligible model under "
                    "current constraints — task excluded from projection."
                )


def _aggregate_uncertainty(model_terms: dict[str, float]) -> tuple[float, float]:
    """Return (model_grouped_quadrature_std, fully_systematic_std)."""
    if not model_terms:
        return float("nan"), float("nan")
    quad = float(np.sqrt(sum(val ** 2 for val in model_terms.values())))
    sys_bound = float(sum(model_terms.values()))
    return quad, sys_bound


def simulate(
    data: EcoData,
    engine: DecisionEngine,
    *,
    volume_per_month: int | None = None,
    requests_per_day: float | None = None,
    operating_days_per_month: float = 22.0,
    lines: list[TaskLine],
    current_model: str,
    metric: str = "carbon",
    conservative: float = 0.95,
    aggressive: float = 0.85,
    profile: str = "green",
    max_ttft_s: float | None = None,
    max_impact: float | None = None,
) -> list[ScenarioResult]:
    """Run current / conservative / aggressive workload simulations.

    Supports either `requests_per_day` (recommended) or legacy
    `volume_per_month` for backward compatibility.
    """
    if metric not in ENV_METRICS:
        raise ValueError(f"Unknown environmental metric {metric!r}.")
    if not (0.0 < conservative <= 1.0):
        raise ValueError("conservative quality threshold must be in (0, 1].")
    if not (0.0 < aggressive <= 1.0):
        raise ValueError("aggressive quality threshold must be in (0, 1].")

    daily_q, monthly_q, annual_q, days_per_mo = _resolve_volumes(
        volume_per_month=volume_per_month,
        requests_per_day=requests_per_day,
        operating_days_per_month=operating_days_per_month,
    )
    norm_lines, norm_notes = _normalise_lines(lines)

    assumptions = [
        f"Workload cadence: {daily_q:,.0f} requests/day × {days_per_mo:g} days/month "
        f"= {monthly_q:,.0f}/month ({annual_q:,.0f}/year).",
        f"Routing preference profile: '{profile}', optimising on '{metric}' "
        "(per-query Combined scenario = 50% Min + 50% Max).",
        "Extrapolations assume stable workload mix and constant latest-snapshot "
        "per-query estimates; real-world load factors and grid mixes vary over time.",
        "Within-model estimation uncertainty scales linearly across requests to that model "
        "(systematic parameter uncertainty) and combines across distinct models in quadrature; "
        "because dataset host/hardware constants create positive cross-model correlation, "
        "quadrature acts as a lower bound and linear systematic sum as the upper bound.",
    ]
    if max_ttft_s is not None:
        assumptions.append(f"Latency ceiling enforced on routed models: TTFT <= {max_ttft_s:.1f} s.")
    if max_impact is not None:
        unit_short = ENV_METRICS[metric][2].split()[0]
        assumptions.append(f"Per-query budget cap enforced on routed models: <= {max_impact:.3g} {unit_short}.")

    alloc_keys = _allocation_keys(norm_lines)
    scenarios = [
        ScenarioResult(
            name="Current deployment",
            quality_bar=None,
            allocation={k: current_model for k in alloc_keys},
            line_allocations=[current_model for _ in norm_lines],
            daily_queries=daily_q,
            monthly_queries=monthly_q,
            annual_queries=annual_q,
            operating_days_per_month=days_per_mo,
            assumptions=list(assumptions),
            warnings=list(norm_notes),
        ),
        ScenarioResult(
            name="Conservative optimisation",
            quality_bar=conservative,
            daily_queries=daily_q,
            monthly_queries=monthly_q,
            annual_queries=annual_q,
            operating_days_per_month=days_per_mo,
            assumptions=list(assumptions),
            warnings=list(norm_notes),
        ),
        ScenarioResult(
            name="Aggressive optimisation",
            quality_bar=aggressive,
            daily_queries=daily_q,
            monthly_queries=monthly_q,
            annual_queries=annual_q,
            operating_days_per_month=days_per_mo,
            assumptions=list(assumptions),
            warnings=list(norm_notes),
        ),
    ]

    out: list[ScenarioResult] = []
    for sc in scenarios:
        if sc.quality_bar is not None:
            _allocations_for_threshold(
                engine,
                norm_lines,
                metric,
                sc.quality_bar,
                sc,
                profile=profile,
                max_ttft_s=max_ttft_s,
                max_impact=max_impact,
            )
        _project(data, sc, norm_lines)
        out.append(sc)
    return out


def _fmt_query_count(n: float) -> int | float:
    """Format positive sub-integer query counts with decimals instead of rounding to 0."""
    if not np.isfinite(n) or n <= 0.0:
        return 0
    if n < 10.0 and not float(n).is_integer():
        return round(float(n), 2)
    return int(round(n))


def _project(data: EcoData, sc: ScenarioResult, lines: list[TaskLine]) -> None:
    annual_queries = sc.annual_queries
    monthly_queries = sc.monthly_queries
    daily_queries = sc.daily_queries

    rows: list[dict] = []
    raw_ann = {"carbon_kg": 0.0, "energy_kwh": 0.0, "water_l": 0.0}
    cov = {"carbon": 0.0, "energy": 0.0, "water": 0.0}
    std_cov = {"carbon": 0.0, "energy": 0.0, "water": 0.0}
    covered_sets: dict[str, set[tuple[str, str]]] = {"carbon": set(), "energy": set(), "water": set()}
    model_std_ann: dict[str, dict[str, float]] = {"carbon": {}, "energy": {}, "water": {}}
    alloc_keys = _allocation_keys(lines)

    for idx, (akey, line) in enumerate(zip(alloc_keys, lines)):
        if idx < len(sc.line_allocations):
            model = sc.line_allocations[idx]
        else:
            model = sc.allocation.get(akey, sc.allocation.get(line.task_key, ""))
        share = line.share
        if not model or share <= 0:
            continue

        c_mean, c_std = data.impact_for(model, line.length, "carbon")
        e_mean, e_std = data.impact_for(model, line.length, "energy")
        w_mean, w_std = data.impact_for(model, line.length, "water")

        c_ok = bool(np.isfinite(c_mean) and c_mean > 0)
        e_ok = bool(np.isfinite(e_mean) and e_mean > 0)
        w_ok = bool(np.isfinite(w_mean) and w_mean > 0)

        n_day = daily_queries * share
        n_mo = monthly_queries * share
        n_ann = annual_queries * share

        ann_c_kg = (c_mean * n_ann / 1000.0) if c_ok else float("nan")
        ann_e_kwh = (e_mean * n_ann / 1000.0) if e_ok else float("nan")
        ann_w_l = (w_mean * n_ann / 1000.0) if w_ok else float("nan")
        if (c_ok and not np.isfinite(ann_c_kg)) or (e_ok and not np.isfinite(ann_e_kwh)) or (w_ok and not np.isfinite(ann_w_l)):
            raise ValueError("Projected annual impact exceeds finite floating-point range.")

        if c_ok:
            raw_ann["carbon_kg"] += ann_c_kg
            cov["carbon"] += share
            covered_sets["carbon"].add((line.task_key, line.length))
        if e_ok:
            raw_ann["energy_kwh"] += ann_e_kwh
            cov["energy"] += share
            covered_sets["energy"].add((line.task_key, line.length))
        if w_ok:
            raw_ann["water_l"] += ann_w_l
            cov["water"] += share
            covered_sets["water"].add((line.task_key, line.length))

        # Track per-model uncertainty sums linearly within model
        for mkey, ok, s_val in (
            ("carbon", c_ok, c_std),
            ("energy", e_ok, e_std),
            ("water", w_ok, w_std),
        ):
            if ok and np.isfinite(s_val) and s_val >= 0:
                std_cov[mkey] += share
                model_std_ann[mkey][model] = (
                    model_std_ann[mkey].get(model, 0.0) + (float(s_val) * n_ann / 1000.0)
                )

        missing_names = [
            name for name, ok in (("carbon", c_ok), ("energy", e_ok), ("water", w_ok)) if not ok
        ]
        if missing_names:
            sc.warnings.append(
                f"{model} ({line.length}): missing or non-positive "
                f"{', '.join(missing_names)} data — excluded from those totals "
                "(never treated as zero)."
            )

        day_c_kg = c_mean * n_day / 1000.0 if c_ok else float("nan")
        mo_c_kg = c_mean * n_mo / 1000.0 if c_ok else float("nan")
        rows.append({
            "task": task_for(line.task_key).label,
            "share": f"{share:.0%}",
            "output length": f"{line.length} ({LENGTH_TOKENS.get(line.length, '?')} tok)",
            "model": model,
            "queries / day": _fmt_query_count(n_day),
            "queries / month": _fmt_query_count(n_mo),
            "queries / year": _fmt_query_count(n_ann),
            "carbon / query (g)": None if not c_ok else round(c_mean, 4),
            "energy / query (Wh)": None if not e_ok else round(e_mean, 4),
            "water / query (mL)": None if not w_ok else round(w_mean, 3),
            "daily carbon (kg)": None if not c_ok else round(day_c_kg, 4),
            "monthly carbon (kg)": None if not c_ok else round(mo_c_kg, 4 if mo_c_kg < 1.0 else 2),
            "annual carbon (kg)": None if not c_ok else round(ann_c_kg, 4 if ann_c_kg < 1.0 else 2),
            "annual energy (kWh)": None if not e_ok else round(ann_e_kwh, 4 if ann_e_kwh < 1.0 else 2),
            "annual water (L)": None if not w_ok else round(ann_w_l, 4 if ann_w_l < 1.0 else 2),
        })

    sc.trace = pd.DataFrame(rows)
    sc.carbon_coverage = float(cov["carbon"])
    sc.energy_coverage = float(cov["energy"])
    sc.water_coverage = float(cov["water"])
    sc.covered_lines = covered_sets

    horizon_to_day = 1.0 / (12.0 * sc.operating_days_per_month)
    horizon_to_mo = 1.0 / 12.0

    # Totals remain NaN (never falsely 0.0) when metric coverage is 0
    sc.annual_carbon_kg = raw_ann["carbon_kg"] if cov["carbon"] > 0.0 else float("nan")
    sc.monthly_carbon_kg = sc.annual_carbon_kg * horizon_to_mo if np.isfinite(sc.annual_carbon_kg) else float("nan")
    sc.daily_carbon_kg = sc.annual_carbon_kg * horizon_to_day if np.isfinite(sc.annual_carbon_kg) else float("nan")

    sc.annual_energy_kwh = raw_ann["energy_kwh"] if cov["energy"] > 0.0 else float("nan")
    sc.monthly_energy_kwh = sc.annual_energy_kwh * horizon_to_mo if np.isfinite(sc.annual_energy_kwh) else float("nan")
    sc.daily_energy_kwh = sc.annual_energy_kwh * horizon_to_day if np.isfinite(sc.annual_energy_kwh) else float("nan")

    sc.annual_water_l = raw_ann["water_l"] if cov["water"] > 0.0 else float("nan")
    sc.monthly_water_l = sc.annual_water_l * horizon_to_mo if np.isfinite(sc.annual_water_l) else float("nan")
    sc.daily_water_l = sc.annual_water_l * horizon_to_day if np.isfinite(sc.annual_water_l) else float("nan")

    c_quad, c_sys = _aggregate_uncertainty(model_std_ann["carbon"])
    e_quad, e_sys = _aggregate_uncertainty(model_std_ann["energy"])
    w_quad, w_sys = _aggregate_uncertainty(model_std_ann["water"])

    sc.annual_carbon_std_kg = c_quad
    sc.annual_carbon_std_systematic_kg = c_sys
    sc.monthly_carbon_std_kg = c_quad * horizon_to_mo if np.isfinite(c_quad) else float("nan")
    sc.daily_carbon_std_kg = c_quad * horizon_to_day if np.isfinite(c_quad) else float("nan")

    sc.annual_energy_std_kwh = e_quad
    sc.annual_energy_std_systematic_kwh = e_sys
    sc.monthly_energy_std_kwh = e_quad * horizon_to_mo if np.isfinite(e_quad) else float("nan")
    sc.daily_energy_std_kwh = e_quad * horizon_to_day if np.isfinite(e_quad) else float("nan")

    sc.annual_water_std_l = w_quad
    sc.annual_water_std_systematic_l = w_sys
    sc.monthly_water_std_l = w_quad * horizon_to_mo if np.isfinite(w_quad) else float("nan")
    sc.daily_water_std_l = w_quad * horizon_to_day if np.isfinite(w_quad) else float("nan")

    for mkey, cval in cov.items():
        if 0.0 < cval < 1.0 - 1e-9:
            sc.warnings.append(
                f"Partial {mkey} data coverage ({cval:.0%} of workload): totals reflect "
                f"covered tasks only ({1.0 - cval:.0%} missing)."
            )
    for mkey in ("carbon", "energy", "water"):
        if cov[mkey] > 0.0 and std_cov[mkey] < cov[mkey] - 1e-9:
            sc.warnings.append(
                f"Reported {mkey} standard deviation covers {std_cov[mkey]:.0%} "
                f"(out of {cov[mkey]:.0%} mean coverage); uncertainty may be understated."
            )


def savings_vs_current(
    current: ScenarioResult,
    other: ScenarioResult,
) -> dict[str, float]:
    """Relative savings of `other` vs `current`.

    Returns NaN when either scenario has invalid/zero totals OR when their
    covered workload shares/task sets differ (preventing missing measurements
    from artificially inflating or distorting relative savings).
    """

    def rel(mkey: str, attr: str, cov_attr: str) -> float:
        a = getattr(other, attr)
        b = getattr(current, attr)
        cov_cur = getattr(current, cov_attr, 0.0)
        cov_oth = getattr(other, cov_attr, 0.0)
        if not (np.isfinite(a) and np.isfinite(b)) or b <= 0.0:
            return float("nan")
        if cov_cur <= 0.0 or cov_oth <= 0.0 or abs(cov_cur - cov_oth) > 1e-6:
            return float("nan")
        cur_set = current.covered_lines.get(mkey)
        oth_set = other.covered_lines.get(mkey)
        if cur_set is not None and oth_set is not None and (cur_set or oth_set) and cur_set != oth_set:
            return float("nan")
        return float((b - a) / b)

    return {
        "carbon": rel("carbon", "annual_carbon_kg", "carbon_coverage"),
        "energy": rel("energy", "annual_energy_kwh", "energy_coverage"),
        "water": rel("water", "annual_water_l", "water_coverage"),
    }


def carbon_equivalents(annual_carbon_kg: float) -> list[tuple[str, str]]:
    """Indicative real-world equivalents for an annual carbon figure."""
    if not np.isfinite(annual_carbon_kg) or annual_carbon_kg <= 0.0:
        return []
    t = annual_carbon_kg / 1000.0
    return [
        ("Gasoline cars off the road for a year",
         f"{t / EQUIV_FACTORS['gasoline_car_t']:.1f} cars"),
        ("Transatlantic flights avoided",
         f"{t / EQUIV_FACTORS['atlantic_flight_t']:.1f} one-way flights"),
    ]
