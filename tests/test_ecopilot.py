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


def test_router_metadata_nan_safety_and_tradeoff_viz(data, engine):
    """Milestone 4.3: engine exposes read-only metadata without changing scores,
    and router/viz formatters never emit '+nan%' or treat missing metrics as zero."""
    from ecopilot import viz
    from ecopilot.ui import router as router_ui

    rec = engine.recommend(
        "coding", length="Medium", metric="carbon", profile="green",
        threshold_ratio=0.9, max_impact=5.0,
        custom_weights={"impact": 2.0, "quality": 1.0, "latency": 1.0},
    )
    assert rec.weights_used["impact"] == pytest.approx(0.50)
    assert rec.weights_used["quality"] == pytest.approx(0.25)
    assert rec.weights_used["latency"] == pytest.approx(0.25)
    assert rec.best is not None
    assert rec.best.hardware != ""
    assert np.isfinite(rec.best.carbon_std)

    # NaN / invalid value formatting guards (never '+nan%' or fake '0')
    assert router_ui._fmt_num(float("nan"), "gCO₂e") == "n/a"
    assert router_ui._fmt_num(float("inf"), "Wh") == "n/a"
    assert router_ui._fmt_std_hint(float("nan"), "g", "Host: X") == "± std n/a · Host: X"
    assert router_ui._fmt_saving(float("nan"), "best")[0] == "n/a"
    assert router_ui._fmt_saving(0.42, "best")[0] == "−42%"
    assert router_ui._fmt_saving(-0.15, "best")[0] == "+15%"
    assert router_ui._classify_rejection(["no livecodebench score published"]) == "Missing benchmark"
    assert router_ui._classify_rejection(["carbon emissions 8 gCO2e > 5 gCO2e environmental budget"]) == "Exceeded env budget"

    # Missing water/energy on a model renders n/a, never 0
    mini = _mini_raw_df().copy()
    mini.loc[mini["Model"] == "Model-Clean", "Mean Combined Water (Site & Source, mL)"] = np.nan
    mini.loc[mini["Model"] == "Model-Clean", "Std Combined Water (Site & Source, mL)"] = np.nan
    eco_m = EcoData(mini, Path("mini_nan.csv"))
    rec_m = DecisionEngine(eco_m).recommend("coding", length="Medium", metric="carbon", profile="green", threshold_ratio=0.8)
    assert rec_m.best is not None
    assert router_ui._fmt_num(rec_m.best.water_ml, "mL") == "n/a"
    assert router_ui._fmt_saving(DecisionEngine.savings(rec_m.best, rec_m.quality_baseline, "water"), "best")[0] == "n/a"

    # Viz helpers handle NaN savings & router trade-off scatter cleanly
    fig_sv = viz.savings_bars(["A", "B"], [float("nan"), 0.5], "Carbon", "gCO2e")
    assert list(fig_sv.data[0].text) == ["n/a", "+50%"]

    sdf = pd.DataFrame({
        "quality": [c.quality for c in rec.candidates],
        "impact": [c.carbon_gco2e for c in rec.candidates],
        "eligible": [c.eligible for c in rec.candidates],
    }, index=[c.model for c in rec.candidates])
    fig_sc = viz.router_tradeoff_scatter(
        sdf, winner=rec.best.model,
        quality_baseline=rec.quality_baseline.model if rec.quality_baseline else None,
        current_model=None, quality_floor=80.0, max_impact=5.0,
        impact_label="Carbon", impact_unit="gCO2e", quality_label="Livecodebench",
    )
    assert fig_sc.data


def test_router_ui_apptest_navigation_constraints_sensitivity_and_handoff():
    """End-to-end Streamlit AppTest: Smart Router landing, metric switches,
    budget/weights controls, sensitivity button, EcoSimulator handoff, and Home."""
    from streamlit.testing.v1 import AppTest

    app_path = Path(__file__).resolve().parents[1] / "app.py"
    at = AppTest.from_file(str(app_path), default_timeout=60).run()
    assert not at.exception
    assert [t.value for t in at.title] == ["Smart Router"]

    all_txt = " ".join(
        [m.value for m in at.markdown]
        + [c.value for c in at.caption]
        + [s.value for s in at.success]
    )
    assert "+nan%" not in all_txt
    assert "USD pricing data is not available" in all_txt

    # Carbon -> Energy -> Water switching works without error
    for mkey in ("energy", "water", "carbon"):
        r_m = [r for r in at.radio if r.label == "Environmental metric"][0]
        r_m.set_value(mkey).run()
        assert not at.exception
        assert len(at.success) == 1

    # Enable impossible environmental budget cap -> clean error, no crash
    cb_bud = [cb for cb in at.checkbox if cb.label == "Environmental budget cap"][0]
    cb_bud.set_value(True).run()
    num_bud = [n for n in at.number_input if "Max " in n.label][0]
    num_bud.set_value(0.001).run()
    assert not at.exception
    assert len(at.error) >= 1

    # Disable budget cap, enable custom weights, run on-demand sensitivity
    cb_bud = [cb for cb in at.checkbox if cb.label == "Environmental budget cap"][0]
    cb_bud.set_value(False).run()
    cb_cw = [cb for cb in at.checkbox if cb.label == "Custom Stage-2 weights"][0]
    cb_cw.set_value(True).run()
    assert not at.exception

    btn_sens = [b for b in at.button if "Run sensitivity analysis" in b.label][0]
    btn_sens.click().run()
    assert not at.exception
    assert "router_sens_cache" in at.session_state

    # Scale in EcoSimulator CTA hands off state & opens EcoSimulator
    btn_scale = [b for b in at.button if "Scale in EcoSimulator" in b.label][0]
    btn_scale.click().run()
    assert not at.exception
    assert [t.value for t in at.title] == ["EcoSimulator"]
    assert "sim_prefill" in at.session_state

    # Editing EcoSimulator requests/day afterward preserves user input (no overwrite)
    ni_day = [n for n in at.number_input if n.label == "AI requests per day"][0]
    ni_day.set_value(25_000).run()
    assert not at.exception
    assert [n for n in at.number_input if n.label == "AI requests per day"][0].value == 25_000

    # Home remains cleanly accessible
    at_home = AppTest.from_string("from ecopilot.ui import home\nhome.render()\n", default_timeout=60).run()
    assert not at_home.exception


