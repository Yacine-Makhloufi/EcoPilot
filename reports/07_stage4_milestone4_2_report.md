# 07 — Stage 4 Milestone 4.2 Implementation Report: EcoSimulator

**Branch:** `feature/milestone-4.2-ecosimulator` (branched from Milestone 4.1 checkpoint `444fb35`)  
**Status:** Complete & Verified (`44 passed` on both official and synthetic datasets after targeted post-review corrections; `validate_data.py` exit `0` on both CSVs; uncommitted pending user review).

---

## 1. Objective & Scope

Milestone 4.2 upgrades **EcoSimulator** (`ecopilot/simulator.py`, `ecopilot/ui/simulator_ui.py`, with a minimal formatting update in `ecopilot/viz.py`) into a multi-horizon organisational workload simulator supporting daily/monthly/annual extrapolations, resolved statistical uncertainty propagation, explicit missing-data coverage accounting, `DecisionEngine` constraint passthrough, and full backward compatibility with `volume_per_month`.

---

## 2. Empirical Uncertainty Resolution (Pre-Implementation Investigation)

Before modifying code, we inspected the `Std` columns in `data/master_environmental_dataset.csv` (`59,926` rows) and `scripts/generate_synthetic_dataset.py`:
- **How `Std Combined` is defined in the official dataset:** Across all rows with finite positive standard deviations, `Std Combined Energy == 0.5 * (Std Min Energy + Std Max Energy)` (`median relative error = 0.000000`) and `Std Combined Carbon == Std Combined Energy * CIF` (`median relative error = 0.000000`).
- **Magnitude & cross-length correlation:** At each model's latest `Medium` snapshot (`n = 82`), relative uncertainty `Std / Mean` has median **`25.86%`** (`mean 24.51%`, range `0.00%–58.72%`). For the same model across output lengths (`Short`–`Medium`–`Long`), `rel_std` is strongly positively correlated (**$r = 0.74\text{–}0.85$**).
- **Why i.i.d. scaling would be wrong:** Treating every individual request $i = 1 \dots N$ as independent ($\sqrt{N} \cdot \sigma$) would shrink relative uncertainty by $1/\sqrt{N}$ (e.g., $\pm 0.03\%$ at $10^7$ queries/yr), falsely implying near-zero error on modelled per-query hardware/utilization/PUE/CIF estimates that do **not** cancel out with request count.
- **Flaw identified in starter `simulator.py`:** Summing `(c_std * n)^2` per task row treated multiple tasks routed to the **same model** as independent, making uncertainty shrink by $\sqrt{\sum s_k^2} < 1$ whenever a homogeneous workload was split across task rows.

### Selected Aggregation Formula
1. **Within each model $m$ (100% correlated systematic estimation uncertainty):**
   $$U_m = \sum_{k:\; m_k = m} n_k \cdot \sigma_k$$
   This guarantees partition invariance when one model serves multiple tasks and scales parameter uncertainty linearly with volume.
2. **Across distinct models (combined in quadrature, assuming between-model estimation errors are independent):**
   $$\sigma_{\text{quad-by-model}} = \sqrt{\sum_{m \in \text{distinct models}} U_m^2}$$
3. **Conservative fully correlated upper bound (shared methodology bias across all models):**
   $$\sigma_{\text{systematic}} = \sum_{k} n_k \cdot \sigma_k$$
Both $\sigma_{\text{quad-by-model}}$ (`annual_carbon_std_kg`, scaled consistently to daily/monthly) and $\sigma_{\text{systematic}}$ (`annual_carbon_std_systematic_kg`) are computed and surfaced in the UI (and analogously for energy and water). Because dataset host/hardware constants (`38/82` on Azure, `67/82` on DGX H200/H100) produce positive empirical cross-model correlation ($r \approx +0.11\text{–}+0.21$), cross-model independence is documented as a modelling approximation: $\sigma_{\text{quad-by-model}}$ acts as a lower bound and $\sigma_{\text{systematic}}$ as an upper bound.

---

## 3. Mathematical Formulas & Missing-Data Rules

- **Workload cadence resolution (`_resolve_volumes`):**
  - Given `requests_per_day > 0` and `0 < operating_days_per_month <= 31`:
    $$\text{daily\_queries} = \text{requests\_per\_day}, \quad \text{monthly\_queries} = \text{daily\_queries} \times \text{operating\_days\_per\_month}, \quad \text{annual\_queries} = \text{monthly\_queries} \times 12.$$
  - Backward compatibility: if only legacy `volume_per_month` is supplied, $\text{monthly\_queries} = \text{volume\_per\_month}$ and $\text{daily\_queries} = \text{monthly\_queries} / \text{operating\_days\_per\_month}$.
- **Per-task & scenario totals (`_project`):**
  - Valid dataset values must be finite and strictly positive (`> 0`).
  - For horizon $H \in \{\text{daily}, \text{monthly}, \text{annual}\}$ and metric $q \in \{\text{carbon kg}, \text{energy kWh}, \text{water L}\}$:
    $$I_{H,q} = \sum_{k \in \text{covered}_q} \frac{n_{H,k} \cdot \mu_{k,q}}{1000}.$$
  - **No double counting:** `carbon_gco2e__combined__mean` in the dataset already includes host grid `CIF`; `simulator.py` never multiplies by grid intensity again.
- **Coverage & missing values:**
  - `ScenarioResult` stores `carbon_coverage`, `energy_coverage`, `water_coverage` in $[0, 1]$ plus `covered_lines` (`(task_key, length)` sets).
  - When metric coverage $= 0$, totals and stds return **`NaN`** (never misleading `0.0`).
  - When $0 < \text{coverage} < 1$, covered components sum honestly and explicit warnings quantify the excluded share. Missing `std` values do not silently count as zero variance.
  - **`savings_vs_current()` coverage guard (`HIGH-1`):** Relative `%` savings return **`NaN`** whenever baseline and alternative differ in covered share (`abs(cov_cur - cov_oth) > 1e-6`) or cover disjoint `(task_key, length)` task subsets.
