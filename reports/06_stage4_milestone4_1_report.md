# 06 — Stage 4 Milestone 4.1 Implementation Report: Analytical Intelligence

**Status:** Complete & Verified (`39 passed` in `.venv`, `validate_data.py` `0` critical failures on both official and synthetic datasets).

---

## 1. Objective & Scope

Milestone 4.1 builds EcoPilot's analytical intelligence layer strictly inside the shared analytics/Pareto backend (`ecopilot/pareto.py`, `ecopilot/analytics.py`) and test suite (`tests/test_ecopilot.py`), prior to UI wiring in Milestones 4.2–4.4. No original dataset files (`data/master_environmental_dataset.csv`, `data/synthetic_environmental_dataset.csv`) or unrelated UI/pipeline files were modified. Because no `.git` repository is initialized in the workspace, scope was verified by direct inspection of modified files.

---

## 2. Implemented Functionality & Mathematical Definitions

### A. Multi-Objective Pareto Dominance & Quality Premium (`ecopilot/pareto.py`)
- **`pareto_multi_mask(objectives, maximize, *, positive_cols=())`**
  - **Formal dominance definition:** Given objectives $j \in \{1, \dots, k\}$ with optimization directions $s_j \in \{+1\text{ (maximise)}, -1\text{ (minimise)}\}$, model $Y$ strictly dominates model $X$ ($Y \succ X$) if and only if:
    $$\forall j:\; s_j Y_j \ge s_j X_j \quad \text{AND} \quad \exists j:\; s_j Y_j > s_j X_j.$$
  - **Integrity rule:** Rows containing `NaN`, non-finite values (`inf`), or non-positive environmental impact values (`<= 0` for `positive_cols`) are never admitted to the frontier (`False`). Exact ties do not dominate each other.
  - **`pareto_mask(quality, impact)`** and **`dominators_detail(model, quality, impact)`** preserve full backward compatibility while enforcing the `impact > 0` integrity guard and quantifying `quality_gain`, `impact_saved`, and `impact_saved_pct`.
- **`quality_premium_table(...)` -> `QualityPremiumResult`**
  - Evaluates marginal environmental cost per gained quality point strictly along the single-benchmark, single-output-length Pareto frontier sorted ascending by quality ($q_j > q_{j-1}$):
    $$\text{Quality Premium}_{j-1 \to j} = \frac{\text{impact}_j - \text{impact}_{j-1}}{q_j - q_{j-1}} \quad \text{and} \quad \text{Cumulative Premium}_{0 \to j} = \frac{\text{impact}_j - \text{impact}_0}{q_j - q_0}.$$
  - **Edge-case guards:** Skips near-zero quality denominators (`dq <= min_delta_quality`) with explicit warnings instead of dividing by zero; rejects invalid `min_delta_quality <= 0` or `diminishing_multiplier <= 1.0` with `ValueError`; normalizes index name collisions cleanly before sorting.
  - **Diminishing returns detection:** Flags frontier steps where `quality_premium >= diminishing_multiplier * median_premium` (default `2.0x`, or relative to the first step when only 2 steps exist).
  - **Documented assumptions:** Never mixes different benchmarks or output-length categories.

### B. Model Substitution Analysis (`ecopilot/analytics.py`)
- **`substitution_analysis(data, engine, *, target_model, task_key, length, metric, max_quality_loss_ratio, max_quality_loss_pts, max_ttft_s, max_impact, projection_queries)` -> `SubstitutionResult`**
- **`scan_top_substitutions(...)`** (optimized via `_substitution_from_frames()` and `_scan_top_substitutions_from_frames()` so full-catalog scans compute `model_view` and `benchmark_scores` once rather than once per model).
- **Clear distinction between Pareto dominators and eligible substitutes:**
  - `zero_regret_dominator`: `quality >= target_quality` and `impact < target_impact` **and** satisfies operational limits (`max_ttft_s`, `max_impact`). A Pareto-dominating model that violates an operational constraint (e.g., latency ceiling) is excluded as an ineligible replacement.
  - `quality_bounded_tradeoff`: `quality < target_quality` but satisfies `quality >= max(target_quality * (1 - max_quality_loss_ratio), target_quality - max_quality_loss_pts)` and operational constraints.
  - Reports per-query savings (`impact_saved`, `impact_saved_pct`), cross-metric diffs (`carbon_saved_g`, `energy_saved_wh`, `water_saved_ml`), latency diff (`ttft_diff_s`), `quality_retention`, volume-projected savings at `projection_queries`, assumptions, and human-readable explanations.

### C. Sensitivity Analysis (`ecopilot/analytics.py`)
- **`sensitivity_analysis(engine, ...)` -> `SensitivityResult`**
- Reuses `DecisionEngine.recommend()` directly at every perturbed point so weighting, `max_impact`, `max_ttft_s`, missing-data rules, and normalization remain 100% consistent with the router.
- Evaluates four structured sweeps:
  1. Standard approved profiles (`green` 70/20/10, `balanced` 40/40/20, `quality` 20/70/10).
  2. Impact-weight sweep (`0.1` to `0.9`, splitting residual weight in configurable `quality_to_latency_ratio`).
  3. Quality threshold bar sweep (`0.70` to `1.00`).
  4. Environmental budget `max_impact` sweep (`0.25x` to `1.25x` baseline impact + `Unbounded`).