def test_dark_emerald_design_system_config_and_plotly():
    """Milestone 4.4: verify Streamlit theme config, shared tokens/CSS, dark Plotly
    layout, and absence of deprecated use_container_width across UI modules."""
    import tomllib
    from ecopilot import viz
    from ecopilot.ui import theme

    root = Path(__file__).resolve().parents[1]
    cfg_path = root / ".streamlit" / "config.toml"
    assert cfg_path.is_file()
    with cfg_path.open("rb") as fh:
        cfg = tomllib.load(fh)

    t = cfg["theme"]
    assert t["base"] == "dark"
    assert t["primaryColor"].upper() == "#10B981"
    assert t["backgroundColor"].upper() == "#07110E"
    assert t["secondaryBackgroundColor"].upper() == "#0D1B16"
    assert t["textColor"].upper() == "#F0FDF4"

    css = theme.get_theme_css()
    for token in ("#07110E", "#0D1B16", "#12231B", "#10B981", "#2DD4BF", "#F0FDF4", "#244234"):
        assert token in css

    assert viz.LAYOUT["template"] == "plotly_dark"
    assert viz.LAYOUT["plot_bgcolor"] == theme.PALETTE["bg_secondary"]
    assert viz.LAYOUT["hoverlabel"]["bgcolor"] == theme.PALETTE["bg_card"]
    gauge = viz.budget_gauge(1.2, 5.0)
    assert gauge.data[0].gauge.bgcolor == theme.PALETTE["bg_card"]

    ui_files = [root / "app.py"] + sorted((root / "ecopilot" / "ui").glob("*.py"))
    for p in ui_files:
        text = p.read_text(encoding="utf-8")
        assert "use_container_width" not in text, f"Deprecated use_container_width in {p.name}"


def test_all_seven_pages_render_in_dark_theme_without_errors():
    """Verify every EcoPilot page renders cleanly with injected Dark Emerald CSS."""
    from streamlit.testing.v1 import AppTest

    root = Path(__file__).resolve().parents[1]
    at_main = AppTest.from_file(str(root / "app.py"), default_timeout=60).run()
    assert not at_main.exception
    assert [t.value for t in at_main.title] == ["Smart Router"]
    assert any("--eco-emerald" in m.value for m in at_main.markdown)

    for mod_name, expected_title in (
        ("explorer", "EcoExplorer"),
        ("simulator_ui", "EcoSimulator"),
        ("agent_ui", "Adaptive EcoAgent"),
        ("assistant_ui", "Prompt Efficiency Assistant"),
        ("methodology", "Data & Methodology"),
    ):
        script = (
            "from ecopilot.ui.theme import inject_theme\n"
            f"from ecopilot.ui import {mod_name}\n"
            "inject_theme()\n"
            f"{mod_name}.render()\n"
        )
        at = AppTest.from_string(script, default_timeout=60).run()
        assert not at.exception, f"Exception on {mod_name}: {at.exception}"
        assert expected_title in [ti.value for ti in at.title]

        if mod_name == "agent_ui":
            run_btn = [b for b in at.button if "Run the escalation" in b.label][0]
            run_btn.click().run()
            assert not at.exception

    # Home renders hero banner via markdown without st.title
    at_home = AppTest.from_string(
        "from ecopilot.ui.theme import inject_theme\nfrom ecopilot.ui import home\ninject_theme()\nhome.render()\n",
        default_timeout=60,
    ).run()
    assert not at_home.exception
    assert any("eco-hero" in m.value for m in at_home.markdown)


def test_methodology_page_profile_weights_match_engine():
    """Methodology UI must render exact DecisionEngine PRIORITY_PROFILES weights."""
    from streamlit.testing.v1 import AppTest

    at = AppTest.from_string(
        "from ecopilot.ui.theme import inject_theme\nfrom ecopilot.ui import methodology\ninject_theme()\nmethodology.render()\n",
        default_timeout=60,
    ).run()
    assert not at.exception
    md_text = "\n".join(m.value for m in at.markdown)
    for info in PRIORITY_PROFILES.values():
        w = info["weights"]
        expected_row = f"| {info['label']} | {w['impact']:.2f} | {w['quality']:.2f} | {w['latency']:.2f} |"
        assert expected_row in md_text, f"Missing engine profile row: {expected_row}"
    assert "| Green | 0.8 |" not in md_text
    assert "| Quality | 0.25 |" not in md_text


def test_router_landing_polish_presets_empty_input_recovery_and_equivalence(data, engine):
    """Milestone 4.5: verify hero trade-off framing, preset button state sync,
    empty prompt fallback message, zero-eligible constraint recovery, and
    identical DecisionEngine recommendation parity."""
    from streamlit.testing.v1 import AppTest

    app_path = Path(__file__).resolve().parents[1] / "app.py"
    at = AppTest.from_file(str(app_path), default_timeout=60).run()
    assert not at.exception

    # Default coding recommendation must match DecisionEngine identically
    expected = engine.recommend(
        "coding", length="Medium", metric="carbon", profile="green", threshold_ratio=0.9
    )
    assert expected.best is not None
    md_all = "\n".join(m.value for m in at.markdown)
    succ_all = "\n".join(s.value for s in at.success)
    assert "eco-pillar-grid" in md_all
    assert f"Why {expected.best.model} was selected" in md_all
    assert expected.best.model in succ_all

    # Clicking Math quick-preset button updates text area & recommendation
    math_btn = [b for b in at.button if "Math" in b.label][0]
    math_btn.click().run()
    assert not at.exception
    expected_math = engine.recommend(
        "math", length="Medium", metric="carbon", profile="green", threshold_ratio=0.9
    )
    assert expected_math.best is not None
    assert expected_math.best.model in "\n".join(s.value for s in at.success)
    assert "integral" in at.session_state["router_task_text"].lower()

    # Empty/whitespace prompt gives informative fallback guidance without crash
    ta = [t for t in at.text_area if t.key == "router_task_text_input"][0]
    ta.set_value("   ").run()
    assert not at.exception
    assert any("Prompt input is blank" in i.value for i in at.info)

    # Impossible budget shows rejection breakdown and recovery button clears it
    cb_bud = [cb for cb in at.checkbox if cb.label == "Environmental budget cap"][0]
    cb_bud.set_value(True).run()
    num_bud = [n for n in at.number_input if "Max " in n.label][0]
    num_bud.set_value(0.001).run()
    assert not at.exception
    assert len(at.error) >= 1
    assert any("Eliminated candidates by rule" in m.value for m in at.markdown)

    rec_reset = [b for b in at.button if "Clear optional constraints" in b.label][0]
    rec_reset.click().run()
    assert not at.exception
    assert len(at.error) == 0
    assert len(at.success) == 1


