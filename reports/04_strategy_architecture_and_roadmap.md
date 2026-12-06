# 04 — Strategy, Recommended Architecture, Roadmap & Differentiators

**Stage 2 Strategy Proposal** (No application code modified yet — awaiting user confirmation to proceed to Stage 3).

---

## 1. Technical Risks & Mitigations

| Risk | Severity | Evidence / Cause | Concrete Mitigation |
|---|---|---|---|
| **R1. Broken Schema on Real CSV** | **Critical** | Existing `schema.py` fails on `42/110` fields, disabling Coding, Reasoning, and Math tasks on `master_environmental_dataset.csv`. | Update `schema.py` candidate lists to match all exact 109 real CSV headers (while keeping backward compatibility with `synthetic_environmental_dataset.csv`), parse `'--'` and Unicode `'−'`, and verify `109/109` resolution. |
| **R2. Python Environment Missing Runtime Packages** | **Critical** | Default `python` is MS Store stub; Spyder Python 3.8.10 has `pandas`/`numpy` only (no `streamlit`, `plotly`, `pytest`). | Provision/identify a Python 3.10+ environment (or install packages into a local `.venv`) before Stage 3/5 testing and live demo. |
| **R3. Duplicate `(Model, SnapshotDate, length)` Rows** | **High** | `519` duplicate rows from `DeepSeek R1/V3` (`128k` vs `64k` `ContextWindow`). | Deterministically disambiguate duplicates in `data.py` (e.g., keep largest `ContextWindow` or disambiguate label) and document the rule in Data & Methodology. |
| **R4. `Intelligence Index` Version Drift Across Snapshots** | **High** | `GPT-5.1 (high)` (`2025-11`) scores `70` while `GPT-5 (high)` (`2026-11`) scores `45` despite `85%` GPQA/LiveCodeBench. | Prefer task-specific single benchmarks (`GPQA`, `LiveCodeBench`, `AIME 2025`, `IFBench`, `AA-LCR`, `𝜏²-Bench Telecom`), add a snapshot-age / cross-era warning on `Intelligence Index`, and test same-snapshot vs latest-snapshot consistency. |
| **R5. Profile Weight Mismatch vs Spec** | **Medium** | Existing `engine.py` uses `80/10/10`, `50/30/20`, `25/65/10`; Master Prompt specifies `70/20/10`, `40/40/20`, `20/70/10` (configurable). | Align default profile weights to `70/20/10`, `40/40/20`, `20/70/10` and expose configurable weights / optional environmental budget constraint. |
| **R6. Light-Theme UI vs Dark-Theme Requirement** | **Medium** | Existing `viz.py` (`plotly_white`) and `components.py` (`#ffffff`) use light styling; Master Prompt requests a **dark theme with restrained green accents**. | Configure `.streamlit/config.toml` + custom dark CSS tokens (`#0b1412` / `#111d1a` surfaces, `#10b981` restrained emerald accent) and update `viz.py` to dark Plotly layout. |

---

## 2. Recommended Architecture

Keep the existing clean modular Python + Streamlit architecture (`ecopilot/` core + `ecopilot/ui/` views) and enrich the shared optimization/analytics layer so **all experiences share ONE validated engine**:

```text
EcoPilot/
├── app.py                        # Dark theme, Smart Router as primary landing page
├── .streamlit/config.toml        # Restrained dark-emerald theme config
├── data/
│   └── master_environmental_dataset.csv  (59,926 x 109)
├── ecopilot/
│   ├── schema.py                 # Fix: 109/109 real CSV column resolution + synthetic compat
│   ├── data.py                   # Clean '--' / '−', deterministic duplicate resolution, reliability metadata
│   ├── tasks.py                  # 7 tasks mapped to high-coverage primary benchmarks
│   ├── engine.py                 # Two-stage router (70/20/10, 40/40/20, 20/70/10) + env budget + confidence
│   ├── pareto.py                 # Pareto frontier, dominators, Quality Premium, Substitution Analysis
│   ├── analytics.py     [NEW]    # Sensitivity analysis + Automatic Insight Discovery (5+ ranked findings)
│   ├── simulator.py              # Requests/day + operating days + monthly/annual + traceable formulas
│   ├── agent.py                  # Budgeted validation-gated escalation simulation
│   ├── prompt_assistant.py       # Verbosity/filler audit + output-length impact
│   ├── viz.py                    # Dark-theme Plotly charts (Pareto, Quality Premium, Sensitivity, Savings)
│   └── ui/                       # Polished dark UI; Smart Router first; Insights & Methodology panel
├── reports/                      # Stage 1 reconnaissance + generated dataset insight reports
├── scripts/validate_data.py      # Pre-flight validation CLI (must pass 0 failures on real CSV)
└── tests/test_ecopilot.py        # Expanded unit + edge-case tests (missing, empty, no-eligible, budget, etc.)
```

