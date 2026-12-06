"""Data & Methodology — validation, provenance, and the exact formulas."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from .. import viz
from ..engine import PRIORITY_PROFILES
from ..tasks import TASKS, TASK_ORDER
from .components import data_banner, status_chip
from .state import get_data


def render() -> None:
    data = get_data()
    if data is None:
        st.stop()

    st.title("Data & Methodology")
    st.caption("EcoPilot validates the dataset before trusting it, and every "
               "number can be traced to its source. This page is the "
               "audit trail.")
    data_banner(data)

    rep = data.validation
    p = data.provenance

    # ---- provenance -----------------------------------------------------------
    st.markdown("### Provenance")
    left, right = st.columns(2)
    left.markdown(f"""
- **File**: `{p.file_name}`
- **Rows × columns**: {p.rows:,} × {p.columns}
- **Snapshots**: {p.n_snapshots} ({p.snapshot_min} → {p.snapshot_max})
- **Models / providers**: {p.n_models} / {p.n_providers}
""")
    right.markdown(f"""
- **Scenario used**: {p.scenario}
- **Measurement status**: {p.measurement}
- **Snapshot rule**: each model uses its own latest snapshot (the global latest date may be incomplete)
- **Imputation**: none, ever
""")
    # the synthetic-fallback note is already shown by the banner at the top

    # ---- validation checks --------------------------------------------------------
    st.markdown("### Validation checks")
    rows = [{"check": c["check"],
             "status": status_chip(c["status"]),
             "detail": c["detail"]} for c in rep.checks]
    st.write(pd.DataFrame(rows).to_html(escape=False, index=False,
                                          classes="eco-audit-table"),
             unsafe_allow_html=True)

    # ---- schema ---------------------------------------------------------------
    if rep.schema_rows is not None:
        st.markdown("### Schema resolution by column family")
        st.caption("How the 7 documented families map onto the file. "
                   "Unresolved fields are excluded from calculations, never "
                   "guessed.")
        st.dataframe(rep.schema_rows, width="stretch", hide_index=True)

    # ---- benchmark coverage -------------------------------------------------------
    if rep.benchmark_coverage is not None:
        st.markdown("### Benchmark coverage by task")
        fig = viz.benchmark_coverage_bars(rep.benchmark_coverage)
        st.plotly_chart(fig, width="stretch")
        st.caption("Tasks map to ONE benchmark (priority order, first with "
                   "≥50% coverage). A model without that score is excluded "
                   "from the task — never imputed.")
        cov = rep.benchmark_coverage
        for task_key in TASK_ORDER:
            task = TASKS[task_key]
            sub = cov[cov["task"] == task.label]
            if not sub.empty:
                best = sub.loc[sub["% models scored"].idxmax()]
                st.markdown(
                    f"- **{task.label}** → `{best['benchmark']}` "
                    f"({best['% models scored']:.0f}% of models scored)")

    # ---- snapshot completeness -------------------------------------------------------
    if rep.snapshot_completeness is not None:
        st.markdown("### Snapshot completeness over time")
        st.caption("Why we never blindly use the latest date: availability "
                   "varies as models launch and retire.")
        st.plotly_chart(viz.snapshot_completeness(rep.snapshot_completeness),
                        width="stretch")

    if rep.missing_core is not None:
        st.markdown("### Missing values in core fields")
        st.dataframe(rep.missing_core, width="stretch",
                     hide_index=True)

    st.divider()

    # ---- methodology ---------------------------------------------------------------
    st.markdown("### Methodology")

    profile_rows = "\n".join(
        f"| {info['label']} | {info['weights']['impact']:.2f} | "
        f"{info['weights']['quality']:.2f} | {info['weights']['latency']:.2f} |"
        for info in PRIORITY_PROFILES.values()
    )

    st.markdown(f"""
#### 1. Two-stage, quality-constrained selection

**Stage 1 — filter.** All models → drop those without the task's benchmark
(never imputed) → drop those below the quality bar (a share of the best
available score, or an absolute floor) → drop those with missing or
non-positive environmental impact (never treated as zero) → drop those
violating optional latency (`max_ttft_s`) or environmental budget (`max_impact`)
limits. What remains is *eligible*.

**Stage 2 — rank.** Eligible models are scored under your priority profile
(or optional normalised custom weights):

| Profile | impact | quality | latency |
|---|---|---|---|
{profile_rows}

Impact is **log-normalised** (per-query impacts span an order of magnitude;
raw min-max would let one extreme outlier flatten the differences between
efficient models). Latency is capped at 30s for normalisation. Quality cannot
buy impact: it is a gate, not a currency.

#### 2. Two baselines, not one

- **Quality baseline** — the highest-scoring eligible model: what could I save versus the strongest option?
- **Current deployment baseline** — the model you say you use: what could I save versus my actual setup?

#### 3. Data confidence

Each recommendation carries a confidence badge built from:
- **coverage** (50%) — share of required metrics present for the model
- **uncertainty** (30%) — the Std columns reported in the dataset, as a relative value (Std/Mean of the chosen metric)
- **recency** (20%) — the age of the model's snapshot vs the file's latest date

High ≥ 0.80 · Medium ≥ 0.55 · otherwise Low. Caveats and methodology era-shift warnings are printed next to every recommendation.

#### 4. No double counting

The dataset's per-query carbon already includes each host's grid carbon intensity (CIF). The cross-check `carbon ≈ energy × CIF` is part of validation, and EcoPilot never multiplies by a grid factor again.

#### 5. Projections

Monthly queries = daily requests × operating days/month (or explicit monthly volume); annual queries = monthly × 12. Projected totals sum `queries × task share × per-query impact` (Combined scenario) at each task's output length using each model's latest snapshot, tracking metric coverage explicitly (returning `NaN` rather than `0` when uncovered). Within-model systematic uncertainty scales linearly across queries and combines across distinct models in quadrature (alongside a fully correlated systematic upper bound). These are modelled projections, not metered measurements.
""")

    st.markdown("#### Limitations we state out loud")
    st.markdown("""
- Environmental values are **modelled estimates** from the dataset, not metered measurements; the Combined scenario is a 50/50 Min-Max blend.
- Benchmark scores measure capability on public tasks, not on your exact workload; the quality bar is a proxy you control.
- Latency (time to first token) includes the thinking phase of reasoning models and varies by provider load.
- The Prompt Assistant estimates tokens with a ~4 characters/token heuristic and never claims carbon savings from rewrites.
""")