def test_router_example_dropdown_all_seven_choices_and_wording(data, engine):
    """Audit remediation regression test: all 7 dropdown choices must work via
    AppTest without StreamlitWidgetAlreadyInstantiatedError, hero wording must
    accurately describe weighted ranking, and no decorative Evaluate button exists."""
    from streamlit.testing.v1 import AppTest
    from ecopilot.ui import router as router_ui

    app_path = Path(__file__).resolve().parents[1] / "app.py"
    at = AppTest.from_file(str(app_path), default_timeout=60).run()
    assert not at.exception

    # Hero framing must describe weighted ranking without unconditional lowest-footprint claims
    md_all = "\n".join(m.value for m in at.markdown)
    assert "lowest-footprint model" not in md_all.lower()
    assert "highest-ranked eligible" in md_all.lower()
    assert "weighting environmental impact, quality, and latency" in md_all.lower()

    # Evaluate & route decorative button must not exist; reactive live evaluation cue must
    assert not any("Evaluate & route" in b.label for b in at.button)
    assert any("Live evaluation active" in c.value for c in at.caption)

    # All 7 example dropdown options must update text area & route cleanly without widget state errors
    examples = list(router_ui.EXAMPLES.items())
    assert len(examples) == 7
    for prompt_text, expected_task_key in examples:
        sb = [s for s in at.selectbox if s.label == "Load example prompt (optional)"][0]
        sb.set_value(prompt_text).run()
        assert not at.exception, f"Dropdown failed on {expected_task_key}: {at.exception}"
        assert at.session_state["router_task_text_input"] == prompt_text
        assert at.session_state["router_task_text"] == prompt_text
        expected = engine.recommend(
            expected_task_key,
            length="Medium",
            metric="carbon",
            profile="green",
            threshold_ratio=0.9,
        )
        assert expected.best is not None
        assert expected.best.model in "\n".join(s.value for s in at.success)

    # Switching back repeatedly after custom edit, empty text, and quick preset works cleanly
    ta = [t for t in at.text_area if t.key == "router_task_text_input"][0]
    ta.set_value("custom unrecognised request").run()
    assert not at.exception
    assert at.session_state["router_preset_select"] == "(custom input)"

    sb = [s for s in at.selectbox if s.label == "Load example prompt (optional)"][0]
    sb.set_value(examples[0][0]).run()
    assert not at.exception
    assert at.session_state["router_task_text_input"] == examples[0][0]

    ta = [t for t in at.text_area if t.key == "router_task_text_input"][0]
    ta.set_value("   ").run()
    assert not at.exception
    assert any("Prompt input is blank" in i.value for i in at.info)

    coding_btn = [b for b in at.button if "Coding" in b.label][0]
    coding_btn.click().run()
    assert not at.exception
    assert at.session_state["router_task_text_input"] == examples[0][0]


