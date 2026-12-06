# 08 — Stage 4 Milestone 4.2 Independent Scientific & Engineering Review

**Branch reviewed:** `feature/milestone-4.2-ecosimulator` (compared against checkpoint `444fb35`)  
**Review mode:** Read-only audit (no source files modified, no commits, no branch switches)  
**Verdict:** **`APPROVED WITH CAVEATS`**

---

## Executive Summary

EcoSimulator ([simulator.py](file:///d:/mine/Piped/EcoPilot/EcoPilot/ecopilot/simulator.py), [simulator_ui.py](file:///d:/mine/Piped/EcoPilot/EcoPilot/ecopilot/ui/simulator_ui.py), [viz.py](file:///d:/mine/Piped/EcoPilot/EcoPilot/ecopilot/viz.py), [test_ecopilot.py](file:///d:/mine/Piped/EcoPilot/EcoPilot/tests/test_ecopilot.py)) implements multi-horizon workload projections (`daily`, `monthly`, `annual`), preserves backward compatibility with `volume_per_month`, passes `DecisionEngine` constraints cleanly, avoids double-counting host grid carbon intensity (`CIF`), prevents missing/non-positive impacts from defaulting to zero, and boots cleanly in Streamlit (`0` exceptions). Independent recalculation from `data/master_environmental_dataset.csv` reproduces all reported totals and the **84.96% (`~85.0%`)** and **90.21% (`~90.2%`)** carbon reductions to `< 10^-6` precision.

However, the audit identified **1 High** (external/data comparison & unequal-coverage accounting risk), **3 Medium** (empirical violation of cross-model independence, API `task_key` dict collision, UI headline metric mismatch when selecting Energy/Water), and **4 Low** findings documented below.

---

## Findings Register (by Severity)

### High
1. **[HIGH-1] Unequal-coverage comparisons in `savings_vs_current()` and cross-era `Intelligence Index` bias on `"general"` traffic**
   - *Unequal coverage (`simulator.py:451-465`):* If one scenario has partial metric coverage (e.g., `current.carbon_coverage = 0.50` while `conservative.carbon_coverage = 1.00`, or vice versa when an allocated model lacks `energy` or `water`), `savings_vs_current()` divides unadjusted scenario sums without gating on matching coverage (`-500%` observed in probe #6; conversely, missing impact in an optimised scenario would artificially inflate reported % savings). Although `_project()` emits a partial-coverage warning and `DecisionEngine` rejects missing values for the primary optimisation metric, non-primary metrics (`energy`/`water` when optimising `carbon`) can still have unequal coverage.
   - *Cross-era benchmark distortion (`data/master_environmental_dataset.csv`):* Default `"general"` workloads (`30%` share) evaluate `intelligence_index`, which underwent a **$-23.0$-pt methodology shift on `2026-01-07`**. In our reproduction, `GPT-5.1 (high)` has its latest snapshot on `2025-11-21` (pre-shift `Intelligence Index = 70.0`) whereas `GPT-5 (high)` is on `2026-11-18` (post-shift `Intelligence Index = 45.0`), even though both score within `2 pts` on `LiveCodeBench` (`87` vs `85`) and `GPQA` (`87` vs `85`). While `era_warnings` correctly surface this caveat, the Stage-1 gate still numerically prefers stale pre-recalibration scores on `"general"`.

### Medium
2. **[MED-1] Cross-model statistical independence ($\sigma_{\text{quad-by-model}}$) is not supported by the dataset**
   - *Code (`simulator.py:217-222`):* Distinct models are combined assuming zero cross-model error correlation: $\sigma_{\text{quad}} = \sqrt{\sum_m U_m^2}$.
   - *Empirical refutation (`master_environmental_dataset.csv`):*
     - **Shared infrastructure constants:** Out of `82` latest-`Medium` models, **`38` (`46%`) share `Azure`** (`CIF=0.340, PUE=1.12`) and **`67` (`82%`) share `DGX H200/H100`**. In the audited Conservative mix, `o4-mini (high)` and `GPT-5.1 (high)` share identical `Host`, `Hardware`, `CIF`, and `PUE`.
     - **Positive empirical co-movement:** Across `2,787` pairs of `76` models ($\ge 30$ `Medium` snapshots), snapshot-to-snapshot carbon `%`-change correlation has **median `+0.1114` (`mean +0.1281`)**, rising to **median `+0.2053`** within the same host (`n=818`) vs `+0.0845` across hosts (`n=1,969`). Relative std (`Std/Mean`) levels correlate across models at **median `+0.2138` (`90th pct +0.6610`)**, reaching **$r = +0.672$** between `o4-mini (high)` and `Gemini 2.5 Pro (AI Studio)`.
   - *Assessment:* Cross-model independence is a **modelling assumption**, not an empirical fact; $\sigma_{\text{quad-by-model}}$ can understate uncertainty relative to true correlated infrastructure/estimator variance. Exposing `annual_carbon_std_systematic_kg` (`sum_k n_k * sigma_k`) partially mitigates this, but its statistical interpretation must remain explicitly framed as `[quadrature lower bound, systematic upper bound]`.
3. **[MED-2] `ScenarioResult.allocation` collides when duplicate `task_key` entries span multiple output lengths**
   - *Location (`simulator.py:175-214`, `362`):* `_allocations_for_threshold()` writes `result.allocation[line.task_key] = best.model`, and `_project()` reads `sc.allocation.get(line.task_key, "")`. Passing two Python `TaskLine` items with the same `task_key` at different lengths (e.g., `TaskLine("coding", 0.5, "Short")` and `TaskLine("coding", 0.5, "Extra Long")`) causes the second line's recommendation (`o4-mini (high)`) to silently overwrite the first line's optimal model (`GPT-5.1 (high)`). Not triggered in `simulator_ui.py` because `data_editor` lists the 7 unique task keys once each.
4. **[MED-3] UI headline tiles lock to `kg CO2e` when user selects `Energy` or `Water` optimisation**
   - *Location (`simulator_ui.py:194-243`):* Headline cards `t1`, `t2`, `t3` always display carbon (`c_attr`) and `sv_*["carbon"]`, while card `t4` pairs `sv_best[metric]` (`energy` or `water` percentage) with `_fmt_qty(saved_c, 'kg CO₂e')` (carbon amount avoided), creating a metric mismatch whenever `metric != "carbon"`.

### Low
5. **[LOW-1] `OverflowError` on extreme float `requests_per_day = 1e308`** (`simulator.py:124-127`, `412`): `_resolve_volumes()` validates `np.isfinite(daily)`, but `daily * days * 12` overflows to `inf`, raising `OverflowError: cannot convert float infinity to integer` at `int(round(n_mo))`. (UI caps input at `50,000,000`.)
6. **[LOW-2] Tiny-volume trace rounding vs unrounded totals**: At `1 req/day × 1 day/mo` across 3 tasks (`12/yr`), `trace["queries / day"]` rounds to `[0, 0, 0]` (`sum = 0`) and rounded row carbon sums to `0.09 kg` vs unrounded `0.0836 kg`.
7. **[LOW-3] Repeated identical dataset-level warnings stacked in UI**: `Conservative` and `Aggressive` scenarios emit identical snapshot-span and era warnings (producing 8 warning banners in the UI smoke test).
8. **[LOW-4] Streamlit `use_container_width` deprecation warnings**: Runtime emits deprecation notices for `use_container_width=True` vs `width='stretch'` in Streamlit `1.68.0`.

---

## 1. Scientific Validation of Uncertainty Aggregation

### Code vs Documented Formula Match
- `simulator.py:389-396` accumulates $U_m = \sum_{k:\; m_k=m} n_{k,\text{ann}} \cdot \sigma_k / 1000$ in `model_std_ann[mkey][model]` only when `mean > 0` and `std >= 0` are finite.
- `_aggregate_uncertainty()` (`simulator.py:217-222`) computes:
  $$\sigma_{\text{quad-by-model}} = \sqrt{\sum_m U_m^2}, \qquad \sigma_{\text{systematic}} = \sum_m U_m = \sum_k n_k \sigma_k.$$
- Daily and monthly stds scale linearly from annual via `1 / (12 * operating_days_per_month)` and `1 / 12`. **Exact algebraic match to `reports/07_stage4_milestone4_2_report.md`.**

### Empirical Facts vs Modelling Assumptions

| Aspect | Status | Evidence / Justification |
|---|---|---|
| `Std Combined == 0.5*(Std Min + Std Max)` and `Std Carbon == Std Energy * CIF` | **Measured in CSV** | `median_rel_err = 0.000000` across `master_environmental_dataset.csv`; median `rel_std = 25.86%` on latest `Medium`. |
| Within-model linear scaling across requests ($n_k \sigma_k$) | **Modelling assumption (strongly supported)** | Per-query `Std` tracks hardware/PUE/utilization/token-rate estimation error rather than i.i.d. sampling noise, so error does not vanish as $1/\sqrt{N}$. |
| Same-model aggregation across multiple lengths (`Short`/`Medium`/`Long`) | **Conservative modelling assumption** | Empirical correlation of `rel_std` across `Short`–`Medium`–`Long` for the same model is $r = 0.74\text{–}0.85$ (and $0.24\text{–}0.37$ vs `Extra Long`); linear sum assumes $r = 1.0$, avoiding partition dependence. |
| Cross-model independence ($\sqrt{\sum_m U_m^2}$) | **Unverified / empirically violated assumption** | Same-host sharing (`46%` Azure, `82%` DGX H200/H100) and positive empirical co-movement ($r \approx +0.11\text{–}+0.21$, up to $+0.672$) mean true variance exceeds $\sigma_{\text{quad-by-model}}$ toward $\sigma_{\text{systematic}}$. |

---

## 2. Independent Environmental Reduction Audit (`85.0%` & `90.2%`)

Independent script directly queried `data/master_environmental_dataset.csv` and `EcoData`/`DecisionEngine` for **`10,000 req/day × 22 days/mo` (`220,000/mo`, `2,640,000/yr`)** with default shares (`40% coding Medium`, `30% general Short`, `20% reasoning Long`, `10% tool_use Long`) and baseline `GPT-5 (high)`:

| Scenario | Routing (`coding / general / reasoning / tool_use`) | Annual CO₂e (kg) | Independent Recalc (kg) | `±σ_quad` / `±σ_sys` (kg) | Energy (kWh) | Water (L) | Carbon Saving |
|---|---|---|---|---|---|---|---|
| **Current (`GPT-5 (high)`)** | `GPT-5 (high)` × 4 | `18,503.53` | `18,503.529800` | `6,361.43` / `6,361.43` | `54,422.15` | `251,313.70` | `—` |
| **Conservative (`95%`)** | `o4-mini (high)` / `GPT-5.1 (high)` / `Gemini 2.5 Pro (AI Studio)` / `Kimi K2 Thinking` | `2,783.26` | `2,783.255001` | `769.59` / `1,176.41` | `8,809.48` | `37,423.69` | **`84.9582%`** |
| **Aggressive (`85%`)** | `Gemini 2.5 Pro (AI Studio)` / `GPT-5.1 (high)` / `Gemini 2.5 Pro (AI Studio)` / `Grok 3 mini Reasoning (high)` | `1,811.75` | `1,811.745487` | `331.70` / `560.03` | `6,266.49` | `17,426.32` | **`90.2086%`** |

**Verification checklist:**
- **Identical volumes & normalized shares:** All 3 scenarios use `2,640,000` annual queries (`40% / 30% / 20% / 10%` summing to `100%`).
- **Comparable output lengths:** Each task routes at its matched length (`Medium` / `Short` / `Long` / `Long`); raw CSV latest-snapshot impact values match `EcoData.impact_for()` exactly (`n_raw_latest = 1` for every routed model/length).
- **Coverage parity:** `100% / 100% / 100%` coverage (`carbon / energy / water`) across all 3 scenarios (none of the 5 missing `Short` historical rows in `master_environmental_dataset.csv` belong to latest snapshots).
- **Unit conversions:** `g -> kg` (`/1000`), `Wh -> kWh` (`/1000`), `mL -> L` (`/1000`) verified exact; no double-multiplication by `CIF`.
- **Quality & snapshot-era note (`HIGH-1`):** `GPT-5 (high)` has `97.3s–84.6s–76.3s` TTFT vs `11.4s–24.9s` for routed models; however, the `general (Short)` routing decision compares `GPT-5.1 (high)` (`2025-11-21`, pre-shift `70.0`) against `GPT-5 (high)` (`2026-11-18`, post-shift `45.0`).

---

## 3. Edge-Case Audit Results

| Case Tested | Observed Behavior | Safe? |
|---|---|---|
| `requests_per_day` in `{0, -10, NaN, inf}` | Rejected immediately with explicit `ValueError` | Yes |
| `operating_days_per_month` in `{0, 31.1, NaN}` | Rejected immediately with explicit `ValueError` | Yes |
| Shares `{0.0}`, `{-0.2, 1.2}`, `{NaN}`, invalid `length='Tiny'`, missing volume args | Rejected immediately with explicit `ValueError` | Yes |
| Unknown model (`NO_SUCH_MODEL`) | Totals & std = `NaN`, coverage = `0.0`, explicit warning, `savings_vs_current` = `NaN` | Yes |
| Valid mean + missing (`NaN`) `std` | Mean total computed (`26.4 kg`), both `std_quad` & `std_sys` = `NaN` (not `0`), coverage warning emitted | Yes |
| `50%` missing water coverage (mixed workload) | Only covered `50%` summed; `water_coverage = 0.5`; explicit `50%` partial-coverage warning emitted (`HIGH-1` applies to unequal-coverage ratios) | With caveat (`HIGH-1`) |
| Single-model split across multiple tasks (same length & multi-length) | Identical `c_ann` (`1950.0136 kg`) and `std_quad` (`586.2693 kg`), partition-invariant | Yes |
| Duplicate `task_key` at different lengths via Python API | Second overwrites first in `ScenarioResult.allocation[task_key]` | **Bug (`MED-2`)** |
| Large `1e12/day` vs extreme `1e308/day` | `1e12/day` clean (`2.6591e12 kg`); `1e308/day` overflows `monthly` to `inf` and raises `OverflowError` at `int(round(n_mo))` | **Guard needed (`LOW-1`)** |
| Tiny `1/day × 1 day/mo` split 3 ways | Trace daily integer count rounds to `0` and rounded row sums drift `0.09` vs `0.0836` | Minor (`LOW-2`) |

---

## 4. Regression, Integration & UI Smoke Test

- **Diff isolation (`git diff 444fb35`):** Only `ecopilot/simulator.py`, `ecopilot/ui/simulator_ui.py`, `ecopilot/viz.py` (only `scenario_bars`), and `tests/test_ecopilot.py` modified; `data/` datasets and all other milestones untouched.
- **Automated suite (`pytest tests/ -v`):** Observed **`42 passed`** on `master_environmental_dataset.csv` (`34.90s`) and **`42 passed`** on `synthetic_environmental_dataset.csv` (`26.39s`), including all 3 legacy `volume_per_month` compatibility tests and `DecisionEngine` `max_ttft_s` constraint passthrough.
- **Data validator (`scripts/validate_data.py`):** Exit code `0` (`0` failures) on both official and synthetic datasets.
- **Streamlit UI smoke test (`streamlit.testing.v1.AppTest`):**
  - `app.py` executed with **`0` exceptions**.
  - `simulator_ui.render()` executed with **`0` exceptions**, displaying 4 KPI cards (`Current (annual): 6,466 kg CO₂e`, `Conservative (95%): 2,783 kg CO₂e`, `Aggressive (85%): 1,812 kg CO₂e`, `Annual saving (best): 72%`). Switching the `"Projection horizon"` radio button to `"daily"` re-rendered cleanly with **`0` exceptions** (`24.5 kg CO₂e`, `10.5 kg CO₂e`, `6.86 kg CO₂e`, `72%`).

---

## 5. Recommended Corrections (Before or Alongside Milestone 4.3/4.5)

1. **`savings_vs_current()` coverage guard (`HIGH-1`):** Return `NaN` (or compute savings over the intersection of mutually covered `TaskLine`s) whenever `abs(current.<m>_coverage - other.<m>_coverage) > 1e-6`, so missing measurements in one scenario can never distort relative `%` savings.
2. **Composite `(line.task_key, line.length)` key (`MED-2`):** Index internal routing decisions per `(line.task_key, line.length)` (or per task-line index) in `_allocations_for_threshold()` and `_project()` rather than `line.task_key` alone.
3. **UI metric alignment (`MED-3`):** Bind the 3 headline `st.metric` cards (`t1–t3`) and `t4` delta readout to the user-selected `metric` (`carbon`, `energy`, or `water`), rather than hardcoding `kg CO₂e`.
4. **Overflow & UX polish (`LOW-1`, `LOW-3`):** Check `not np.isfinite(annual)` inside `_resolve_volumes()`, deduplicate identical dataset-level warnings across scenario cards in `simulator_ui.py`, and clarify in UI captions that $\sigma_{\text{quad-by-model}}$ assumes uncorrelated cross-model errors while dataset infrastructure co-movement places true uncertainty between $\sigma_{\text{quad-by-model}}$ and $\sigma_{\text{systematic}}$.

---

## 6. Post-Review Correction Status (Targeted Corrections Applied)

All actionable engineering corrections identified above were implemented and verified on `feature/milestone-4.2-ecosimulator`:

| Finding | Resolution Status | Verification |
|---|---|---|
| **HIGH-1** (coverage-aware `savings_vs_current()`) | **RESOLVED** — `savings_vs_current()` returns `NaN` when covered shares or covered `(task_key, length)` sets differ across scenarios | `test_simulator_coverage_aware_savings_high1` (Carbon/Energy/Water asymmetric & disjoint cases) |
| **HIGH-1b** (`intelligence_index` era shift on `"general"`) | **REMAINING DATA LIMITATION** — `era_warnings` remain surfaced; engine ranking behavior preserved intentionally | Confirmed warnings surfaced (`4` deduplicated UI banners) |
| **MED-1** (cross-model dependence in quadrature) | **DOCUMENTED LIMITATION** — quadrature + systematic upper bound preserved; `EXPLICIT_FORMULAS`, assumptions, UI caption & report explicitly state positive cross-model correlation caveat | Verified formulas & UI captions |
| **MED-2** (duplicate `task_key` allocation overwrite) | **RESOLVED** — `_allocation_keys()` + `line_allocations` preserve length-specific allocations without overwriting earlier entries | `test_simulator_duplicate_task_keys_extreme_overflow_and_tiny_volumes` |
| **MED-3** (hardcoded `kg CO2e` headline cards) | **RESOLVED** — `_METRIC_SPEC` drives dynamic `kg CO₂e`, `kWh`, and `L` labels, deltas, uncertainty bounds, and best-saving units | `AppTest` switching Carbon $\to$ Energy (`kWh`) $\to$ Water (`L`) with `0` exceptions |
| **LOW-1** (`OverflowError` at `1e308`) | **RESOLVED** — `_resolve_volumes()` & `_project()` validate finite monthly/annual volume & impact products with `ValueError` | Tested for both `requests_per_day=1e308` & `volume_per_month=1e308` |
| **LOW-2** (tiny-volume `0` integer rounding) | **RESOLVED** — `_fmt_query_count()` preserves decimal formatting (`0.33`, `0.67`) for fractional small volumes | Tested on `1/day × 1 day/mo` split |
| **LOW-3** (repeated dataset warnings in UI) | **RESOLVED** — identical warnings grouped across scenarios (`8` banners reduced to `4`) | Verified via `AppTest` (`warnings: 4`) |
| **LOW-4** (Streamlit `use_container_width` deprecation) | **RESOLVED in `simulator_ui.py`** — updated `data_editor`, `dataframe`, and `plotly_chart` calls to `width="stretch"` | Verified via `AppTest` (`0` deprecations from `simulator_ui.py`) |

**Post-correction verification:** `44 passed` on `master_environmental_dataset.csv` (`27.81s`), `44 passed` on `synthetic_environmental_dataset.csv` (`29.56s`), `validate_data.py` exit `0` on both CSVs, `git diff --check` clean, and original `84.9582%` (`~85.0%`) / `90.2086%` (`~90.2%`) reductions reproduced unchanged.

---

**Final Verdict: `APPROVED WITH CAVEATS`** — Engineering corrections **HIGH-1, MED-2, MED-3, LOW-1..4** are resolved and verified; documented scientific limitations (**MED-1** cross-model dependence and **HIGH-1b** longitudinal `Intelligence Index` recalibration boundary) remain transparently disclosed.