- **Duplicate `task_key` & extreme/tiny volumes (`MED-2`, `LOW-1`, `LOW-2`):**
  - `_allocation_keys()` + `line_allocations` preserve every allocation cleanly without silent overwrites when multiple `TaskLine` items share a `task_key` at different output lengths.
  - `_resolve_volumes()` and `_project()` guard finite floating-point overflow (raising clean `ValueError` rather than `OverflowError` at `1e308`).
  - `_fmt_query_count()` formats positive sub-integer query counts with decimals (`0.33`) instead of rounding them to `0`.

---

## 4. Files Changed (Pending Review on `feature/milestone-4.2-ecosimulator`)

| File | Summary of Changes |
|---|---|
| [simulator.py](file:///d:/mine/Piped/EcoPilot/EcoPilot/ecopilot/simulator.py) | Added `requests_per_day` & `operating_days_per_month` (preserving `volume_per_month`), workload normalization/validation, daily/monthly/annual totals + uncertainties for carbon/energy/water, coverage-aware `savings_vs_current()`, duplicate-`task_key` allocation disambiguation (`_allocation_keys`/`line_allocations`), overflow guards, sub-integer query formatting, `EXPLICIT_FORMULAS`, and `DecisionEngine` constraint passthrough. |
| [simulator_ui.py](file:///d:/mine/Piped/EcoPilot/EcoPilot/ecopilot/ui/simulator_ui.py) | Added daily request + operating days inputs, optional TTFT/budget constraints, Daily/Monthly/Annual horizon selector, dynamic Carbon (`kg CO₂e`) / Energy (`kWh`) / Water (`L`) headline tiles, deduplicated cross-scenario warnings, `width="stretch"` compatibility, multi-horizon summary & coverage table, and measured-vs-extrapolated disclosures. |
| [viz.py](file:///d:/mine/Piped/EcoPilot/EcoPilot/ecopilot/viz.py) | Added `_fmt_bar_value()` in `scenario_bars()` so small daily projections show readable decimals instead of rounding to `0` and `NaN` totals render `n/a`. |
| [test_ecopilot.py](file:///d:/mine/Piped/EcoPilot/EcoPilot/tests/test_ecopilot.py) | Preserved all 39 Stage 3 + Milestone 4.1 tests and added 5 Milestone 4.2 tests (`44` total) covering hand-calculated multi-horizon totals, uncertainty bounds, `NaN`/partial/asymmetric-coverage savings (`HIGH-1`), duplicate `task_key` routing (`MED-2`), overflow & tiny-volume guards (`LOW-1`/`LOW-2`), backward compatibility, and UI import. |

*(No dataset files or unrelated modules were modified.)*

---

## 5. Verified Sample & Automated Check Results

**Sample projection on `data/master_environmental_dataset.csv`** (`10,000` req/day × `22` days/mo = `220,000`/mo = `2,640,000`/yr; default mix: `40%` coding Medium, `30%` general Short, `20%` reasoning Long, `10%` tool use Long; baseline `GPT-5 (high)`):
- **Current deployment:** `70.09 kg/day` · `1,542.0 kg/mo` · **`18,503.5 ± 6,361.4 kg CO2e/yr`** (`54,422.1 kWh`, `251,313.7 L`, `100%` coverage).
- **Conservative (`95%`):** `10.54 kg/day` · `231.9 kg/mo` · **`2,783.3 ± 769.6 kg CO2e/yr`** (upper bound `1,176.4 kg`), **`85.0%` CO2e reduction**.
- **Aggressive (`85%`):** `6.86 kg/day` · `151.0 kg/mo` · **`1,811.7 ± 331.7 kg CO2e/yr`** (upper bound `560.0 kg`), **`90.2%` CO2e reduction**.

| Verification Command | Dataset | Result |
|---|---|---|
| `.\.venv\Scripts\pytest.exe tests/ -v` | Official (`master_environmental_dataset.csv`) | **`44 passed`** in `27.81s` |
| `.\.venv\Scripts\pytest.exe tests/ -v` | Synthetic (`synthetic_environmental_dataset.csv`) | **`44 passed`** in `29.56s` |
| `.\.venv\Scripts\python.exe scripts/validate_data.py` | Both official & synthetic CSVs | Exit code `0` (`0` failures on both) |
| Streamlit `AppTest` (`simulator_ui` across Carbon/Energy/Water) | Official (`master_environmental_dataset.csv`) | **`0` exceptions**; dynamic `kg CO₂e` / `kWh` / `L` cards, `4` deduplicated warnings |

---

## 6. Known Limitations

- Cross-model independence used in $\sigma_{\text{quad-by-model}}$ is an empirical approximation rather than observed independence (shared host/hardware constants create positive correlation, so quadrature acts as a lower bound and $\sigma_{\text{systematic}}$ as the upper bound).
- `"general"` (`Short`) traffic evaluates `intelligence_index`, which contains a longitudinal recalibration boundary on `2026-01-07` (`-23.0` median pts); `era_warnings` flag this boundary transparently.
- Dataset per-query numbers represent modelled Combined estimates at fixed output token buckets (`300`, `1,000`, `1,500`, `2,000` tokens), not metered telemetry of live production prompts.
- Extrapolations assume constant workload shares, snapshot parameters, and batching efficiency across the projected horizon; real provider grid intensities and traffic patterns vary dynamically.
- UI styling across pages remains in the baseline light theme until **Milestones 4.3–4.4**.