def test_phase5_gemini_client_missing_key_timeout_error_invalid_and_success(engine, monkeypatch):
    """Phase 5: verify Gemini client handles missing key, timeouts, HTTP errors,
    invalid payloads, honest provider boundaries, and mocked success offline."""
    import json
    import urllib.error
    from ecopilot import ai
    from ecopilot.engine import confidence

    # Force missing-key state regardless of host env or secrets.toml
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.setattr(ai, "get_gemini_api_key", lambda: None)

    miss_ana = ai.analyze_task_with_gemini("Write unit tests in Python")
    assert miss_ana.status == "missing_key"
    assert miss_ana.task_key == "coding"
    assert "GEMINI_API_KEY" in miss_ana.error_detail

    rec = engine.recommend("coding", length="Medium", metric="carbon", profile="green")
    assert rec.best is not None
    conf = confidence(rec.best, rec, engine.data)
    assert ai.explain_recommendation_with_gemini("Write unit tests", rec, conf).status == "missing_key"
    assert ai.run_prompt_with_gemini("Write unit tests").status == "missing_key"

    # Honest execution boundary checks
    cap_openai = ai.execution_capability_for("o4-mini (high)", "OpenAI", api_configured=True)
    assert not cap_openai.executable
    assert "Benchmark-only" in cap_openai.provider_label
    cap_gem_off = ai.execution_capability_for("Gemini 2.5 Pro (AI Studio)", "Google", api_configured=False)
    assert not cap_gem_off.executable
    cap_gem_on = ai.execution_capability_for("Gemini 2.5 Pro (AI Studio)", "Google", api_configured=True)
    assert cap_gem_on.executable

    # Timeout handling
    def _timeout_post(url, headers, payload, timeout_s):
        raise TimeoutError("timed out")

    t_res = ai.analyze_task_with_gemini(
        "Solve this integral: ∫ x^2 dx", api_key="secret-demo-key", http_post=_timeout_post
    )
    assert t_res.status == "timeout"
    assert t_res.task_key == ai.classify_text("Solve this integral")[0]
    assert "secret-demo-key" not in t_res.error_detail

    # HTTP/network failures never leak API key
    def _http_401(url, headers, payload, timeout_s):
        return 401, '{"error": "unauthorized secret-demo-key"}'

    e_res = ai.call_gemini("hi", api_key="secret-demo-key", http_post=_http_401)
    assert e_res.status == "api_error"
    assert "401" in e_res.error_detail
    assert "secret-demo-key" not in e_res.error_detail

    def _url_err(url, headers, payload, timeout_s):
        raise urllib.error.URLError("connection failed with secret-demo-key")

    u_res = ai.call_gemini("hi", api_key="secret-demo-key", http_post=_url_err)
    assert u_res.status == "api_error"
    assert "secret-demo-key" not in u_res.error_detail

    # Invalid JSON / unexpected schema falls back deterministically
    def _bad_json(url, headers, payload, timeout_s):
        return 200, json.dumps({"candidates": [{"content": {"parts": [{"text": "{not json"}]}}]})

    bad_res = ai.analyze_task_with_gemini("Write SQL query", api_key="k", http_post=_bad_json)
    assert bad_res.status == "invalid_response"
    assert bad_res.task_key == "coding"

    def _bad_enum(url, headers, payload, timeout_s):
        inner = {
            "task_key": "unknown_category",
            "recommended_length": "Medium",
            "recommended_profile": "green",
            "summary": "bad category",
            "requirements": [],
        }
        return 200, json.dumps({"candidates": [{"content": {"parts": [{"text": json.dumps(inner)}]}}]})

    enum_res = ai.analyze_task_with_gemini("Write SQL query", api_key="k", http_post=_bad_enum)
    assert enum_res.status == "invalid_response"
    assert enum_res.task_key == "coding"

    def _oversized_requirements(url, headers, payload, timeout_s):
        inner = {
            "task_key": "coding",
            "recommended_length": "Medium",
            "recommended_profile": "green",
            "summary": "Valid summary.",
            "requirements": ["x" * 161],
            "rationale": "Valid rationale.",
        }
        return 200, json.dumps({"candidates": [{"content": {"parts": [{"text": json.dumps(inner)}]}}]})

    bounded_res = ai.analyze_task_with_gemini(
        "Write SQL query", api_key="k", http_post=_oversized_requirements
    )
    assert bounded_res.status == "invalid_response"
    assert bounded_res.task_key == "coding"

    # Successful mocked Gemini analysis, explanation, and live execution
    seen_headers = []

    def _ok_post(url, headers, payload, timeout_s):
        seen_headers.append((url, headers, payload))
        prompt_sent = payload["contents"][0]["parts"][0]["text"]
        if "Return ONLY a JSON object" in prompt_sent:
            out = json.dumps({
                "task_key": "math",
                "recommended_length": "Long",
                "recommended_profile": "balanced",
                "summary": "Step-by-step symbolic integration.",
                "requirements": ["Show intermediate steps", "Exact math"],
                "rationale": "Requires competition-level symbolic mathematics.",
            })
        elif "Verified DecisionEngine facts" in prompt_sent:
            assert rec.best.model in prompt_sent
            out = f"Selected {rec.best.model} under the active profile weights."
        else:
            out = "Live Gemini output: ∫ x·e^x dx = (x - 1)e^x + C"
        return 200, json.dumps({"candidates": [{"content": {"parts": [{"text": out}]}}]})

    ok_ana = ai.analyze_task_with_gemini("Integrate x*e^x", api_key="demo-hdr-key", http_post=_ok_post)
    assert ok_ana.status == "ok"
    assert ok_ana.task_key == "math"
    assert ok_ana.recommended_length == "Long"
    assert ok_ana.recommended_profile == "balanced"
    assert len(ok_ana.requirements) == 2
    assert "demo-hdr-key" not in seen_headers[0][0]
    assert seen_headers[0][1]["x-goog-api-key"] == "demo-hdr-key"

    ok_exp = ai.explain_recommendation_with_gemini("Integrate x*e^x", rec, conf, api_key="demo-hdr-key", http_post=_ok_post)
    assert ok_exp.status == "ok"
    assert rec.best.model in ok_exp.text

    ok_run = ai.run_prompt_with_gemini("Integrate x*e^x", api_key="demo-hdr-key", http_post=_ok_post)
    assert ok_run.status == "ok"
    assert "(x - 1)e^x" in ok_run.text


def test_router_phase5_ai_ui_missing_key_and_mocked_flow(engine, monkeypatch):
    """Phase 5 Streamlit AppTest: AI controls degrade cleanly without key and work
    end-to-end with mocked Gemini REST responses while preserving DecisionEngine."""
    import json
    from streamlit.testing.v1 import AppTest
    from ecopilot import ai

    app_path = Path(__file__).resolve().parents[1] / "app.py"

    # 1. Missing API key shows clean warnings without crashing or breaking routing
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.setattr(ai, "get_gemini_api_key", lambda: None)

    at = AppTest.from_file(str(app_path), default_timeout=60).run()
    assert not at.exception
    assert len(at.success) == 1

    [b for b in at.button if "Analyze task with Gemini AI" in b.label][0].click().run()
    assert not at.exception
    assert any("GEMINI_API_KEY" in w.value for w in at.warning)
    assert len(at.success) == 1

    [b for b in at.button if "Explain recommendation with Gemini AI" in b.label][0].click().run()
    assert not at.exception
    assert len(at.warning) >= 1

    # 2. Mocked configured API key runs analysis -> updates DecisionEngine -> explains -> executes
    monkeypatch.setattr(ai, "get_gemini_api_key", lambda: "mock-key-123")

    def _mock_http_post(url, headers, payload, timeout_s):
        prompt_sent = payload["contents"][0]["parts"][0]["text"]
        if "Return ONLY a JSON object" in prompt_sent:
            out = json.dumps({
                "task_key": "math",
                "recommended_length": "Long",
                "recommended_profile": "balanced",
                "summary": "Symbolic calculus derivation.",
                "requirements": ["Show steps"],
                "rationale": "Maps cleanly to mathematics benchmarks.",
            })
        elif "Verified DecisionEngine facts" in prompt_sent:
            out = "Chosen by DecisionEngine balancing quality, environmental impact, and latency."
        else:
            out = "Mocked Gemini answer for calculus prompt."
        return 200, json.dumps({"candidates": [{"content": {"parts": [{"text": out}]}}]})

    monkeypatch.setattr(ai, "_default_http_post", _mock_http_post)

    at_ok = AppTest.from_file(str(app_path), default_timeout=60).run()
    assert not at_ok.exception
    [b for b in at_ok.button if "Analyze task with Gemini AI" in b.label][0].click().run()
    assert not at_ok.exception
    assert len(at_ok.success) == 1

    expected_math = engine.recommend(
        "math", length="Long", metric="carbon", profile="balanced", threshold_ratio=0.9
    )
    assert expected_math.best is not None
    assert expected_math.best.model in "\n".join(s.value for s in at_ok.success)
    assert "Symbolic calculus derivation." in "\n".join(m.value for m in at_ok.markdown)

    [b for b in at_ok.button if "Explain recommendation with Gemini AI" in b.label][0].click().run()
    assert not at_ok.exception
    assert any("Chosen by DecisionEngine" in i.value for i in at_ok.info)

    [b for b in at_ok.button if "Run prompt via Gemini" in b.label][0].click().run()
    assert not at_ok.exception
    assert "Mocked Gemini answer for calculus prompt." in "\n".join(m.value for m in at_ok.markdown)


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