**Why evolve the existing codebase instead of rewriting from scratch?**
Under a 24-hour hackathon constraint, the existing repo already has clean separation of concerns, working Pareto/Simulator/Agent scaffolds, and 23 baseline tests. Fixing its schema/data pipeline bugs and adding the missing Master Prompt data-science modules (`Quality Premium`, `Substitution Analysis`, `Sensitivity Analysis`, `Automatic Insight Discovery`, `Env Budget`, `Dark Theme`) maximizes judging value per hour.

---

## 3. Prioritized Feature Roadmap (24-Hour Hackathon Strategy)

Using **Priority Score = (Judging Impact × Implementation Probability × Demo Value) / Effort**:

- **P0 — Foundation & Core Router (Must be 100% bulletproof first)**
  1. Fix `schema.py` & `data.py` so `scripts/validate_data.py` achieves **0 failures** on `master_environmental_dataset.csv` (`109/109` columns resolved, `'--'` & `'−'` handled, `519` duplicates deterministically resolved, `5` missing impact rows excluded cleanly).
  2. Align `engine.py` priority profiles (`70/20/10`, `40/40/20`, `20/70/10`), add **optional environmental budget constraint** (max carbon/energy/water per query), verify quality-gate enforcement and edge cases.
  3. Make **Smart Router** the primary landing experience in `app.py` with clean **dark theme + restrained green accents**, answering: *What should I use? Why? What impact am I avoiding?*
- **P1 — Core Explorer, Substitution & Simulator**
  4. Upgrade **EcoExplorer**: Pareto frontier (with carbon/energy/water + Site vs Source water toggle), dominated-model quick wins, **Model Substitution Analysis** (quantified at request volumes), and **Quality Premium** ($\Delta\text{carbon}/\Delta\text{quality}$ curve along the frontier).
  5. Upgrade **EcoSimulator**: support **requests/day + operating days** (plus monthly/annual projections), explicit formula display, and clear estimate disclaimers.
- **P2 — Data Science Depth & Trust**
  6. Add **`ecopilot/analytics.py`**: **Sensitivity Analysis** (how recommendations shift across priority weights, quality threshold, and latency limits) + **Automatic Insight Discovery** (top 5+ dataset-backed findings ranked by statistical support, practical importance, impact, and reliability, surfaced in Data & Methodology / Insights).
  7. Expand `tests/test_ecopilot.py` to cover all edge cases (empty inputs, no eligible models, identical scores, negative/zero guards, budget exhaustion, real-dataset physics).
- **P3 — Differentiators & Demo Polish**
  8. Polish **Adaptive EcoAgent** & **Prompt Efficiency Assistant** under the dark theme.
  9. Produce **Stage 6 Demo Pack**: 90s demo script, 3-min technical explanation, 5-min pitch, jury Q&A, and offline backup plan.

---

## 4. Five Opportunities to Differentiate EcoPilot During Judging

1. **Real-Dataset Rescue & Integrity Audit (`0` Imputation, `100%` Physics Cross-Check):** Most teams may blindly average columns, double-count CIF, or silently fail on `"--"` / `Intelligence Index` era drift. Demonstrating live on-stage that `Carbon == Energy × CIF` (`100.00%`) and `519` duplicate context-window rows are caught and handled builds immediate technical credibility.
2. **Quality Premium ($\Delta\text{gCO}_2\text{e} / \Delta\text{quality}$ along the Pareto Frontier):** Instead of merely plotting a scatter chart, showing the exact marginal carbon cost per benchmark point (e.g., `0.027 gCO2e/pt` from `GPT-5.1` to `GPT-5.1 (high)` vs `1.91 gCO2e/pt` to `DeepSeek V3.2 Speciale` on `LiveCodeBench`) gives judges a memorable economic/environmental concept.
3. **Zero-Regret Dominated Model Substitution Opportunities:** Pinpointing strictly dominated models (like `DeepSeek R1 (DeepSeek)` vs `GPT-5.1 (high)` or `Gemini 2.5 Pro`) where switching saves `>90%` carbon **and** *improves* quality and latency turns abstract sustainability into an immediate "free lunch" engineering win.
4. **Routing Sensitivity & Stability Meter:** Showing judges *when* a recommendation is rock-solid across weight changes vs *when* it flips at a razor-thin quality threshold makes the decision engine transparent and scientifically mature.
5. **Site vs Source Water Transparency:** Revealing that ~`95%` of AI's water footprint in the dataset comes from upstream power generation (`Source` water) rather than data-center cooling (`Site` water) provides a genuinely surprising, data-backed environmental insight.

---

## 5. Proposed First Implementation Milestone (Stage 3 — Core Data & Engine)

Before touching any UI pages, execute **Milestone 1**:
1. Fix `ecopilot/schema.py` and `ecopilot/data.py` so `scripts/validate_data.py` runs cleanly with **0 failures** on `master_environmental_dataset.csv` and all 7 tasks have active, high-coverage benchmarks.
2. Update `ecopilot/engine.py` with the prompt's configurable priority profiles (`70/20/10`, `40/40/20`, `20/70/10`), optional per-query environmental budget filter, and snapshot-era/reliability metadata.
3. Verify the data pipeline + core engine with automated unit tests (and confirm a working Python environment with `streamlit`, `plotly`, `pytest`).
