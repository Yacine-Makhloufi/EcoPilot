# 10 — Stage 4 Milestone 4.3 Implementation Report: Smart Router Interface

**Branch:** `feature/milestone-4.3-smart-router-ui` (branched from Milestone 4.2 checkpoint `34a8404`)  
**Status:** Complete & Verified (`46 passed` on both official and synthetic datasets; `validate_data.py` exit `0` on both CSVs; uncommitted pending user review).

---

## 1. Objective & Scope

Milestone 4.3 upgrades **Smart Router** into EcoPilot's default landing experience while keeping `DecisionEngine` as the single deterministic optimization authority—zero duplicated scoring rules, zero fabricated pricing, and full backward compatibility across EcoSimulator and all existing navigation pages. Styling remains aligned with the existing light theme (dark emerald theme overhaul is deferred to Milestone 4.4/4.5).

---

## 2. Architecture & Navigation Changes

- **`app.py`:** Moved `default=True` from `Home` to `Smart Router` (`url_path="router"`) inside the `"EcoPilot"` navigation group while retaining `Home`, `EcoExplorer`, `EcoSimulator`, `Adaptive EcoAgent`, `Prompt Assistant`, and `Data & Methodology`. Stored page references cleanly in `st.session_state["_nav_pages"]` to enable programmatic `st.switch_page` handoff to `EcoSimulator`.
- **`ecopilot/engine.py`:** Added read-only display fields on `Candidate` (`hardware`, `tps_median`, `carbon_std`, `energy_std`, `water_std`) and `Recommendation.weights_used` without altering any Stage-1 filtering or Stage-2 scoring formulas.
- **`ecopilot/viz.py`:** Hardened `savings_bars()` against `NaN` values (`y=0`, `"n/a"` label) and added `router_tradeoff_scatter()` plotting eligible vs Stage-1-filtered models, quality threshold gate, environmental budget line, winner, and baseline markers (preserving `plotly_white` until dark theme milestone).

---

## 3. UI Implementation (`ecopilot/ui/router.py` & `ecopilot/ui/simulator_ui.py`)

### A. Main Router Panel
- Prompt text input + quick preset selector (`EXAMPLES`) + automatic task classification via `classify_text()` + manual override (`TASK_ORDER`).
- Output length bucket (`Short` 300, `Medium` 1,000, `Long` 1,500, `Extra Long` 2,000), environmental metric (`Carbon`, `Energy`, `Water`), priority profile (`green` 70/20/10, `balanced` 40/40/20, `quality` 20/70/10), quality bar (`50%–100%`), and optional live baseline model.
- Hard constraints & custom weights expander connecting directly to `DecisionEngine.recommend()`: `max_ttft_s`, `min_quality`, **`max_impact` environmental budget**, and **`custom_weights`** (with positive-sum guard and normalized display).

### B. Recommended Model Panel
- Winner banner (`model`, `company`, `size`, `host`, `benchmark_key`, `snapshot`) + prominent `rec.era_warnings` alerts above the fold.
- Two-row telemetry tiles: Quality retained vs strongest eligible, `NaN`-safe `%` savings (`_fmt_saving()` eliminates `"+nan%"`), Data confidence (`badge`, coverage, `± rel_std`, snapshot age), plus per-query **Carbon (`gCO₂e` ± std)**, **Energy (`Wh` ± std)**, **Water (`mL` ± std)**, and **Latency (`TTFT s` / `tok/s`)**. Missing measurements consistently display `"n/a"` instead of `0`.
- Explicit disclosure banner: *"USD pricing data is not available in the current dataset."*

### C. Alternatives, Pareto Trade-Offs & Filterable Rejections
- Side-by-side table comparing Recommended vs top 5 alternatives (`quality`, `carbon`, `energy`, `water`, `TTFT`, Pareto `Frontier`/`Dominated` status via `pareto_mask()`, Stage-2 score, `%` delta vs winner).
- Interactive `router_tradeoff_scatter()` + `savings_bars()` comparison charts, plus full Stage-2 eligible ranking expander.
- Filterable Rejected Models audit (`All`, `Below quality bar`, `Missing benchmark`, `Missing/invalid impact`, `Exceeded env budget`, `Exceeded latency (TTFT)`) built strictly from `rec.rejected` reasons.