def test_simulator_daily_monthly_annual_hand_calculated_and_uncertainty():
    """Verify independent hand calculations for multi-horizon volumes and
    partition-invariant within-model / distinct-model quadrature uncertainty."""
    raw = _analytical_fixture_df().copy()
    # Add GPQA Diamond scores so coding (LiveCodeBench) and reasoning (GPQA) route to distinct models
    raw["GPQA Diamond (Scientific Reasoning)"] = np.nan
    raw.loc[raw["Model"] == "M1", "GPQA Diamond (Scientific Reasoning)"] = 92.0  # c=1.0, c_std=0.1
    raw.loc[raw["Model"] == "M2", "GPQA Diamond (Scientific Reasoning)"] = 70.0  # c=3.0, c_std=0.2
    raw.loc[raw["Model"] == "M3", "GPQA Diamond (Scientific Reasoning)"] = 80.0

    eco = EcoData(raw, Path("sim_math.csv"))
    eng = DecisionEngine(eco)

    lines_split = [
        simulator.TaskLine("coding", 0.60, "Medium"),     # cons@90% -> M2 (c=3.0, s=0.2); aggr@70% -> M1
        simulator.TaskLine("reasoning", 0.40, "Medium"),  # both -> M1 (c=1.0, s=0.1)
    ]
    res = simulator.simulate(
        eco, eng,
        requests_per_day=1000.0,
        operating_days_per_month=20.0,
        lines=lines_split,
        current_model="M2",
        conservative=0.90,
        aggressive=0.70,
    )
    cur, cons, aggr = res

    # Horizon volumes: 1,000/day * 20 days/mo = 20,000/mo -> 240,000/year
    assert cur.daily_queries == pytest.approx(1000.0)
    assert cur.monthly_queries == pytest.approx(20_000.0)
    assert cur.annual_queries == pytest.approx(240_000.0)

    # Current = 100% on M2 (c=3.0 g, c_std=0.2 g, e=12.0 Wh, w=30.0 mL)
    assert cur.daily_carbon_kg == pytest.approx(1000 * 3.0 / 1000.0)          # 3.0 kg
    assert cur.monthly_carbon_kg == pytest.approx(20_000 * 3.0 / 1000.0)     # 60.0 kg
    assert cur.annual_carbon_kg == pytest.approx(240_000 * 3.0 / 1000.0)     # 720.0 kg
    assert cur.daily_energy_kwh == pytest.approx(1000 * 12.0 / 1000.0)       # 12.0 kWh
    assert cur.monthly_energy_kwh == pytest.approx(240.0)
    assert cur.annual_energy_kwh == pytest.approx(2880.0)
    assert cur.daily_water_l == pytest.approx(30.0)
    assert cur.monthly_water_l == pytest.approx(600.0)
    assert cur.annual_water_l == pytest.approx(7200.0)

    # Partition invariance: both tasks use M2, so grouped std == 240,000 * 0.2 / 1000 = 48.0 kg
    assert cur.annual_carbon_std_kg == pytest.approx(48.0)
    assert cur.monthly_carbon_std_kg == pytest.approx(4.0)
    assert cur.daily_carbon_std_kg == pytest.approx(0.2)
    assert cur.annual_carbon_std_systematic_kg == pytest.approx(48.0)

    # Conservative allocates 60% coding -> M2 (q=80 >= 0.9*85=76.5) and 40% reasoning -> M1 (q=92)
    # n_coding = 144,000, n_reason = 96,000
    assert cons.allocation["coding"] == "M2"
    assert cons.allocation["reasoning"] == "M1"
    expected_cons_c = (144_000 * 3.0 + 96_000 * 1.0) / 1000.0   # 432 + 96 = 528.0 kg
    assert cons.annual_carbon_kg == pytest.approx(expected_cons_c)
    u_m2 = 144_000 * 0.2 / 1000.0   # 28.8 kg
    u_m1 = 96_000 * 0.1 / 1000.0    # 9.6 kg
    assert cons.annual_carbon_std_kg == pytest.approx(np.hypot(u_m2, u_m1))
    assert cons.annual_carbon_std_systematic_kg == pytest.approx(u_m2 + u_m1)

    # Aggressive @70% allocates BOTH tasks -> M1 (60 >= 59.5 and 92) -> grouped std == 240,000 * 0.1 / 1000 = 24.0 kg
    assert aggr.allocation == {"coding": "M1", "reasoning": "M1"}
    assert aggr.annual_carbon_kg == pytest.approx(240.0)
    assert aggr.annual_carbon_std_kg == pytest.approx(24.0)
    assert aggr.formulas and aggr.assumptions


