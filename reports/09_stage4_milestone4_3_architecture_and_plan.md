# 09 — Stage 4 Milestone 4.3 Architecture Inspection & Implementation Plan: Smart Router Interface

**Current Branch:** `feature/milestone-4.2-ecosimulator`  
**Verified Checkpoint Commit:** `34a8404fcae0efb6e6324ca98b4d3c640ea82bf8` (`feat(stage4): implement and validate EcoSimulator milestone 4.2`)  
**Proposed Implementation Branch (not created yet):** `feature/milestone-4.3-smart-router-ui` (to be branched from `34a8404`)  
**Scope Mode:** Phase 1 Read-Only Inspection & Architecture Plan (no code/tests/datasets modified)

---

## 1. Existing Architecture Overview

EcoPilot follows a cleanly decoupled three-layer Python + Streamlit architecture anchored on **one shared optimization engine** (`DecisionEngine`):

1. **Data & Validation Layer (`ecopilot/schema.py`, `ecopilot/data.py`, `ecopilot/tasks.py`):**
   - Resolves `109/109` columns in `data/master_environmental_dataset.csv` (`59,926` rows, `402` snapshots from `2025-09-10` to `2026-11-18`, `82` models across `8` providers) and `110/110` columns in `data/synthetic_environmental_dataset.csv`.
   - Normalizes placeholders (`"--"`, `"−"`, `"%"`), deduplicates `(model, snapshot_date, length)` variants deterministically (`519` rows in `501` groups), never imputes missing values, and detects longitudinal benchmark calibration jumps (`intelligence_index` shift on `2026-01-07`, `30` models, `median Δ -23.0`).
   - Maps `7` task families (`TASK_ORDER`: `coding`, `reasoning`, `math`, `instruction`, `long_context`, `tool_use`, `general`) via `classify_text()` and ranked task benchmarks in `TASKS`.
   - **Verified dataset schema limitation:** `master_environmental_dataset.csv` contains **no monetary API pricing or USD cost columns**. Resource trade-offs consist strictly of modelled environmental costs (`carbon_gco2e`, `energy_wh`, `water_total_ml`, with `water_site_ml` and `water_source_ml`) and performance/latency metrics (`ttft`, `tps_median`, `P5–P95`).
2. **Decision, Analytics & Simulation Layer (`ecopilot/engine.py`, `ecopilot/pareto.py`, `ecopilot/analytics.py`, `ecopilot/simulator.py`):**
   - `DecisionEngine.recommend()` executes deterministic **Stage 1 filtering** followed by **Stage 2 weighted scoring**.
   - `explain()`, `confidence()`, and `alternatives()` turn a `Recommendation` into structured caveats, confidence metrics (`coverage` `50%`, `rel_std` `30%`, `recency` `20%`), and ranked runners-up.
   - `analytics.sensitivity_analysis()` reuses `DecisionEngine.recommend()` to measure recommendation stability across weights, quality thresholds, and impact budgets.
   - `simulator.simulate()` projects workload daily/monthly/annual footprints by reusing `DecisionEngine.recommend()` per workload task line.
3. **Presentation Layer (`app.py`, `ecopilot/viz.py`, `ecopilot/ui/*`):**
   - `app.py` configures Streamlit wide layout, caches `EcoData` and `DecisionEngine` via `@st.cache_resource` in `ecopilot/ui/state.py`, and registers `7` `st.Page` views (with `home.py` currently marked `default=True`).
   - `ecopilot/ui/router.py` renders the Smart Router; `components.py` and `viz.py` provide shared tiles, badges, provenance blocks, and Plotly charts (`plotly_white` light styling; dark theme overhaul belongs to Milestone 4.4).

---

## 2. Current Smart Router Workflow (Internal Execution Path)