### D. Decision Explanation & E. On-Demand Sensitivity Analysis
- Expandable `"Decision explanation & applied rules"` panel showing exact active Stage-1 limits, `rec.weights_used`, verbatim `explain(best, rec)` reasoning, baseline delta, `confidence()` breakdown, and uncertainty caveats.
- `"Decision stability & sensitivity analysis (on-demand)"` panel executes `analytics.sensitivity_analysis()` only when `"Run sensitivity analysis"` is clicked (cached by parameter signature in `st.session_state["router_sens_cache"]`), displaying stability `%`, feasibility `%`, robustness badge, per-profile winners, and flip boundaries.

### F. EcoSimulator Integration
- `"🏢 Scale in EcoSimulator"` button writes `st.session_state["sim_prefill"]` (`task_key`, `length`, `metric`, `profile`, `current_model`, `recommended_model`, `threshold_pct`, `max_ttft_s`, `max_impact`) and navigates seamlessly to `EcoSimulator`.
- `simulator_ui.py` consumes `sim_prefill` once via signature tracking (`_sim_prefill_sig`) so subsequent user edits in EcoSimulator are never overwritten on rerun, with a clear `"Reset mix"` control.

---

## 4. Files Changed (Pending Review on `feature/milestone-4.3-smart-router-ui`)

| File | Purpose |
|---|---|
| [app.py](file:///d:/mine/Piped/EcoPilot/EcoPilot/app.py) | Set `Smart Router` as default landing page; store `_nav_pages` for `st.switch_page` handoff; preserve all 7 pages. |
| [engine.py](file:///d:/mine/Piped/EcoPilot/EcoPilot/ecopilot/engine.py) | Added read-only display metadata (`hardware`, `tps_median`, `carbon_std`, `energy_std`, `water_std`, `weights_used`); optimization math untouched. |
| [viz.py](file:///d:/mine/Piped/EcoPilot/EcoPilot/ecopilot/viz.py) | `NaN`-safe `savings_bars()` + new `router_tradeoff_scatter()`. |
| [router.py](file:///d:/mine/Piped/EcoPilot/EcoPilot/ecopilot/ui/router.py) | Upgraded Smart Router UI (Panels A–F, `+nan%` fix, `width="stretch"`, USD pricing disclosure, rejection filters, on-demand sensitivity). |
| [simulator_ui.py](file:///d:/mine/Piped/EcoPilot/EcoPilot/ecopilot/ui/simulator_ui.py) | One-shot `st.session_state["sim_prefill"]` integration without overwriting user edits. |
| [test_ecopilot.py](file:///d:/mine/Piped/EcoPilot/EcoPilot/tests/test_ecopilot.py) | Added Milestone 4.3 metadata/`NaN`/rejection/viz unit test and full Streamlit `AppTest` end-to-end test (`46` tests total). |

---

## 5. Verification Results (Executed After Final Edit in `.venv`)

| Verification Check | Dataset / Scope | Observed Outcome |
|---|---|---|
| `.\.venv\Scripts\pytest.exe tests/ -v` | Official (`master_environmental_dataset.csv`) | **`46 passed`** in `47.92s` |
| `.\.venv\Scripts\pytest.exe tests/ -v` | Synthetic (`synthetic_environmental_dataset.csv`) | **`46 passed`** in `46.04s` |
| `.\.venv\Scripts\python.exe scripts/validate_data.py` | Both official & synthetic CSVs | Exit code `0` (`0` failures on both) |
| Streamlit `AppTest` (inside `test_router_ui_apptest_navigation_constraints_sensitivity_and_handoff` + smoke probe) | `app.py`, `Smart Router`, `EcoSimulator`, `Home` | **`0` exceptions** across Carbon/Energy/Water switches, impossible budget (`0.001`), custom weights, sensitivity button click, EcoSimulator page switch + non-overwrite edit check, and Home render |
| `git diff --check` | Branch diff hygiene | Exit code `0` |

---

## 6. Remaining Limitations

- Financial USD/token cost comparisons remain unavailable because API pricing is absent from all `109` columns of the dataset (explicitly disclosed in UI).
- Sensitivity sweeps intentionally evaluate on demand (`Run sensitivity analysis`) and use standard symmetric sweep defaults around the active configuration rather than custom continuous multi-dimensional grids.
- Visual styling across Smart Router and sibling pages remains on the baseline light theme; the dark emerald theme and cross-page visual polish are reserved for Milestones 4.4–4.5.