def test_simulator_missing_impact_and_partial_coverage_never_zero():
    """Zero-coverage metrics must return NaN (never 0.0) and partial coverage must warn."""
    raw = _mini_raw_df().copy()
    # Model-PartialWater has carbon/energy, but missing water and missing energy std
    partial = raw.iloc[[0]].copy()
    partial["Model"] = "Model-PartialWater"
    partial["Mean Combined Water (Site & Source, mL)"] = np.nan
    partial["Std Combined Water (Site & Source, mL)"] = np.nan
    partial["Std Combined Energy (Wh)"] = np.nan
    combined = pd.concat([raw, partial], ignore_index=True)

    eco = EcoData(combined, Path("sim_missing.csv"))
    eng = DecisionEngine(eco)

    # 1) All workload on Model-MissingImpact -> all totals NaN, coverage = 0.0
    res_miss = simulator.simulate(
        eco, eng,
        requests_per_day=500,
        operating_days_per_month=20,
        lines=[simulator.TaskLine("coding", 1.0, "Medium")],
        current_model="Model-MissingImpact",
    )
    cur_miss, cons_miss, _ = res_miss
    assert cur_miss.carbon_coverage == 0.0
    assert cur_miss.energy_coverage == 0.0
    assert cur_miss.water_coverage == 0.0
    assert np.isnan(cur_miss.annual_carbon_kg)
    assert np.isnan(cur_miss.monthly_carbon_kg)
    assert np.isnan(cur_miss.daily_carbon_kg)
    assert np.isnan(cur_miss.annual_carbon_std_kg)
    sv = simulator.savings_vs_current(cur_miss, cons_miss)
    assert np.isnan(sv["carbon"])
    assert simulator.carbon_equivalents(cur_miss.annual_carbon_kg) == []

    # 2) Zero carbon baseline is rejected as non-positive -> treated as missing, not 0.0 kg!
    res_zero = simulator.simulate(
        eco, eng,
        requests_per_day=500,
        operating_days_per_month=20,
        lines=[simulator.TaskLine("coding", 1.0, "Medium")],
        current_model="Model-ZeroCarbon",
    )
    assert np.isnan(res_zero[0].annual_carbon_kg)
    assert res_zero[1].allocation["coding"] != "Model-ZeroCarbon"

    # 3) Partial workload coverage: Model-PartialWater -> carbon=100%, water=0% (NaN)
    res_part = simulator.simulate(
        eco, eng,
        requests_per_day=500,
        operating_days_per_month=20,
        lines=[simulator.TaskLine("coding", 1.0, "Medium")],
        current_model="Model-PartialWater",
    )
    p_cur = res_part[0]
    assert p_cur.carbon_coverage == pytest.approx(1.0)
    assert p_cur.water_coverage == pytest.approx(0.0)
    assert np.isnan(p_cur.annual_water_l)
    assert np.isnan(p_cur.annual_energy_std_kwh)
    assert any("missing or non-positive water" in w for w in p_cur.warnings)

    # 4) Mixed 50% valid + 50% missing water -> 50% water coverage & explicit partial-coverage warning
    res_half = simulator.simulate(
        eco, eng,
        requests_per_day=500,
        operating_days_per_month=20,
        lines=[simulator.TaskLine("coding", 0.5, "Medium"),
               simulator.TaskLine("general", 0.5, "Medium")],
        current_model="Model-PartialWater",
    )
    h_cur = res_half[0]
    assert h_cur.water_coverage == 0.0
    # Route coding -> Model-Clean (water=5 mL) and mock partial by routing general to Model-PartialWater directly via _project:
    sc_mixed = simulator.ScenarioResult(
        name="Mixed", quality_bar=None,
        allocation={"coding": "Model-Clean", "general": "Model-PartialWater"},
        daily_queries=500.0, monthly_queries=10_000.0, annual_queries=120_000.0,
        operating_days_per_month=20.0,
    )
    simulator._project(eco, sc_mixed, [
        simulator.TaskLine("coding", 0.5, "Medium"),
        simulator.TaskLine("general", 0.5, "Medium"),
    ])
    assert sc_mixed.water_coverage == pytest.approx(0.5)
    assert sc_mixed.annual_water_l == pytest.approx(120_000 * 0.5 * 5.0 / 1000.0)
    assert any("Partial water data coverage (50%" in w for w in sc_mixed.warnings)


def test_simulator_constraints_validation_and_ui_import(data, engine):
    """Verify backward-compatible volume_per_month cadence, engine constraints,
    input validation errors, and clean UI module import."""
    import ecopilot.ui.simulator_ui  # noqa: F401
    from ecopilot import viz

    lines = [
        simulator.TaskLine("coding", 2.0, "Medium"),   # unnormalised shares (sum=4.0)
        simulator.TaskLine("general", 2.0, "Short"),
    ]
    res = simulator.simulate(
        data, engine,
        volume_per_month=22_000,
        operating_days_per_month=22.0,
        lines=lines,
        current_model=data.models()[0],
        max_ttft_s=15.0,
    )
    cur, cons, aggr = res
    assert cur.daily_queries == pytest.approx(1000.0)
    assert cur.monthly_queries == pytest.approx(22_000.0)
    assert cur.annual_queries == pytest.approx(264_000.0)
    assert any("normalised to 100%" in w for w in cur.warnings)

    # Scenario chart helper handles small daily values and NaN safely
    fig = viz.scenario_bars(res, "daily_carbon_kg", "Daily carbon emissions", "kg CO₂e")
    assert fig.data

    # Invalid arguments raise explicit ValueError
    with pytest.raises(ValueError):
        simulator.simulate(data, engine, requests_per_day=0, lines=lines, current_model=data.models()[0])
    with pytest.raises(ValueError):
        simulator.simulate(data, engine, requests_per_day=100, operating_days_per_month=32, lines=lines, current_model=data.models()[0])
    with pytest.raises(ValueError):
        simulator.simulate(data, engine, requests_per_day=100, lines=[], current_model=data.models()[0])
    with pytest.raises(ValueError):
        simulator.simulate(data, engine, requests_per_day=100, lines=lines, current_model=data.models()[0], metric="bad_metric")