1. **Workload Input & Task Resolution (`router.py:49-72`):** User enters free text (`task_text`, default `EXAMPLES[0]`) $\to$ `classify_text(task_text)` returns `(detected_key, det_conf)` $\to$ `st.selectbox("Task type", TASK_ORDER)` defaults to `detected_key` and supports manual override.
2. **Configuration Controls (`router.py:73-103`):** User chooses `metric` (`carbon`/`energy`/`water`), `profile` (`green` `70/20/10`, `balanced` `40/40/20`, `quality` `20/70/10`), `length` (`Short`/`Medium`/`Long`/`Extra Long`), `threshold_ratio` (`0.50–1.00`, default `0.90`), optional `max_ttft_s`, optional `min_quality`, and optional `current_model` baseline.
3. **Engine Evaluation (`DecisionEngine.recommend()`, `engine.py:170-293`):**
   - Loads latest-per-model snapshot at `length` (`data.model_view(length)`, `data.benchmark_scores(length)`).
   - Selects **one primary benchmark** via `_select_benchmark(task, bench)` (first task benchmark with $\ge 50\%$ coverage, else highest-coverage benchmark).
   - **Stage 1 (Strict Filtering):** Excludes any model with:
     1. missing score on `bench_key` (never imputed),
     2. `quality < threshold_ratio * best_quality`,
     3. `quality < min_quality` (if set),
     4. missing or non-positive impact (`NaN` or `<= 0`),
     5. `impact_mean > max_impact` (if set),
     6. `ttft_s > max_ttft_s` (if set and `ttft_s` finite).
   - **Stage 2 (Ranking):** Normalizes eligible models: impact via log-scaled min-max inversion, quality via min-max, latency via min-max capped at `30.0s` (`NaN` treated conservatively as `30.0s`), then computes weighted sum (`score`).
   - Returns `Recommendation` containing `candidates` (eligible + rejected with `rejection_reasons`), `benchmark_key`, `era_warnings`, and applied constraint bounds (`max_ttft_s`, `min_quality`, `max_impact`).
4. **Result Rendering (`router.py:116-234`):**
   - Shows green banner (`st.success`), `5` KPI tiles (Quality retained, `%` vs strongest, `%` vs current, TTFT latency, Data confidence), `"Why this model?"` expander (`explain()` output), `viz.savings_bars()`, `3` compact alternative snippets (`alternatives(rec, top=3)`), `"All eligible models"` table, `"Rejected models and why"` expander, and `provenance_block()`.

---

## 3. Existing Functionality & Reusable Components

