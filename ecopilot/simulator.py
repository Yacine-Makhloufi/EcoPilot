"""
EcoSimulator — organisational-scale what-if analysis.

Instead of one request, simulate a whole workload (concept, feature 3):

    inputs : monthly request volume, task distribution (share + output
             length per task), the model currently deployed, and one or
             more routing strategies
    output : annual energy / carbon / water projections per strategy, a
             fully traceable per-task calculation table, and savings vs the
             current deployment.

Strategies:
    current      — everything runs on the user's current model
    conservative — green routing with a high quality bar (default 95%)
    aggressive   — green routing with a lower quality bar (default 85%)

Important integrity rule: per-query impact values in the dataset already
include the host's grid carbon intensity (CIF) — the simulator never
multiplies by a regional grid factor again (no double counting).
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from .data import EcoData, ENV_METRICS
from .engine import DecisionEngine
from .tasks import task_for

# Indicative equivalence factors for annual carbon (documented in the UI).
EQUIV_FACTORS = {
    "gasoline_car_t": 4.6,        # tCO2e per car per year
    "atlantic_flight_t": 1.0,     # tCO2e per one-way transatlantic flight
    "household_energy_mwh": 10.5, # MWh electricity per household per year
}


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
    annual_carbon_kg: float = 0.0
    annual_energy_kwh: float = 0.0
    annual_water_l: float = 0.0
    annual_carbon_std_kg: float = 0.0
    trace: pd.DataFrame | None = None
    warnings: list[str] = field(default_factory=list)


def _allocations_for_threshold(engine: DecisionEngine, lines: list[TaskLine],
                               metric: str, threshold: float,
                               result: ScenarioResult) -> None:
    for line in lines:
        rec = engine.recommend(
            line.task_key, length=line.length, metric=metric,
            profile="green", threshold_ratio=threshold)
        best = rec.best
        if best is not None:
            result.allocation[line.task_key] = best.model
        else:
            qb = rec.quality_baseline
            if qb is not None:
                result.allocation[line.task_key] = qb.model
                result.warnings.append(
                    f"{task_for(line.task_key).label}: no eligible model at "
                    f"{threshold:.0%} quality — fell back to the strongest "
                    f"available model ({qb.model})")
            else:
                result.allocation[line.task_key] = ""
                result.warnings.append(
                    f"{task_for(line.task_key).label}: no eligible model — "
                    "excluded from projection")


def simulate(data: EcoData, engine: DecisionEngine, *,
             volume_per_month: int,
             lines: list[TaskLine],
             current_model: str,
             metric: str = "carbon",
             conservative: float = 0.95,
             aggressive: float = 0.85) -> list[ScenarioResult]:
    """Run current / conservative / aggressive scenarios and return results."""
    scenarios = [
        ScenarioResult(name="Current deployment", quality_bar=None,
                       allocation={l.task_key: current_model for l in lines}),
        ScenarioResult(name="Conservative optimisation", quality_bar=conservative),
        ScenarioResult(name="Aggressive optimisation", quality_bar=aggressive),
    ]
    out = []
    for sc in scenarios:
        if sc.quality_bar is not None:
            _allocations_for_threshold(engine, lines, metric, sc.quality_bar, sc)
        _project(data, sc, volume_per_month, lines, metric)
        out.append(sc)
    return out


def _project(data: EcoData, sc: ScenarioResult, volume_per_month: int,
             lines: list[TaskLine], metric: str) -> None:
    annual_queries = volume_per_month * 12
    rows = []
    var_carbon = 0.0
    raw = {"carbon_kg": 0.0, "energy_kwh": 0.0, "water_l": 0.0}
    for line in lines:
        model = sc.allocation.get(line.task_key, "")
        share = line.share
        if not model or share <= 0:
            continue
        c_mean, c_std = data.impact_for(model, line.length, "carbon")
        e_mean, _ = data.impact_for(model, line.length, "energy")
        w_mean, _ = data.impact_for(model, line.length, "water")
        n = annual_queries * share
        ann_c_kg = c_mean * n / 1000.0 if not np.isnan(c_mean) else np.nan
        ann_e_kwh = e_mean * n / 1000.0 if not np.isnan(e_mean) else np.nan
        ann_w_l = w_mean * n / 1000.0 if not np.isnan(w_mean) else np.nan
        if not np.isnan(ann_c_kg):
            raw["carbon_kg"] += ann_c_kg
        if not np.isnan(ann_e_kwh):
            raw["energy_kwh"] += ann_e_kwh
        if not np.isnan(ann_w_l):
            raw["water_l"] += ann_w_l
        if not np.isnan(c_std):
            var_carbon += (c_std * n / 1000.0) ** 2
        if np.isnan(c_mean):
            sc.warnings.append(
                f"{model}: no impact data at {line.length.lower()} length")
        rows.append({
            "task": task_for(line.task_key).label,
            "share": f"{share:.0%}",
            "queries / month": int(volume_per_month * share),
            "output length": line.length,
            "model": model,
            "carbon / query (g)": None if np.isnan(c_mean) else round(c_mean, 3),
            "energy / query (Wh)": None if np.isnan(e_mean) else round(e_mean, 3),
            "water / query (mL)": None if np.isnan(w_mean) else round(w_mean, 3),
            "annual carbon (kg)": None if np.isnan(ann_c_kg) else round(ann_c_kg, 1),
            "annual energy (kWh)": None if np.isnan(ann_e_kwh) else round(ann_e_kwh, 1),
            "annual water (L)": None if np.isnan(ann_w_l) else round(ann_w_l, 1),
        })
    sc.trace = pd.DataFrame(rows)
    # totals come from the unrounded components (the table shows rounded
    # values for display)
    sc.annual_carbon_kg = raw["carbon_kg"]
    sc.annual_energy_kwh = raw["energy_kwh"]
    sc.annual_water_l = raw["water_l"]
    sc.annual_carbon_std_kg = float(np.sqrt(var_carbon))


def savings_vs_current(current: ScenarioResult,
                       other: ScenarioResult) -> dict[str, float]:
    """Relative savings of `other` vs `current` (NaN when not computable)."""

    def rel(a: float, b: float) -> float:
        return (b - a) / b if b else float("nan")

    return {
        "carbon": rel(other.annual_carbon_kg, current.annual_carbon_kg),
        "energy": rel(other.annual_energy_kwh, current.annual_energy_kwh),
        "water": rel(other.annual_water_l, current.annual_water_l),
    }


def carbon_equivalents(annual_carbon_kg: float) -> list[tuple[str, str]]:
    """Indicative real-world equivalents for an annual carbon figure."""
    t = annual_carbon_kg / 1000.0
    return [
        ("Gasoline cars off the road for a year",
         f"{t / EQUIV_FACTORS['gasoline_car_t']:.1f} cars"),
        ("Transatlantic flights avoided",
         f"{t / EQUIV_FACTORS['atlantic_flight_t']:.1f} one-way flights"),
    ]