def test_simulator_coverage_aware_savings_high1():
    """Asymmetric or mismatched-subset coverage must return NaN rather than distorted % savings."""
    base = {
        "SnapshotDate": "2026-10-15",
        "API ID": "cov-api",
        "Company": "TestCo",
        "Size": "Medium",
        "Hardware": "DGX A100",
        "Host": "Azure",
        "ContextWindow": "128k",
        "Query Length": 1000,
        "MedianTokens/s": 100.0,
        "First AnswerToken (s)": 1.0,
        "CIF": 0.25,
    }
    rows = [
        # OptFull has full C/E/W across Short & Medium (c=1.0, e=4.0, w=10.0 at Medium; c=2.0, e=8.0, w=20.0 at Short)
        {**base, "Model": "OptFull", "length": "Medium", "LiveCodeBench (Coding)": 90.0,
         "Mean Combined Carbon (gCO2e)": 1.0, "Std Combined Carbon (gCO2e)": 0.1,
         "Mean Combined Energy (Wh)": 4.0, "Std Combined Energy (Wh)": 0.4,
         "Mean Combined Water (Site & Source, mL)": 10.0, "Std Combined Water (Site & Source, mL)": 1.0},
        {**base, "Model": "OptFull", "length": "Short", "Query Length": 300,
         "Artificial Analysis Intelligence Index": 80.0,
         "Mean Combined Carbon (gCO2e)": 2.0, "Std Combined Carbon (gCO2e)": 0.2,
         "Mean Combined Energy (Wh)": 8.0, "Std Combined Energy (Wh)": 0.8,
         "Mean Combined Water (Site & Source, mL)": 20.0, "Std Combined Water (Site & Source, mL)": 2.0},
        # MissAllThreeAtShort misses Carbon, Energy, and Water at Short (so 50% coverage overall)
        {**base, "Model": "MissShort", "length": "Medium", "LiveCodeBench (Coding)": 80.0,
         "Mean Combined Carbon (gCO2e)": 4.0, "Std Combined Carbon (gCO2e)": 0.4,
         "Mean Combined Energy (Wh)": 16.0, "Std Combined Energy (Wh)": 1.6,
         "Mean Combined Water (Site & Source, mL)": 40.0, "Std Combined Water (Site & Source, mL)": 4.0},
        {**base, "Model": "MissShort", "length": "Short", "Query Length": 300,
         "Artificial Analysis Intelligence Index": 75.0,
         "Mean Combined Carbon (gCO2e)": np.nan, "Std Combined Carbon (gCO2e)": np.nan,
         "Mean Combined Energy (Wh)": np.nan, "Std Combined Energy (Wh)": np.nan,
         "Mean Combined Water (Site & Source, mL)": np.nan, "Std Combined Water (Site & Source, mL)": np.nan},
        # CurPartialE_W has Carbon at Short (4.0) so Carbon=100%, but misses Energy & Water at Short (E=50%, W=50%)
        {**base, "Model": "CurPartEW", "length": "Medium", "LiveCodeBench (Coding)": 85.0,
         "Mean Combined Carbon (gCO2e)": 2.0, "Std Combined Carbon (gCO2e)": 0.2,
         "Mean Combined Energy (Wh)": 8.0, "Std Combined Energy (Wh)": 0.8,
         "Mean Combined Water (Site & Source, mL)": 20.0, "Std Combined Water (Site & Source, mL)": 2.0},
        {**base, "Model": "CurPartEW", "length": "Short", "Query Length": 300,
         "Artificial Analysis Intelligence Index": 78.0,
         "Mean Combined Carbon (gCO2e)": 4.0, "Std Combined Carbon (gCO2e)": 0.4,
         "Mean Combined Energy (Wh)": np.nan, "Std Combined Energy (Wh)": np.nan,
         "Mean Combined Water (Site & Source, mL)": np.nan, "Std Combined Water (Site & Source, mL)": np.nan},
        # AltMissMed misses Carbon & Energy at Medium while CurMissShort misses Carbon & Energy at Short (50% vs 50%, disjoint!)
        {**base, "Model": "MissMed", "length": "Medium", "LiveCodeBench (Coding)": 80.0,
         "Mean Combined Carbon (gCO2e)": np.nan, "Std Combined Carbon (gCO2e)": np.nan,
         "Mean Combined Energy (Wh)": np.nan, "Std Combined Energy (Wh)": np.nan,
         "Mean Combined Water (Site & Source, mL)": 5.0, "Std Combined Water (Site & Source, mL)": 0.5},
        {**base, "Model": "MissMed", "length": "Short", "Query Length": 300,
         "Artificial Analysis Intelligence Index": 75.0,
         "Mean Combined Carbon (gCO2e)": 1.0, "Std Combined Carbon (gCO2e)": 0.1,
         "Mean Combined Energy (Wh)": 4.0, "Std Combined Energy (Wh)": 0.4,
         "Mean Combined Water (Site & Source, mL)": 10.0, "Std Combined Water (Site & Source, mL)": 1.0},
    ]
    eco = EcoData(pd.DataFrame(rows), Path("cov_test.csv"))
    eng = DecisionEngine(eco)
    lines = [
        simulator.TaskLine("coding", 0.5, "Medium"),
        simulator.TaskLine("general", 0.5, "Short"),
    ]

    # Case A: Asymmetric Carbon (50% vs 100%), Energy (50% vs 100%), Water (50% vs 100%)
    res_a = simulator.simulate(eco, eng, requests_per_day=100, operating_days_per_month=20,
                               lines=lines, current_model="MissShort")
    sv_a = simulator.savings_vs_current(res_a[0], res_a[1])
    assert np.isnan(sv_a["carbon"])
    assert np.isnan(sv_a["energy"])
    assert np.isnan(sv_a["water"])

    # Case B: Carbon coverage matches (100% vs 100% -> valid saving!), Energy & Water asymmetric (50% vs 100% -> NaN!)
    res_b = simulator.simulate(eco, eng, requests_per_day=100, operating_days_per_month=20,
                               lines=lines, current_model="CurPartEW")
    sv_b = simulator.savings_vs_current(res_b[0], res_b[1])
    # CurPartEW carbon: avg(2,4)=3.0; OptFull carbon: avg(1,2)=1.5 -> (3.0 - 1.5)/3.0 = 50%
    assert sv_b["carbon"] == pytest.approx(0.50)
    assert np.isnan(sv_b["energy"])
    assert np.isnan(sv_b["water"])

    # Case C: Equal 50% vs 50% coverage on DISJOINT tasks (Medium vs Short) -> must still return NaN!
    sc_cur_c = simulator.ScenarioResult(
        name="CurDisjoint", quality_bar=None,
        allocation={"coding": "MissShort", "general": "MissShort"},
        daily_queries=100, monthly_queries=2000, annual_queries=24000, operating_days_per_month=20,
    )
    sc_oth_c = simulator.ScenarioResult(
        name="OthDisjoint", quality_bar=None,
        allocation={"coding": "MissMed", "general": "MissMed"},
        daily_queries=100, monthly_queries=2000, annual_queries=24000, operating_days_per_month=20,
    )
    simulator._project(eco, sc_cur_c, lines)
    simulator._project(eco, sc_oth_c, lines)
    sv_c = simulator.savings_vs_current(sc_cur_c, sc_oth_c)
    assert sc_cur_c.carbon_coverage == pytest.approx(0.5)
    assert sc_oth_c.carbon_coverage == pytest.approx(0.5)
    assert np.isnan(sv_c["carbon"])
    assert np.isnan(sv_c["energy"])

    # Case D: Matching partial 50% coverage on the SAME subset (MissShort vs CurPartEW on energy & water) -> valid!
    sv_d = simulator.savings_vs_current(res_a[0], res_b[0])
    # Energy Medium: MissShort=16, CurPartEW=8 -> (16 - 8)/16 = 0.5; Water Medium: 40 -> 20 = 0.5; Carbon unequal (0.5 vs 1.0) -> NaN
    assert np.isnan(sv_d["carbon"])
    assert sv_d["energy"] == pytest.approx(0.50)
    assert sv_d["water"] == pytest.approx(0.50)


