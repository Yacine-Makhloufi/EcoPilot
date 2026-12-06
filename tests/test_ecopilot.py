"""EcoPilot test suite.

Covers schema resolution (109/109 real CSV columns), data cleaning ('--',
Unicode minus '−', '%'), deterministic duplicate resolution, missing-impact
safety, the two-stage decision engine (approved 70/20/10, 40/40/20, 20/70/10
weights, environmental budget constraints, snapshot-era warnings, edge cases),
Pareto analysis, simulator math, agent budget accounting, prompt assistant,
and physical dataset consistency checks.
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from ecopilot import analytics  # noqa: E402
from ecopilot import simulator  # noqa: E402
from ecopilot import prompt_assistant as pa  # noqa: E402
from ecopilot import schema  # noqa: E402
from ecopilot.agent import DEMO_CASES, run_case, validate_answer  # noqa: E402
from ecopilot.data import EcoData, clean_numeric_series  # noqa: E402
from ecopilot.engine import (  # noqa: E402
    DecisionEngine,
    PRIORITY_PROFILES,
    confidence,
    explain,
    resolve_profile,
)
from ecopilot.pareto import (  # noqa: E402
    dominators,
    dominators_detail,
    pareto_mask,
    pareto_multi_mask,
    quality_premium_table,
)
from ecopilot.tasks import classify_text  # noqa: E402


@pytest.fixture(scope="session")
def data() -> EcoData:
    return EcoData.load()


@pytest.fixture(scope="session")
def engine(data) -> DecisionEngine:
    return DecisionEngine(data)


def _mini_raw_df() -> pd.DataFrame:
    """Minimal schema-valid raw DataFrame for isolated unit & regression tests."""
    return pd.DataFrame([
        {
            "SnapshotDate": "2026-10-01",
            "Model": "Model-Clean",
            "API ID": "m-clean",
            "Company": "TestCo",
            "Size": "Small",
            "Hardware": "DGX A100",
            "Host": "Azure",
            "ContextWindow": "128k",
            "length": "Medium",
            "Query Length": 1000,
            "LiveCodeBench (Coding)": "85%",
            "Artificial Analysis Intelligence Index": "60",
            "First AnswerToken (s)": 1.0,
            "MedianTokens/s": 100.0,
            "CIF": 0.25,
            "Mean Combined Energy (Wh)": 2.0,
            "Std Combined Energy (Wh)": 0.1,
            "Mean Combined Carbon (gCO2e)": 0.5,
            "Std Combined Carbon (gCO2e)": 0.025,
            "Mean Combined Water (Site & Source, mL)": 5.0,
            "Std Combined Water (Site & Source, mL)": 0.2,
        },
        {
            "SnapshotDate": "2026-10-01",
            "Model": "Model-MissingImpact",
            "API ID": "m-miss",
            "Company": "TestCo",
            "Size": "Nano",
            "Hardware": "DGX A100",
            "Host": "Azure",
            "ContextWindow": "128k",
            "length": "Medium",
            "Query Length": 1000,
            "LiveCodeBench (Coding)": "90%",
            "Artificial Analysis Intelligence Index": "70",
            "First AnswerToken (s)": 0.5,
            "MedianTokens/s": 120.0,
            "CIF": 0.25,
            "Mean Combined Energy (Wh)": np.nan,
            "Std Combined Energy (Wh)": np.nan,
            "Mean Combined Carbon (gCO2e)": np.nan,
            "Std Combined Carbon (gCO2e)": np.nan,
            "Mean Combined Water (Site & Source, mL)": np.nan,
            "Std Combined Water (Site & Source, mL)": np.nan,
        },
        {
            "SnapshotDate": "2026-10-01",
            "Model": "Model-ZeroCarbon",
            "API ID": "m-zero",
            "Company": "TestCo",
            "Size": "Micro",
            "Hardware": "DGX A100",
            "Host": "Azure",
            "ContextWindow": "128k",
            "length": "Medium",
            "Query Length": 1000,
            "LiveCodeBench (Coding)": "88%",
            "Artificial Analysis Intelligence Index": "65",
            "First AnswerToken (s)": 0.7,
            "MedianTokens/s": 110.0,
            "CIF": 0.25,
            "Mean Combined Energy (Wh)": 0.0,
            "Std Combined Energy (Wh)": 0.0,
            "Mean Combined Carbon (gCO2e)": 0.0,
            "Std Combined Carbon (gCO2e)": 0.0,
            "Mean Combined Water (Site & Source, mL)": 0.0,
            "Std Combined Water (Site & Source, mL)": 0.0,
        },
        {
            "SnapshotDate": "2026-10-01",
            "Model": "Model-Heavy",
            "API ID": "m-heavy",
            "Company": "TestCo",
            "Size": "Large",
            "Hardware": "DGX H200/H100",
            "Host": "AWS",
            "ContextWindow": "200k",
            "length": "Medium",
            "Query Length": 1000,
            "LiveCodeBench (Coding)": "92%",
            "Artificial Analysis Intelligence Index": "75",
            "First AnswerToken (s)": 8.0,
            "MedianTokens/s": 45.0,
            "CIF": 0.4,
            "Mean Combined Energy (Wh)": 10.0,
            "Std Combined Energy (Wh)": 1.0,
            "Mean Combined Carbon (gCO2e)": 4.0,
            "Std Combined Carbon (gCO2e)": 0.4,
            "Mean Combined Water (Site & Source, mL)": 40.0,
            "Std Combined Water (Site & Source, mL)": 4.0,
        },
    ])


# ---------------------------------------------------------------- tasks


def test_classifier_examples():
    assert classify_text("Write a Python function that sorts a list")[0] == "coding"
    assert classify_text("Diagnose why our pipeline is slow, compare options")[0] == "reasoning"
    assert classify_text("Solve this integral step by step")[0] == "math"
    assert classify_text("Draft a friendly email")[0] == "general"


# ---------------------------------------------------------------- schema & cleaning


def test_schema_resolves_all_csv_columns(data):
    assert data.unmapped_csv_columns == [], (
        f"Unmapped CSV columns: {data.unmapped_csv_columns}"
    )
    if not data.is_synthetic:
        assert len(data.columns) == 109
        for key in (
            "bench_gpqa",
            "bench_hle",
            "bench_livecodebench",
            "bench_scicode",
            "bench_aime_2025",
            "bench_tau_bench",
            "bench_aa_lcr",
            "bench_ifbench",
            "proj_carbon_1b",
            "equiv_gasoline_car_equiv_1b",
        ):
            assert data.colmap.get(key) is not None, f"{key} failed to resolve"


def test_clean_numeric_series_handles_placeholders_and_unicode_minus():
    raw = pd.Series(["85%", "1,234.5", "--", "\u221211", "N/A", "", " 42.0 "])
    cleaned = clean_numeric_series(raw)
    assert cleaned.iloc[0] == pytest.approx(85.0)
    assert cleaned.iloc[1] == pytest.approx(1234.5)
    assert pd.isna(cleaned.iloc[2])
    assert cleaned.iloc[3] == pytest.approx(-11.0)
    assert pd.isna(cleaned.iloc[4])
    assert pd.isna(cleaned.iloc[5])
    assert cleaned.iloc[6] == pytest.approx(42.0)


def test_deterministic_duplicate_resolution_order_invariant():
    base = _mini_raw_df().iloc[[0]].copy()
    low_ctx = base.copy()
    low_ctx["Model"] = "DupModel"
    low_ctx["ContextWindow"] = "64k"
    low_ctx["Mean Combined Carbon (gCO2e)"] = 9.9

    high_ctx = base.copy()
    high_ctx["Model"] = "DupModel"
    high_ctx["ContextWindow"] = "128k"
    high_ctx["Mean Combined Carbon (gCO2e)"] = 1.2

    eco_a = EcoData(pd.concat([low_ctx, high_ctx], ignore_index=True), Path("test.csv"))
    eco_b = EcoData(pd.concat([high_ctx, low_ctx], ignore_index=True), Path("test.csv"))

    for eco in (eco_a, eco_b):
        assert eco.duplicate_audit.raw_duplicate_rows == 1
        assert eco.duplicate_audit.context_window_diff_groups == 1
        assert len(eco._df) == 1
        assert eco.impact_for("DupModel", "Medium", "carbon")[0] == pytest.approx(1.2)


def test_real_dataset_has_no_residual_duplicates(data):
    dup_count = data._df.duplicated(subset=["model", "snapshot_date", "length"]).sum()
    assert dup_count == 0
    if not data.is_synthetic:
        assert data.duplicate_audit.raw_duplicate_rows > 0


# ---------------------------------------------------------------- pareto


def test_pareto_concept_example():
    """The exact table from the concept document (section, EcoExplorer)."""
    q = pd.Series({"A": 95, "B": 93, "C": 80, "D": 97})
    i = pd.Series({"A": 5.0, "B": 1.0, "C": 4.0, "D": 3.0})
    mask = pareto_mask(q, i)
    assert set(mask[mask].index) == {"B", "D"}          # frontier
    assert "D" in dominators("A", q, i)                 # A dominated by D
    assert "B" in dominators("C", q, i)                 # C dominated by B


def test_pareto_missing_values_never_on_frontier():
    q = pd.Series({"A": 90.0, "B": np.nan, "C": 80.0})
    i = pd.Series({"A": 1.0, "B": 0.5, "C": np.nan})
    mask = pareto_mask(q, i)
    assert mask["A"] and not mask["B"] and not mask["C"]


# ---------------------------------------------------------------- engine


def test_approved_profile_weights_and_aliases():
    assert PRIORITY_PROFILES["green"]["weights"] == {"impact": 0.70, "quality": 0.20, "latency": 0.10}
    assert PRIORITY_PROFILES["balanced"]["weights"] == {"impact": 0.40, "quality": 0.40, "latency": 0.20}
    assert PRIORITY_PROFILES["quality"]["weights"] == {"impact": 0.20, "quality": 0.70, "latency": 0.10}
    assert resolve_profile("eco") == "green"
    assert resolve_profile("intelligence") == "quality"
    with pytest.raises(ValueError):
        resolve_profile("unknown_profile")


def test_missing_or_zero_impact_never_wins():
    eco = EcoData(_mini_raw_df(), Path("mini.csv"))
    eng = DecisionEngine(eco)
    rec = eng.recommend("coding", length="Medium", metric="carbon", profile="green", threshold_ratio=0.8)
    assert rec.best is not None
    assert rec.best.model == "Model-Clean"

    miss = rec.by_model("Model-MissingImpact")
    zero = rec.by_model("Model-ZeroCarbon")
    assert miss is not None and not miss.eligible
    assert zero is not None and not zero.eligible
    assert any("never treated as zero" in r for r in miss.rejection_reasons)
    assert any("never treated as zero" in r for r in zero.rejection_reasons)


def test_environmental_budget_constraint_filters_and_validates(engine):
    loose = engine.recommend("coding", metric="carbon", profile="green", threshold_ratio=0.8)
    assert loose.best is not None
    # Set budget slightly below the strongest eligible model (or median eligible)
    impacts = sorted(c.impact_mean for c in loose.eligible)
    mid_budget = impacts[len(impacts) // 2]
    budgeted = engine.recommend(
        "coding", metric="carbon", profile="green", threshold_ratio=0.8,
        max_impact=mid_budget,
    )
    assert budgeted.eligible
    assert len(budgeted.eligible) <= len(loose.eligible)
    for c in budgeted.eligible:
        assert c.impact_mean <= mid_budget + 1e-12

    # Impossible tiny budget yields zero eligible models cleanly
    impossible = engine.recommend(
        "coding", metric="carbon", profile="green", threshold_ratio=0.8,
        max_impact=1e-6,
    )
    assert impossible.best is None
    assert impossible.eligible == []

    # Invalid constraint values raise ValueError
    with pytest.raises(ValueError):
        engine.recommend("coding", max_impact=0.0)
    with pytest.raises(ValueError):
        engine.recommend("coding", max_ttft_s=-1.0)
    with pytest.raises(ValueError):
        engine.recommend("coding", threshold_ratio=0.0)


def test_stage1_excludes_below_quality_bar(engine):
    rec = engine.recommend("coding", metric="carbon", profile="green",
                           threshold_ratio=0.9)
    assert rec.eligible, "expected eligible coding models"
    best_q = max(c.quality for c in rec.candidates if not np.isnan(c.quality))
    for c in rec.eligible:
        assert c.quality >= 0.9 * best_q - 1e-9


def test_stage1_never_admits_missing_benchmark(engine):
    rec = engine.recommend("coding", metric="carbon", profile="green",
                           threshold_ratio=0.9)
    for c in rec.rejected:
        if np.isnan(c.quality):
            assert any("never imputed" in r for r in c.rejection_reasons)


def test_latency_constraint_filters(engine):
    loose = engine.recommend("general", profile="green", threshold_ratio=0.5)
    tight = engine.recommend("general", profile="green", threshold_ratio=0.5,
                             max_ttft_s=0.5)
    assert len(tight.eligible) <= len(loose.eligible)
    for c in tight.eligible:
        assert c.ttft_s <= 0.5


def test_quality_baseline_is_strongest_eligible(engine):
    rec = engine.recommend("reasoning", profile="green", threshold_ratio=0.8)
    qb = rec.quality_baseline
    assert qb is not None
    assert qb.quality == max(c.quality for c in rec.eligible)


def test_green_profile_prefers_lower_impact(engine):
    """The green profile must pick something at least as clean as what the
    quality-focused profile would pick, under the same quality bar."""
    green = engine.recommend("general", profile="green",
                             threshold_ratio=0.5).best
    quality = engine.recommend("general", profile="quality",
                               threshold_ratio=0.5).best
    assert green is not None and quality is not None
    assert green.impact_mean <= quality.impact_mean
    rec = engine.recommend("general", profile="green", threshold_ratio=0.5)
    impacts = sorted(c.impact_mean for c in rec.eligible)
    assert green.impact_mean <= impacts[max(1, len(impacts) // 3)]


def test_identical_scores_and_empty_eligible_edge_case():
    df = _mini_raw_df().iloc[[0]].copy()
    df2 = df.copy()
    df2["Model"] = "Model-Twin"
    df2["Mean Combined Carbon (gCO2e)"] = 0.8
    eco = EcoData(pd.concat([df, df2], ignore_index=True), Path("tie.csv"))
    eng = DecisionEngine(eco)

    rec = eng.recommend("coding", profile="balanced", threshold_ratio=0.9)
    assert rec.best is not None
    assert rec.best.model == "Model-Clean"

    # Impossible latency yields no eligible models cleanly without error
    empty_rec = eng.recommend("coding", max_ttft_s=0.01)
    assert empty_rec.best is None
    assert empty_rec.quality_baseline is None


def test_savings_and_quality_retained(engine):
    rec = engine.recommend("coding", profile="balanced", threshold_ratio=0.8)
    best, qb = rec.best, rec.quality_baseline
    sv = DecisionEngine.savings(best, qb, "carbon")
    qr = DecisionEngine.quality_retained(best, qb)
    assert -0.01 <= sv <= 1.0
    assert qr >= rec.threshold_ratio - 0.02


def test_explain_confidence_and_era_warnings(engine, data):
    rec = engine.recommend("coding", profile="green", threshold_ratio=0.85)
    lines = explain(rec.best, rec)
    assert lines
    conf = confidence(rec.best, rec, data)
    assert conf["badge"] in {"High", "Medium", "Low"}
    assert 0.0 <= conf["composite"] <= 1.0

    if not data.is_synthetic:
        gen = engine.recommend("general", profile="green", threshold_ratio=0.5)
        assert data.era_shifts.get("intelligence_index"), "expected Intelligence Index era shift"
        assert any("methodology shift" in w for w in gen.era_warnings)


def test_one_benchmark_per_task(engine):
    for task in ("coding", "reasoning", "general", "tool_use", "math",
                 "instruction", "long_context"):
        rec = engine.recommend(task, profile="green")
        assert rec.benchmark_key, f"{task} has no benchmark"
        used = {c.benchmark_used for c in rec.candidates if c.benchmark_used}
        assert used <= {rec.benchmark_key}


# ---------------------------------------------------------------- simulator


def test_simulator_current_equals_flat_deployment(data, engine):
    lines = [simulator.TaskLine("coding", 0.5, "Medium"),
             simulator.TaskLine("general", 0.5, "Short")]
    model = data.models()[0]
    res = simulator.simulate(data, engine, volume_per_month=10_000,
                             lines=lines, current_model=model)
    cur = res[0]
    assert set(cur.allocation.values()) == {model}
    c_mean, _ = data.impact_for(model, "Medium", "carbon")
    c_mean_s, _ = data.impact_for(model, "Short", "carbon")
    expected = (10_000 * 12 * 0.5 * c_mean + 10_000 * 12 * 0.5 * c_mean_s) / 1000
    assert cur.annual_carbon_kg == pytest.approx(expected, rel=1e-6)


def test_simulator_optimisation_beats_expensive_current(data, engine):
    """A heavy current model should be beaten by both optimised scenarios."""
    view = data.model_view("Medium")
    heavy = view["carbon_gco2e__combined__mean"].idxmax()
    lines = [simulator.TaskLine("coding", 0.5, "Medium"),
             simulator.TaskLine("general", 0.5, "Short")]
    res = simulator.simulate(data, engine, volume_per_month=100_000,
                             lines=lines, current_model=heavy)
    for opt in res[1:]:
        assert opt.annual_carbon_kg < res[0].annual_carbon_kg


def test_simulator_trace_sums_to_total(data, engine):
    lines = [simulator.TaskLine("coding", 0.4, "Medium"),
             simulator.TaskLine("reasoning", 0.6, "Long")]
    res = simulator.simulate(data, engine, volume_per_month=50_000,
                             lines=lines, current_model=data.models()[0])
    cur = res[0]
    assert cur.trace["annual carbon (kg)"].sum() == pytest.approx(
        cur.annual_carbon_kg, rel=5e-3)


# ---------------------------------------------------------------- agent


def test_validate_answer_keyed_to_size():
    case = DEMO_CASES[0]                      # min pass size: Small
    assert not validate_answer(case, "Nano")
    assert validate_answer(case, "Small")
    assert validate_answer(case, "Large")


def test_agent_escalates_until_pass(data, engine):
    run = run_case(data, engine, DEMO_CASES[0], budget_g=40.0)
    assert run.attempts, "agent must make at least one attempt"
    passed = [a for a in run.attempts if a.passed]
    assert passed, "with a generous budget the agent must find a passing model"
    assert run.validated_by == passed[-1].model
    assert run.attempts[-1].passed
    assert run.total_cost_g == pytest.approx(
        sum(a.cost_g for a in run.attempts), rel=1e-6)


def test_agent_budget_stops_escalation(data, engine):
    case = DEMO_CASES[2]                      # only Large passes
    run = run_case(data, engine, case, budget_g=0.05)   # tiny budget
    assert "budget exhausted" in run.stopped_because
    assert run.validated_by is None
    assert run.total_cost_g <= 0.05 + 1e-12


# ---------------------------------------------------------------- prompt assistant


def test_prompt_analysis_finds_fillers_and_repeats():
    text = ("Please note that I would like you to explain in great detail "
            "everything about Python loops, including every possible aspect, "
            "every possible aspect.")
    rep = pa.analyse(text)
    assert rep.fillers_found
    assert rep.rewritten_est_tokens < rep.est_tokens
    assert "great detail" not in rep.rewritten.lower()


def test_token_estimate_monotonic():
    assert pa.estimate_tokens("") == 0
    assert pa.estimate_tokens("word") >= 1
    assert pa.estimate_tokens("a" * 400) > pa.estimate_tokens("a" * 40)


# ---------------------------------------------------------------- data & physics


def test_dataset_loads_and_validates(data):
    assert data.provenance.rows > 0
    assert data.provenance.n_models > 10
    fails = [c for c in data.validation.checks if c["status"] == "fail"]
    assert not fails, f"validation failures: {fails}"


def test_carbon_energy_cif_consistency(data):
    d = data._df
    mask = (d["energy_wh__combined__mean"].notna()
            & d["carbon_gco2e__combined__mean"].notna()
            & (d["carbon_gco2e__combined__mean"] > 0)
            & d["cif"].notna())
    rel = ((d.loc[mask, "carbon_gco2e__combined__mean"]
            - d.loc[mask, "energy_wh__combined__mean"] * d.loc[mask, "cif"]).abs()
           / d.loc[mask, "carbon_gco2e__combined__mean"])
    assert (rel < 0.05).mean() > 0.95


def test_combined_scenario_and_water_additivity(data):
    d = data._df
    e_min = d["energy_wh__min__mean"]
    e_max = d["energy_wh__max__mean"]
    e_comb = d["energy_wh__combined__mean"]
    m_e = e_min.notna() & e_max.notna() & e_comb.notna() & (e_comb > 0)
    rel_e = (e_comb[m_e] - 0.5 * (e_min[m_e] + e_max[m_e])).abs() / e_comb[m_e]
    assert (rel_e < 0.01).mean() > 0.99

    ws = d["water_site_ml__combined__mean"]
    wsrc = d["water_source_ml__combined__mean"]
    wt = d["water_total_ml__combined__mean"]
    m_w = ws.notna() & wsrc.notna() & wt.notna() & (wt > 0)
    rel_w = (wt[m_w] - (ws[m_w] + wsrc[m_w])).abs() / wt[m_w]
    assert (rel_w < 0.01).mean() > 0.99


def test_chatbot_arena_empty_as_documented(data):
    arena = data.colmap.get("bench_chatbot_arena")
    if arena:
        assert data._df["bench_chatbot_arena"].isna().all()
        raw_non_null = data.raw[arena].dropna().astype(str).str.strip().unique()
        assert set(raw_non_null) <= {"--", "-", "N/A", ""}


def test_impact_for_returns_positive(data):
    for model in data.models()[:5]:
        mean, std = data.impact_for(model, "Medium", "carbon")
        assert mean > 0
        assert std >= 0


# ---------------------------------------------------------------- milestone 4.1: analytical intelligence


def _analytical_fixture_df() -> pd.DataFrame:
    """Synthetic dataset with independently hand-calculable Pareto, Quality Premium,
    Substitution, and Sensitivity behavior."""
    base = {
        "SnapshotDate": "2026-10-15",
        "API ID": "test-api",
        "Company": "BenchCo",
        "Size": "Medium",
        "Hardware": "DGX H200/H100",
        "Host": "Azure",
        "ContextWindow": "128k",
        "length": "Medium",
        "Query Length": 1000,
        "MedianTokens/s": 80.0,
        "CIF": 0.25,
    }
    rows = [
        # M1: q=60, c=1.0, e=4.0, w=10.0, ttft=0.5 (frontier)
        {**base, "Model": "M1", "LiveCodeBench (Coding)": 60.0, "Mean Combined Carbon (gCO2e)": 1.0,
         "Std Combined Carbon (gCO2e)": 0.1, "Mean Combined Energy (Wh)": 4.0,
         "Mean Combined Water (Site & Source, mL)": 10.0, "First AnswerToken (s)": 0.5},
        # M2: q=80, c=3.0, e=12.0, w=30.0, ttft=5.0 (frontier; step M1->M2 = 2.0/20 = 0.10 g/pt)
        {**base, "Model": "M2", "LiveCodeBench (Coding)": 80.0, "Mean Combined Carbon (gCO2e)": 3.0,
         "Std Combined Carbon (gCO2e)": 0.2, "Mean Combined Energy (Wh)": 12.0,
         "Mean Combined Water (Site & Source, mL)": 30.0, "First AnswerToken (s)": 5.0},
        # M3: q=85, c=13.0, e=52.0, w=130.0, ttft=12.0 (frontier; step M2->M3 = 10.0/5 = 2.00 g/pt -> diminishing!)
        {**base, "Model": "M3", "LiveCodeBench (Coding)": 85.0, "Mean Combined Carbon (gCO2e)": 13.0,
         "Std Combined Carbon (gCO2e)": 1.0, "Mean Combined Energy (Wh)": 52.0,
         "Mean Combined Water (Site & Source, mL)": 130.0, "First AnswerToken (s)": 12.0},
        # M_dom: q=75, c=4.0, e=16.0, w=40.0, ttft=2.0 (strictly dominated by M2 on quality & impact)
        {**base, "Model": "M_dom", "LiveCodeBench (Coding)": 75.0, "Mean Combined Carbon (gCO2e)": 4.0,
         "Std Combined Carbon (gCO2e)": 0.3, "Mean Combined Energy (Wh)": 16.0,
         "Mean Combined Water (Site & Source, mL)": 40.0, "First AnswerToken (s)": 2.0},
        # M_tradeoff: q=72, c=0.8 (Wait: would dominate M1 if q=60->72 and c=0.8<1.0! So set c=1.5 to stay dominated?
        # No: let q=72, c=2.0 -> NOT dominated by M1 (higher q), NOT dominated by M2 (lower c), sits on frontier!
        # Let's keep M_tradeoff at q=72, c=2.5 (still on frontier) OR q=72, c=3.5 (dominated by M2, within 5% of M_dom=75))
        {**base, "Model": "M_tradeoff", "LiveCodeBench (Coding)": 72.0, "Mean Combined Carbon (gCO2e)": 3.5,
         "Std Combined Carbon (gCO2e)": 0.2, "Mean Combined Energy (Wh)": 14.0,
         "Mean Combined Water (Site & Source, mL)": 35.0, "First AnswerToken (s)": 1.0},
        # M_zero: invalid 0 carbon (must be excluded everywhere despite q=82 > M2's 80)
        {**base, "Model": "M_zero", "LiveCodeBench (Coding)": 82.0, "Mean Combined Carbon (gCO2e)": 0.0,
         "Std Combined Carbon (gCO2e)": 0.0, "Mean Combined Energy (Wh)": 0.0,
         "Mean Combined Water (Site & Source, mL)": 0.0, "First AnswerToken (s)": 0.3},
        # M_nan: missing quality (must be excluded)
        {**base, "Model": "M_nan", "LiveCodeBench (Coding)": np.nan, "Mean Combined Carbon (gCO2e)": 0.5,
         "Std Combined Carbon (gCO2e)": 0.05, "Mean Combined Energy (Wh)": 2.0,
         "Mean Combined Water (Site & Source, mL)": 5.0, "First AnswerToken (s)": 0.4},
    ]
    return pd.DataFrame(rows)


def test_pareto_multi_objective_and_invalid_guards():
    obj = pd.DataFrame({
        "quality": [90.0, 90.0, 85.0, 95.0, 88.0, 90.0],
        "carbon":  [2.0,  1.5,  2.5,  0.0,  np.inf, 2.0],   # tie between row 0 and row 5
        "energy":  [6.0,  7.0,  8.0,  1.0,  2.0,   6.0],
        "water":   [20.0, 25.0, 30.0, 5.0,  10.0,  20.0],
    }, index=["A", "B", "C", "D_zero", "E_inf", "A_tie"])

    mask = pareto_multi_mask(
        obj,
        maximize={"quality": True, "carbon": False, "energy": False, "water": False},
        positive_cols=("carbon", "energy", "water"),
    )
    assert mask["A"] and mask["A_tie"]       # exact tie -> neither dominates the other
    assert mask["B"]                         # lower carbon than A, higher energy/water -> tradeoff
    assert not mask["C"]                     # strictly dominated by A
    assert not mask["D_zero"]                # invalid 0 carbon -> excluded
    assert not mask["E_inf"]                 # inf carbon -> excluded


def test_dominators_detail_and_zero_impact_rejection():
    q = pd.Series({"A": 80.0, "B": 90.0, "C_zero": 99.0})
    i = pd.Series({"A": 5.0, "B": 2.0, "C_zero": 0.0})
    det = dominators_detail("A", q, i)
    assert len(det) == 1
    assert det[0]["dominator"] == "B"
    assert det[0]["quality_gain"] == pytest.approx(10.0)
    assert det[0]["impact_saved"] == pytest.approx(3.0)
    assert det[0]["impact_saved_pct"] == pytest.approx(0.6)


def test_quality_premium_hand_calculated_and_zero_denominator_guard():
    eco = EcoData(_analytical_fixture_df(), Path("analytic.csv"))
    view = eco.model_view("Medium")
    bench = eco.benchmark_scores("Medium")
    df = pd.DataFrame({
        "q": bench["livecodebench"],
        "c": view["carbon_gco2e__combined__mean"],
    })
    res = quality_premium_table(
        df, quality_col="q", impact_col="c",
        benchmark_key="livecodebench", length="Medium",
        metric="carbon", impact_unit="gCO2e",
        diminishing_multiplier=2.0,
    )
    # Frontier models sorted by quality: M1 (60, 1.0) -> M2 (80, 3.0) -> M3 (85, 13.0)
    assert list(res.frontier["model"]) == ["M1", "M2", "M3"]
    assert len(res.steps) == 2

    s0, s1 = res.steps.iloc[0], res.steps.iloc[1]
    assert s0["from_model"] == "M1" and s0["to_model"] == "M2"
    assert s0["quality_premium"] == pytest.approx(2.0 / 20.0)  # 0.10 g/pt
    assert not s0["diminishing_returns"]

    assert s1["from_model"] == "M2" and s1["to_model"] == "M3"
    assert s1["quality_premium"] == pytest.approx(10.0 / 5.0)  # 2.00 g/pt
    assert s1["cumulative_premium"] == pytest.approx((13.0 - 1.0) / (85.0 - 60.0))
    assert s1["diminishing_returns"]  # 2.00 >= 2 * 0.10

    # Zero quality-delta guard: equal-quality tie on frontier must not divide by zero
    tie_df = pd.DataFrame({"q": [80.0, 80.0, 90.0], "c": [2.0, 2.0, 5.0]}, index=["X1", "X2", "Y"])
    tie_res = quality_premium_table(
        tie_df, quality_col="q", impact_col="c",
        benchmark_key="livecodebench", length="Medium", metric="carbon", impact_unit="gCO2e",
    )
    assert len(tie_res.steps) == 1
    assert any("Skipped step" in w for w in tie_res.warnings)

    with pytest.raises(ValueError):
        quality_premium_table(df, quality_col="q", impact_col="c",
                              benchmark_key="livecodebench", length="Medium",
                              metric="carbon", impact_unit="gCO2e", diminishing_multiplier=1.0)


def test_substitution_analysis_distinguishes_dominator_vs_eligible():
    eco = EcoData(_analytical_fixture_df(), Path("analytic.csv"))
    eng = DecisionEngine(eco)

    # Target M_dom (q=75, c=4.0, ttft=2.0), max_quality_loss_ratio=0.05 -> min_q = 71.25
    sub = analytics.substitution_analysis(
        eco, eng, target_model="M_dom", task_key="coding",
        length="Medium", metric="carbon", max_quality_loss_ratio=0.05,
        projection_queries=10_000,
    )
    alts = sub.alternatives
    # M2 (dominator: q=80, c=3.0) and M_tradeoff (q=72 >= 71.25, c=3.5) qualify; M1 (q=60) & M_zero excluded
    assert list(alts["alternative_model"]) == ["M2", "M_tradeoff"]
    assert bool(alts.iloc[0]["is_pareto_dominator"]) is True
    assert alts.iloc[0]["substitution_tier"] == "zero_regret_dominator"
    assert alts.iloc[0]["impact_saved"] == pytest.approx(1.0)
    assert alts.iloc[0]["projected_saved_at_volume"] == pytest.approx(10_000.0)
    assert bool(alts.iloc[1]["is_pareto_dominator"]) is False
    assert alts.iloc[1]["substitution_tier"] == "quality_bounded_tradeoff"

    # Now add tight latency constraint max_ttft_s=2.0:
    # M2 has ttft=5.0s -> even though M2 Pareto-dominates M_dom on (quality, carbon),
    # it is NOT an eligible replacement under max_ttft_s=2.0! Only M_tradeoff (ttft=1.0s) remains.
    sub_fast = analytics.substitution_analysis(
        eco, eng, target_model="M_dom", task_key="coding",
        length="Medium", metric="carbon", max_quality_loss_ratio=0.05,
        max_ttft_s=2.0,
    )
    assert list(sub_fast.alternatives["alternative_model"]) == ["M_tradeoff"]

    # Missing/invalid target handled gracefully
    sub_miss = analytics.substitution_analysis(
        eco, eng, target_model="M_nan", task_key="coding",
    )
    assert sub_miss.alternatives.empty
    assert sub_miss.warnings


def test_sensitivity_analysis_reuses_engine_and_finds_boundaries():
    eco = EcoData(_analytical_fixture_df(), Path("analytic.csv"))
    eng = DecisionEngine(eco)

    sens = analytics.sensitivity_analysis(
        eng, task_key="coding", length="Medium", metric="carbon",
        baseline_profile="green", threshold_ratio=0.70,
        impact_weights=(0.1, 0.5, 0.9),
        threshold_ratios=(0.70, 0.90, 0.98),
        budget_multipliers=(0.25, 1.0, 1.5),
    )
    assert sens.baseline_model == "M1"
    assert 0.0 <= sens.overall_stability <= 1.0
    assert 0.0 <= sens.feasible_fraction <= 1.0
    assert len(sens.profile_sweep) == 3
    assert len(sens.weight_sweep) == 3
    assert len(sens.threshold_sweep) == 3
    # At threshold 0.98 (min_q = 0.98 * 85 = 83.3), M1 (60) is infeasible -> shifts to M3
    assert sens.threshold_sweep.loc[sens.threshold_sweep["threshold_ratio"] == 0.98, "recommended_model"].iloc[0] == "M3"
    assert sens.decision_boundaries, "expected documented decision boundaries"
    assert sens.assumptions

    with pytest.raises(ValueError):
        analytics.sensitivity_analysis(eng, task_key="coding", impact_weights=(1.5,))
    with pytest.raises(ValueError):
        analytics.sensitivity_analysis(eng, task_key="coding", quality_to_latency_ratio=0.0)


def test_milestone_4_1_boundaries_duplicates_and_length_isolation():
    # Length isolation + duplicate SnapshotDate/ContextWindow rows for same model
    base_df = _analytical_fixture_df()
    # Add Short rows with completely different impact & quality scores to prove Medium never mixes Short
    short_rows = base_df.copy()
    short_rows["length"] = "Short"
    short_rows["Query Length"] = 300
    short_rows["Mean Combined Carbon (gCO2e)"] = 0.05
    short_rows["LiveCodeBench (Coding)"] = 99.0

    # Add a duplicate ContextWindow row at Medium for M_dom (higher carbon, smaller window -> must lose deterministically)
    dup_m_dom = base_df[base_df["Model"] == "M_dom"].copy()
    dup_m_dom["ContextWindow"] = "64k"
    dup_m_dom["Mean Combined Carbon (gCO2e)"] = 99.0

    combined_raw = pd.concat([base_df, short_rows, dup_m_dom], ignore_index=True)
    eco = EcoData(combined_raw, Path("isolated.csv"))
    eng = DecisionEngine(eco)

    # Medium scan_top_substitutions must use Medium's 4.0 g M_dom (not 99.0 g duplicate or 0.05 g Short)
    top = analytics.scan_top_substitutions(
        eco, eng, task_key="coding", length="Medium", metric="carbon",
        max_quality_loss_ratio=0.0, top_n=5,
    )
    assert list(top["original_model"]) == ["M_dom", "M_tradeoff"]
    assert top.iloc[0]["alternative_model"] == "M2"
    assert top.iloc[0]["impact_saved"] == pytest.approx(1.0)
    assert top.iloc[1]["alternative_model"] == "M2"
    assert top.iloc[1]["impact_saved"] == pytest.approx(0.5)
    assert "M_zero" not in set(top["alternative_model"])

    # Invalid inputs & missing columns raise explicit errors rather than failing silently
    with pytest.raises(KeyError):
        pareto_multi_mask(pd.DataFrame({"q": [1.0]}), maximize={"missing_col": True})
    with pytest.raises(ValueError):
        analytics.substitution_analysis(eco, eng, target_model="M_dom", task_key="coding", max_quality_loss_ratio=1.0)
    with pytest.raises(ValueError):
        analytics.substitution_analysis(eco, eng, target_model="M_dom", task_key="coding", metric="nonexistent")


def test_automatic_insight_discovery_real_and_synthetic(data, engine):
    insights = analytics.discover_insights(data, engine, length="Medium", metric="carbon")
    assert len(insights) >= 5
    scores = [ins.score for ins in insights]
    assert scores == sorted(scores, reverse=True)
    for ins in insights:
        assert ins.measured_facts
        assert ins.calculated_metrics
        assert ins.assumptions
        assert ins.interpretation

    if not data.is_synthetic:
        ids = {ins.id for ins in insights}
        assert "env_spread" in ids
        assert "zero_regret_substitutions" in ids
        assert "diminishing_returns" in ids
        assert "water_source_dominance" in ids
        assert "temporal_and_coverage_caveats" in ids

