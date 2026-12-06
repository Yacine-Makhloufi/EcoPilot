"""
Adaptive EcoAgent — constraint-based escalation (controlled demonstration).

The original design escalated on *model self-reported confidence*, which is
not reliable. This implementation escalates on *validation outcomes*
(concept, feature 5):

    attempt with the greenest eligible model
        -> run a defined validation check on the answer
        -> pass  : stop, report cost
        -> fail  : escalate to the next rung
        -> budget exhausted or ladder empty : stop

Honesty contract (stated in the UI):
    * The CARBON/ENERGY/WATER COSTS of every attempt are real values from
      the dataset (per-query, Combined scenario, at the case's output
      length).
    * The VALIDATION OUTCOMES are pre-recorded for this demonstration and
      keyed to model size class — no live LLM is called and nothing is
      pretending to run autonomously. Swapping in a real validator (unit
      tests, JSON schema checks, rule-based checks) requires only the
      `validate()` hook below.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from .data import EcoData, ENV_METRICS
from .engine import DecisionEngine, Recommendation

SIZE_LADDER = ["Nano", "Micro", "Small", "Medium", "Large"]


@dataclass(frozen=True)
class DemoCase:
    key: str
    title: str
    prompt: str
    validation: str                 # what the validation check does
    task_key: str
    length: str
    min_pass_size: str              # smallest size class that passes validation
    budget_default_g: float = 12.0  # suggested carbon budget (gCO2e)


DEMO_CASES: list[DemoCase] = [
    DemoCase(
        key="python_function",
        title="Python function with unit tests",
        prompt=("Write a Python function `sort_by_date(items)` that sorts a "
                "list of objects by their `date` field, and include unit "
                "tests covering empty input and unsorted input."),
        validation=("Code execution + unit tests — the generated function is "
                    "executed against the test suite; all tests must pass."),
        task_key="coding", length="Medium",
        min_pass_size="Small", budget_default_g=12.0,
    ),
    DemoCase(
        key="json_extraction",
        title="Strict JSON extraction",
        prompt=("Extract product name, price and currency from the invoice "
                "text and answer with a single JSON object with exactly the "
                "keys: name, price, currency. No other text."),
        validation=("Structured-output validation — the answer must parse as "
                    "JSON and contain the three required keys with the right "
                    "types."),
        task_key="instruction", length="Short",
        min_pass_size="Micro", budget_default_g=6.0,
    ),
    DemoCase(
        key="agent_itinerary",
        title="Multi-step agent task (booking + validation)",
        prompt=("Plan a 3-day trip: search trains, pick the cheapest morning "
                "departure, draft the booking and return a booking reference "
                "in the format BK-XXXXXX."),
        validation=("Rule-based checks — the final answer must contain a "
                    "reference matching BK-[A-Z0-9]{6} and a price consistent "
                    "with the options found."),
        task_key="tool_use", length="Long",
        min_pass_size="Large", budget_default_g=25.0,
    ),
]


@dataclass
class Attempt:
    step: int
    model: str
    size: str
    cost_g: float                  # carbon cost of this attempt (dataset)
    cumulative_g: float
    passed: bool
    budget_exceeded: bool = False


@dataclass
class AgentRun:
    case: DemoCase
    budget_g: float
    attempts: list[Attempt] = field(default_factory=list)
    stopped_because: str = ""
    total_cost_g: float = 0.0
    validated_by: str | None = None
    frontier_model: str | None = None      # strongest eligible model
    frontier_cost_g: float = 0.0

    @property
    def savings_vs_frontier(self) -> float:
        if self.frontier_cost_g and self.total_cost_g <= self.frontier_cost_g:
            return (self.frontier_cost_g - self.total_cost_g) / self.frontier_cost_g
        return float("nan")


def _size_rank(size: str) -> int:
    try:
        return SIZE_LADDER.index(size)
    except ValueError:
        return len(SIZE_LADDER)          # unknown sizes rank last


def validate_answer(case: DemoCase, model_size: str) -> bool:
    """Recorded validation outcome, keyed to size class.

    Replace the body of this function with a real validator (execute code,
    parse JSON, check rules) to run the agent live.
    """
    return _size_rank(model_size) >= _size_rank(case.min_pass_size)


def build_ladder(engine: DecisionEngine, case: DemoCase, metric: str = "carbon",
                 threshold_ratio: float = 0.55) -> Recommendation:
    """Eligible models ordered greenest-first — the escalation ladder."""
    return engine.recommend(
        case.task_key, length=case.length, metric=metric,
        profile="green", threshold_ratio=threshold_ratio)


def run_case(data: EcoData, engine: DecisionEngine, case: DemoCase, *,
             metric: str = "carbon", budget_g: float | None = None) -> AgentRun:
    budget = case.budget_default_g if budget_g is None else budget_g
    run = AgentRun(case=case, budget_g=budget)

    rec = build_ladder(engine, case, metric)
    ladder = sorted(rec.eligible, key=lambda c: c.impact_mean)
    if not ladder:
        run.stopped_because = "no eligible models for this task"
        return run

    # reference: cost of routing everything to the strongest eligible model
    frontier = rec.quality_baseline
    if frontier is not None and not np.isnan(frontier.carbon_gco2e):
        run.frontier_model = frontier.model
        run.frontier_cost_g = frontier.carbon_gco2e

    cumulative = 0.0
    for step, cand in enumerate(ladder, start=1):
        cost = cand.carbon_gco2e
        if np.isnan(cost):
            continue
        if cumulative + cost > budget:
            run.attempts.append(Attempt(
                step=step, model=cand.model, size=cand.size, cost_g=cost,
                cumulative_g=cumulative + cost, passed=False,
                budget_exceeded=True))
            run.stopped_because = (
                f"environmental budget exhausted ({cumulative + cost:.2f} g > "
                f"{budget:.2f} g) before validation passed"
            )
            break
        cumulative += cost
        passed = validate_answer(case, cand.size)
        run.attempts.append(Attempt(
            step=step, model=cand.model, size=cand.size, cost_g=cost,
            cumulative_g=cumulative, passed=passed,
            budget_exceeded=False))
        if passed:
            run.validated_by = cand.model
            run.stopped_because = (f"validation passed at step {step} "
                                   f"({cand.model})")
            break
    else:
        run.stopped_because = "escalation ladder exhausted without a passing answer"

    run.total_cost_g = cumulative
    return run