- Quantifies `overall_stability` (share of feasible sweeps keeping `baseline_model`), `feasible_fraction`, `is_unstable`, and exact parameter transition `decision_boundaries`.

### D. Automatic Insight Discovery (`ecopilot/analytics.py`)
- **`discover_insights(data, engine, *, length="Medium", metric="carbon")` -> `list[Insight]`**
- Dynamically derives ranked insights (`score` 0–100 across `statistical_support`, `practical_importance`, `impact_potential`, `data_reliability`), supporting only claims verified in the loaded dataset.
- Explicitly separates every insight into four fields: `measured_facts`, `calculated_metrics`, `assumptions`, and non-causal `interpretation`.

---

## 3. Verified Examples from the Official Dataset (`master_environmental_dataset.csv`, Medium, Carbon)

1. **Quality Premium (`livecodebench` — Coding, median `0.0161 gCO2e/pt`; `aa_lcr` — Long context, median `0.1066 gCO2e/pt`):**
   - On `livecodebench`, `Gemini 2.5 Flash (Vertex) -> Gemini 2.5 Pro (AI Studio)` gains `+10.0 pts` for `+0.047 gCO2e` (`0.00471 g/pt`), whereas `GPT-5.1 (high) -> DeepSeek V3.2 Speciale` gains `+3.0 pts` for `+5.742 gCO2e` (`1.914 g/pt`, diminishing returns).
   - On `aa_lcr`, `GPT-5.1 (high)` (`75.0`, `1.89 g`) to `GPT-5 (high)` (`76.0`, `7.39 g`) costs **`5.498 gCO2e/pt`** (`+291%` carbon for `+1.0 pt`, `51.6x` median frontier premium).
2. **Model Substitution (Coding, `5%` max loss):**
   - Replacing `DeepSeek R1 (DeepSeek) [128k]` (`q=86.0`, `14.412 g`) with zero-regret dominator `o4-mini (high)` (`q=86.0`, `1.157 g`) reduces carbon by **`92.0%`** (`13.256 g/query` saved).
   - Replacing `GPT-5 (high)` (`q=85.0`, `7.386 g`) with `o4-mini (high)` (`q=86.0`, `1.157 g`) reduces carbon by **`84.3%`** (`6.230 g/query` saved) while gaining `+1.0 pt`.
3. **Sensitivity Analysis (`90%` quality bar):**
   - **Coding:** `green` and `balanced` pick `o4-mini (high)` (`1.157 g`), while `quality` shifts to `DeepSeek V3.2 Speciale` (`7.630 g`). Overall stability = `61.9%` (`unstable=True`), flipping at `w_impact` `0.1 -> 0.2 -> 0.3` and threshold `0.85 -> 0.90` and `0.95 -> 1.00`.
   - **General:** `GPT-5.1 (high)` wins across all three standard profiles (`90.9%` stability, `unstable=False`).
4. **Automatic Insight Discovery (`7` evidence-backed insights extracted dynamically):**
   1. `625x` per-query carbon spread (`0.03321` vs `20.76 gCO2e/query`, median `1.11`, 95th pct `7.618`).
   2. `88%` (`398/451`) task evaluations strictly Pareto-dominated (up to `98.2%` saving on `aa_lcr`).
   3. Steep diminishing returns at the frontier (`5.5 gCO2e/pt` on `aa_lcr`).
   4. `94.2%` of median total water (`15.67 mL`) comes from indirect upstream Source water (`14.76 mL` vs `0.72 mL` Site).
   5. `2.60x` host grid CIF spread (`Google 0.231` vs `DeepSeek 0.600 kgCO2e/kWh`).
   6. `5.89x` median carbon scaling from `Short` (`300 tok`) to `Extra Long` (`2,000 tok`) across `56` paired models.
   7. Temporal & coverage caveats: global latest date covers `61/82` (`74%`) models, `2026-01-07` `Intelligence Index` shift (`30` models, `median Δ -23.0`), and `5` benchmarks below `25%` coverage at `Medium`.

---

## 4. Verification Results (Executed in `.venv`)

| Check | Target | Outcome |
|---|---|---|
| `pytest tests/ -v` | Official dataset (`master_environmental_dataset.csv`) | **`39 passed`** in `28.18s` (all Stage 3 regression + 7 Stage 4.1 tests) |
| `pytest tests/ -v` (`ECOPILOT_DATA=...`) | Synthetic dataset (`synthetic_environmental_dataset.csv`) | **`39 passed`** in `21.33s` |
| `python scripts/validate_data.py` | `data/master_environmental_dataset.csv` | Exit code `0`, **`0` failures**, `109/109` columns mapped |
| `python scripts/validate_data.py` | `data/synthetic_environmental_dataset.csv` | Exit code `0`, **`0` failures**, `110/110` columns mapped |

---

## 5. Known Limitations & Next Step (Milestone 4.2)

- Analytics outputs above are currently exposed via Python API (`ecopilot/pareto.py` and `ecopilot/analytics.py`); UI charts and interactive views will be wired in **Milestones 4.2–4.4**.
- Proceed next to **Milestone 4.2: EcoSimulator** (`ecopilot/simulator.py`, `ecopilot/ui/simulator_ui.py`).