| Component / Function | Location | Reuse Role in Milestone 4.3 |
|---|---|---|
| `DecisionEngine.recommend()`, `savings()`, `quality_retained()` | [engine.py](file:///d:/mine/Piped/EcoPilot/EcoPilot/ecopilot/engine.py) | Single source of truth for filtering, scoring, budgets (`max_impact`), `custom_weights`, and baselines. |
| `explain()`, `confidence()`, `alternatives()`, `Recommendation.era_warnings` | [engine.py](file:///d:/mine/Piped/EcoPilot/EcoPilot/ecopilot/engine.py) | Deterministic, data-backed explanations, uncertainty/recency badges, and era-shift alerts. |
| `classify_text()`, `TASKS`, `TASK_ORDER` | [tasks.py](file:///d:/mine/Piped/EcoPilot/EcoPilot/ecopilot/tasks.py) | Automatic prompt-to-task classification and benchmark provenance labels. |
| `sensitivity_analysis()` | [analytics.py](file:///d:/mine/Piped/EcoPilot/EcoPilot/ecopilot/analytics.py) | Optional on-demand stability readout ("Does this recommendation hold under small weight/bar shifts?"). |
| `pareto_mask()`, `dominators_detail()` | [pareto.py](file:///d:/mine/Piped/EcoPilot/EcoPilot/ecopilot/pareto.py) | Shows whether eligible/alternative models sit on the Pareto frontier vs are dominated. |
| `tile()`, `confidence_badge()`, `data_banner()`, `provenance_block()`, `section()` | [components.py](file:///d:/mine/Piped/EcoPilot/EcoPilot/ecopilot/ui/components.py) | Consistent KPI cards, trust banners, and audit footers. |
| `viz.savings_bars()`, `viz.pareto_scatter()` | [viz.py](file:///d:/mine/Piped/EcoPilot/EcoPilot/ecopilot/viz.py) | Baseline savings chart and optional local quality-vs-impact scatter of eligible models. |
| `simulator_ui.py` session handoff compatibility | [simulator_ui.py](file:///d:/mine/Piped/EcoPilot/EcoPilot/ecopilot/ui/simulator_ui.py) | Reads shared baseline/constraint defaults cleanly if seeded via `st.session_state`. |

---

## 4. Identified Interface Gaps (Grounded in Current Code)

1. **Missing `max_impact` environmental budget constraint (`engine.py` vs `router.py`):** `DecisionEngine.recommend()` fully supports and validates `max_impact`, yet `router.py` has no UI control for a per-query carbon/energy/water ceiling.
2. **Missing `custom_weights` option (`engine.py` vs `router.py`):** `DecisionEngine` accepts custom `(impact, quality, latency)` weights, while `router.py` locks users into the 3 fixed radio presets.
3. **Selected model's actual environmental impact hidden from top summary (`router.py:130-161`):** The 5 headline tiles report `%` savings, TTFT, and confidence, but omit the recommended model's own per-query **Carbon (`gCO2e`)**, **Energy (`Wh`)**, **Water (`mL`)**, and **± reported Std** (plus Host/Hardware metadata).
4. **Latency/budget edge bug — `+nan%` formatting defect (`router.py:137, 143, 203`):** When `DecisionEngine.savings()` returns `NaN` (e.g., missing metric on comparison baseline), `f"−{sv_q:.0%}" if sv_q > 0 else f"+{abs(sv_q):.0%}"` renders **`"+nan%"`** instead of `"n/a"`.
5. **Prominence of `era_warnings` and incomplete coverage caveats:** `rec.era_warnings` are currently appended at the bottom inside `"Why this model?"`, so users routing `"general"` traffic (`intelligence_index`) can overlook the `-23 pt` `2026-01-07` calibration warning. Missing metrics (e.g., if `ttft_s` is `NaN`, Stage 1 does NOT reject on latency) should also be called out explicitly alongside `confidence()`.
6. **Limited alternative & rejection transparency (`router.py:191-206, 236-246`):** Alternatives show terse one-line text with no side-by-side comparison table/chart (quality diff, impact diff in Carbon/Energy/Water, TTFT diff, Pareto frontier status), and the rejected table has no filter by failure category (Quality bar vs Missing benchmark vs Budget vs Latency).
7. **Absence of USD pricing disclosure:** Pricing/cost is mentioned in user requirements ("where supported"), yet zero price columns exist in the dataset — the UI must state this explicitly rather than inferring costs.
8. **No Smart Router $\to$ EcoSimulator workflow bridge:** `router.py` cannot hand off the recommended scenario (selected `current_model`, `task_key`, `length`, `metric`, `profile`, `max_ttft_s`, `max_impact`) into `EcoSimulator` to project fleet impact at scale.
9. **Landing priority & Streamlit deprecation:** `app.py:63-65` lands on `Home` rather than `Smart Router`, and `router.py` still passes deprecated `use_container_width=True` (`3` warnings per render). Note: keep dark emerald theme styling separate in **Milestone 4.4** as scheduled.

---

## 5. Proposed Interface Architecture (Mapped to `A–D` Layout)

All logic remains backed exclusively by `DecisionEngine`, `confidence()`, `explain()`, `alternatives()`, and existing analytics helpers — **zero duplicated scoring or invented explanations**:

### A. Main Router Panel (Workload & Constraints)
- **Workload & Task Resolution:** Prompt text area + quick example pills (`router.EXAMPLES`) + automatic `classify_text()` detection with agreement badge + manual `Task type` selector (`TASK_ORDER`) + `Expected output length` (`LENGTH_ORDER` with token counts).
- **Strategy & Constraints:**
  - `Optimisation metric` (`Carbon`, `Energy`, `Water`) and `Priority profile` (`Eco 70/20/10`, `Balanced 40/40/20`, `Quality 20/70/10`, plus optional `Custom weights` expander normalized to `100%` via `DecisionEngine`).
  - `Quality bar` slider (`50%–100%` of best eligible benchmark score).
  - **Hard Constraints (`Optional constraints`):** `Max TTFT (seconds)`, `Absolute quality floor (0–100)`, and **new `Max per-query environmental budget` (`max_impact`)** matched to the active metric's unit.
  - Optional `Current baseline model` selector for savings comparisons.

### B. Recommended Model Panel
- **Winner Header Banner:** Model name, Provider (`company`), Size, Host (`host`), Snapshot date, and primary benchmark used (`benchmark_key`), plus prominent `era_warnings` notice when present.
- **KPI Strip (Resource + Quality + Speed + Trust):**
  - Quality (`score` + `%` retained vs `quality_baseline`)
  - **Per-query Carbon (`gCO₂e` ± std)**, **Energy (`Wh`)**, **Water (`mL`)** (clearly flagging `"n/a"` if any metric is missing)
  - Latency (`TTFT s`) + Speed (`tps` if present in `model_view` metadata — read-only display, never inferred)
  - Savings vs Quality Baseline & Current Baseline (strictly `NaN`-safe formatting)
  - `Data confidence` card (`High/Medium/Low` badge, metric coverage `%`, `± rel_std`, snapshot age)
- **Honest "Cost" Notice:** Explicit caption noting *"API token pricing ($) is not included in the dataset; trade-offs compare measured/modelled environmental costs (carbon, energy, water) and latency."*
- **"Scale this decision in EcoSimulator" CTA:** Stores router configuration (`sim_prefill` dict in `st.session_state`) and triggers `st.switch_page` (or navigation link cleanly) to `EcoSimulator`, which preserves normal defaults unless `sim_prefill` is explicitly triggered.

### C. Alternatives & Trade-Off Comparison Panel
- **Top Alternatives Cards + Structured Comparison Table (`alternatives(rec, top=5)`):** Compares Recommended vs `quality_baseline` vs runner-ups across `quality`, `Δ quality vs recommended`, chosen `impact` (`Δ %`), Carbon/Energy/Water, `TTFT (s)`, `Frontier?` (`pareto_mask` on the eligible/scored slice), and `Stage-2 score`.
- **Eligible Trade-Off Plot & Savings Chart:** Keep `viz.savings_bars()` (`NaN`-guarded) and optionally surface an interactive quality-vs-impact scatter highlighting the Winner, Baselines, Quality Bar line, and optional Budget line (`max_impact`).
- **Filterable Rejected Models Audit (`rec.rejected`):** Filter chips (`All`, `Below quality bar`, `Missing benchmark`, `Exceeded budget/latency`) displaying exact `DecisionEngine` `rejection_reasons`.

### D. Decision Explanation & Stability Panel
- **Applied Constraints & Objective Summary:** Shows exact Stage-1 filters active (`benchmark_key >= X`, `min_quality`, `max_ttft_s`, `max_impact`, `impact > 0`) and exact Stage-2 weight split (`impact / quality / latency`) directly from `rec`.
- **Deterministic Reasoning (`explain(best, rec)`) + Confidence Caveats (`confidence(...)`)**: Verbatim engine rationale separated into quality compliance, objective ranking, operational latency/budget fit, and dataset caveats.
- **Optional On-Demand Sensitivity Check (collapsed expander / button):** Runs `analytics.sensitivity_analysis()` using the active router settings when requested (avoiding extra latency on every slider rerun!) to show stability `%` and flip boundaries.

---

## 6. Exact Files Expected to Change (Milestone 4.3 Scope)

| File | Scope in Milestone 4.3 | Notes |
|---|---|---|
| [router.py](file:///d:/mine/Piped/EcoPilot/EcoPilot/ecopilot/ui/router.py) | Primary rewrite/upgrade implementing Panels A–D, `max_impact`, `custom_weights`, `NaN`-safe formatting, filterable rejections, EcoSimulator handoff, and `width="stretch"`. | Core deliverable |
| [simulator_ui.py](file:///d:/mine/Piped/EcoPilot/EcoPilot/ecopilot/ui/simulator_ui.py) | Minimal additive support to read optional `st.session_state["sim_prefill"]` defaults when launched from Smart Router (zero impact on existing behaviour when unset). | Integration bridge |
| [engine.py](file:///d:/mine/Piped/EcoPilot/EcoPilot/ecopilot/engine.py) | Minimal additive read-only metadata if needed (e.g. surfacing `weights_used` or `tps_median` cleanly on `Candidate` without altering filtering/ranking mathematics). | Optional / no math changes |
| [viz.py](file:///d:/mine/Piped/EcoPilot/EcoPilot/ecopilot/viz.py) | Minimal `NaN`-safe guard in `savings_bars()` (`±nan` safety) + optional helper for router eligible scatter/constraint lines (preserving light theme until Milestone 4.4). | Theme unchanged |
| [app.py](file:///d:/mine/Piped/EcoPilot/EcoPilot/app.py) | Make `Smart Router` the default landing page (`default=True` moved from `home.py` to `router.py`, keeping `Home` accessible in nav). | Confirm preference if desired |
| [test_ecopilot.py](file:///d:/mine/Piped/EcoPilot/EcoPilot/tests/test_ecopilot.py) | Add Milestone 4.3 integration, edge-case, `AppTest` UI, and EcoSimulator-handoff tests. | Protect regressions |
| `reports/10_stage4_milestone4_3_report.md` | New milestone implementation & verification report. | Documentation |

*(Milestone 4.4 will handle the dark charcoal + emerald theme migration across `.streamlit/config.toml`, `components.py`, `viz.py`, `home.py`, and all pages; Milestone 4.5 handles cross-app QA and updating stale weights in `methodology.py`.)*

---

## 7. Proposed Implementation Sequence (Small, Reviewable Steps)

1. **Branch Setup:** Create `feature/milestone-4.3-smart-router-ui` from verified commit `34a8404`.
2. **Engine Readability & `viz.py` Safety (Step 1):** Optionally enrich `Candidate` display metadata (`tps_median`, applied weights tuple) in `engine.py` with **zero changes to Stage 1/Stage 2 math**, and make `viz.savings_bars()` `NaN`-safe.
3. **Smart Router UI Implementation (Step 2):** Upgrade `ecopilot/ui/router.py` covering Layout Panels A–D (`max_impact`, `custom_weights`, per-query Carbon/Energy/Water metrics, `+nan%` fix, prominent `era_warnings`, alternatives comparison table, categorized rejections, explicit missing-pricing disclosure, and `width="stretch"`).
4. **Router $\leftrightarrow$ EcoSimulator Handoff & Landing Toggle (Step 3):** Wire `st.session_state["sim_prefill"]` cleanly into `simulator_ui.py` (graceful fallback if unused) and switch default landing page to `Smart Router` in `app.py` (keeping `Home` in navigation).
5. **Regression & UI Testing (Step 4):** Run `pytest tests/ -v` on both official and synthetic CSVs, `validate_data.py`, and `streamlit.testing.v1.AppTest` interactive journeys.
6. **Documentation & Review (Step 5):** Author `reports/10_stage4_milestone4_3_report.md` and run `git diff --check` before review.

---

## 8. Required Regression & UI Tests

- **Preserve all 44 existing tests** (`44/44` passing across official & synthetic datasets).
- **Engine / Boundary Guarantees:**
  - `custom_weights` + `max_impact` parity between `router.py` inputs and `DecisionEngine.recommend()` outputs.
  - Impossible constraints (`max_impact=1e-6`, `max_ttft_s=0.01`, `threshold_ratio=1.0` + high `min_quality`) render clean empty-eligible state (`rec.best is None`) with explicit constraint feedback and zero UI crash.
  - `NaN` impact comparison baseline renders `"n/a"` (never `"+nan%"`).
- **Streamlit `AppTest` Smoke & Interaction Tests:**
  - Boot `app.py` (verifying `Smart Router` renders cleanly with `0` exceptions and `0` `use_container_width` deprecations from `router.py`).
  - Toggle `metric` (`carbon` / `energy` / `water`), `profile` (`green` / `balanced` / `quality` / custom weights), `max_impact` budget slider/input, `max_ttft_s`, and verify rendered metrics update cleanly without errors.
  - Trigger handoff to `simulator_ui.py` via `st.session_state["sim_prefill"]` and confirm `simulator_ui.render()` initializes cleanly with `0` exceptions.

---

## 9. Risks & Compatibility Considerations

1. **Rerun latency from `sensitivity_analysis()`:** Computing full 25-point sensitivity sweeps automatically on every slider change in `router.py` would slow interactive routing unnecessarily. **Mitigation:** Compute stability sweep only on explicit user click (`"Check sensitivity"` button / expander action) or cache per `(task, length, metric, profile, threshold, constraints)`.
2. **Dark theme deferment to Milestone 4.4:** Avoid rewriting CSS variables or `components.py`/`viz.py` color palettes during Milestone 4.3 so styling changes stay cleanly isolated in Milestone 4.4.
3. **Landing page navigation (`app.py`):** Moving `default=True` to `Smart Router` changes initial screen on launch; `Home` remains directly one click away in the top nav group (`EcoPilot`), and `AppTest.from_file("app.py")` will test the new default landing page directly.
4. **Missing USD pricing:** Must state clearly in UI that dataset does not include API pricing, avoiding fabricated dollar savings.

---

## 10. Acceptance Criteria

1. `DecisionEngine` remains the sole deterministic optimization authority; no UI-side duplicate scoring rules.
2. Users can configure task, output length, quality bar/floor, max TTFT, environmental budget (`max_impact`), and priority profile/custom weights cleanly.
3. Recommended model panel displays quality, Carbon (`gCO₂e`), Energy (`Wh`), Water (`mL`), TTFT latency, ± uncertainty, baselines, `data confidence`, explicit constraint status, `era_warnings`, and honest no-pricing disclosure—with zero `"+nan%"` formatting bugs.
4. Alternatives comparison and filterable rejection reasons trace directly to `rec.ranked` / `rec.rejected`.
5. EcoSimulator handoff works cleanly via `st.session_state` without breaking direct EcoSimulator usage.
6. All unit, integration, `AppTest`, and `validate_data.py` checks pass across both official and synthetic datasets cleanly, with zero unintended edits or deprecations in `router.py`.

---

**Recommendation:** **`READY FOR MILESTONE 4.3 IMPLEMENTATION`** (all backend primitives—`DecisionEngine`, `max_impact`, `custom_weights`, `explain()`, `confidence()`, `alternatives()`, `era_warnings`—are already tested and verified at checkpoint `34a8404`).