def test_simulator_duplicate_task_keys_extreme_overflow_and_tiny_volumes():
    """Verify MED-2 (duplicate task_key across lengths), LOW-1 (overflow guard),
    and LOW-2 (tiny fractional query volume formatting)."""
    base = {
        "SnapshotDate": "2026-10-15",
        "API ID": "dup-api",
        "Company": "TestCo",
        "Size": "Small",
        "Hardware": "DGX A100",
        "Host": "Azure",
        "ContextWindow": "128k",
        "MedianTokens/s": 100.0,
        "First AnswerToken (s)": 1.0,
        "CIF": 0.25,
    }
    # M_Short wins coding at Short (c=0.5, q=90); M_XLong wins coding at Extra Long (c=5.0, q=90)
    rows = [
        {**base, "Model": "M_Short", "length": "Short", "Query Length": 300,
         "LiveCodeBench (Coding)": 90.0, "Mean Combined Carbon (gCO2e)": 0.5, "Std Combined Carbon (gCO2e)": 0.05,
         "Mean Combined Energy (Wh)": 2.0, "Std Combined Energy (Wh)": 0.2,
         "Mean Combined Water (Site & Source, mL)": 5.0, "Std Combined Water (Site & Source, mL)": 0.5},
        {**base, "Model": "M_Short", "length": "Extra Long", "Query Length": 2000,
         "LiveCodeBench (Coding)": 70.0, "Mean Combined Carbon (gCO2e)": 10.0, "Std Combined Carbon (gCO2e)": 1.0,
         "Mean Combined Energy (Wh)": 40.0, "Std Combined Energy (Wh)": 4.0,
         "Mean Combined Water (Site & Source, mL)": 100.0, "Std Combined Water (Site & Source, mL)": 10.0},
        {**base, "Model": "M_XLong", "length": "Short", "Query Length": 300,
         "LiveCodeBench (Coding)": 70.0, "Mean Combined Carbon (gCO2e)": 2.0, "Std Combined Carbon (gCO2e)": 0.2,
         "Mean Combined Energy (Wh)": 8.0, "Std Combined Energy (Wh)": 0.8,
         "Mean Combined Water (Site & Source, mL)": 20.0, "Std Combined Water (Site & Source, mL)": 2.0},
        {**base, "Model": "M_XLong", "length": "Extra Long", "Query Length": 2000,
         "LiveCodeBench (Coding)": 90.0, "Mean Combined Carbon (gCO2e)": 5.0, "Std Combined Carbon (gCO2e)": 0.5,
         "Mean Combined Energy (Wh)": 20.0, "Std Combined Energy (Wh)": 2.0,
         "Mean Combined Water (Site & Source, mL)": 50.0, "Std Combined Water (Site & Source, mL)": 5.0},
    ]
    eco = EcoData(pd.DataFrame(rows), Path("dup_task.csv"))
    eng = DecisionEngine(eco)

    dup_lines = [
        simulator.TaskLine("coding", 0.5, "Short"),
        simulator.TaskLine("coding", 0.5, "Extra Long"),
    ]
    res = simulator.simulate(
        eco, eng,
        requests_per_day=100,
        operating_days_per_month=20,
        lines=dup_lines,
        current_model="M_XLong",
        conservative=0.95,
        aggressive=0.85,
    )
    cons = res[1]
    assert cons.allocation == {"coding (Short)": "M_Short", "coding (Extra Long)": "M_XLong"}
    assert cons.line_allocations == ["M_Short", "M_XLong"]
    assert list(cons.trace["model"]) == ["M_Short", "M_XLong"]
    # 100/day * 20 days * 12 = 24,000/yr -> 12,000 Short (0.5 g) + 12,000 Extra Long (5.0 g) = 6 + 60 = 66.0 kg
    assert cons.annual_carbon_kg == pytest.approx(66.0)

    # LOW-1: Extreme finite volumes exceeding float range raise clean ValueError (never OverflowError)
    with pytest.raises(ValueError, match="finite floating-point range"):
        simulator.simulate(
            eco, eng, requests_per_day=1e308, operating_days_per_month=30,
            lines=[simulator.TaskLine("coding", 1.0, "Short")], current_model="M_Short",
        )
    with pytest.raises(ValueError, match="finite floating-point range"):
        simulator.simulate(
            eco, eng, volume_per_month=1e308, operating_days_per_month=20,
            lines=[simulator.TaskLine("coding", 1.0, "Short")], current_model="M_Short",
        )

    # LOW-2: Tiny fractional daily volume does not falsely round to 0
    tiny_lines = [
        simulator.TaskLine("coding", 1 / 3, "Short"),
        simulator.TaskLine("coding", 2 / 3, "Extra Long"),
    ]
    res_tiny = simulator.simulate(
        eco, eng, requests_per_day=1.0, operating_days_per_month=1.0,
        lines=tiny_lines, current_model="M_Short",
    )
    assert list(res_tiny[0].trace["queries / day"]) == [0.33, 0.67]
    assert all(q > 0 for q in res_tiny[0].trace["queries / day"])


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

