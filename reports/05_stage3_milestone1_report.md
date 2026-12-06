# 05 — Stage 3 Milestone 1 Implementation Report: Core Pipeline Repair & Foundation

**Status:** Complete (All 7 Milestone 1 completion criteria met and verified by actual execution).

---

## 1. Objective & Scope

Milestone 1 repaired EcoPilot's data pipeline and recommendation engine so the platform operates reliably and honestly on the official `data/master_environmental_dataset.csv` (`59,926 × 109`) inside a dedicated Python virtual environment, without yet modifying Stage 4 UI pages.

---

## 2. Environment Setup (`.venv`)

- **Base interpreter:** `C:\Program Files\QGIS 3.40.4\apps\Python312\python.exe` (`Python 3.12.9`, avoiding the Windows Store stub and the `Python 3.8.10` Spyder installation).
- **Virtual environment:** Created isolated `.venv` at `D:\mine\Piped\EcoPilot\EcoPilot\.venv` (ignored by `.gitignore`).
- **Pinned dependencies in `requirements.txt`:**
  - `pandas==2.3.3`
  - `numpy==2.2.6`
  - `streamlit==1.68.0`
  - `plotly==5.24.1`
  - `pytest==9.2.0`
- **Documentation:** Updated `README.md` with Windows PowerShell `.venv` setup, validation, test, and run commands.
- **Original datasets:** Both `data/master_environmental_dataset.csv` and `data/synthetic_environmental_dataset.csv` remain untouched.

---

## 3. Changes Implemented & Why

### A. Schema Resolution (`ecopilot/schema.py`)
- **Problem found in Stage 1:** The original `schema.py` resolved only `68 / 110` logical fields on `master_environmental_dataset.csv` (`42` unresolved), disabling `Coding`, `Reasoning & analysis`, and `Mathematics`.
- **Fix:** Added exact real-CSV column names (category-suffixed benchmarks such as `GPQA Diamond (Scientific Reasoning)`, `LiveCodeBench (Coding)`, `𝜏²-Bench Telecom (Agentic Tool Use)`, projection unit suffixes `(MWh)` / `(TonsCO2e)` / `(Kiloliter)`, and en-dash `–` equivalent headers) while preserving backward-compatible aliases for `synthetic_environmental_dataset.csv`.
- **Additional guards:**
  - Added `NON_PERCENT_BENCHMARKS = frozenset({"omniscience_index"})` to distinguish signed indices from `0–100` percentages.
  - Added `unmapped_columns()` to verify 100% physical CSV header coverage.
- **Result:** `109 / 109` columns resolve on `master_environmental_dataset.csv` (`10/10` Identification, `22/22` Quality, `11/11` Performance, `9/9` Infrastructure, `30/30` Per-query impact, `9/9` Projections, `18/18` Equivalents) and `110 / 110` resolve on `synthetic_environmental_dataset.csv`.

### B. Data Cleaning, Deduplication & Era-Shift Detection (`ecopilot/data.py`)
- **`clean_numeric_series()`:** Normalizes Unicode minus `"\u2212"` (`"−"`) to `"-"`, strips `"%"` and `","`, and converts placeholder tokens (`"--"`, `"-"`, `"N/A"`, `"na"`, `"null"`, `"none"`, `"nan"`, `""`) to `NaN` before numeric coercion.
- **Deterministic duplicate resolution (`_deduplicate()` & `DuplicateAudit`):**
  - On `master_environmental_dataset.csv`, `519` extra rows across `501` `(model, snapshot_date, length)` groups exist (`DeepSeek R1 (DeepSeek)`, `DeepSeek R1 (DeepSeek) [128k]`, `DeepSeek V3 (DeepSeek)` — `54` groups differing by `ContextWindow` `128k` vs `64k`, plus `447` groups sharing `128k` with differing benchmark/impact metrics).
  - Resolves deterministically in order-invariant fashion: largest `ContextWindow` (parsed via `parse_context_window_tokens()`), then highest non-null benchmark count, then highest `Intelligence Index`, preserving original row order on exact ties.
  - Logs full counts and affected models into `ValidationReport` instead of silently dropping records.
  - Ensures `impact_table()` sorts by `snapshot_date` before `aggfunc="last"` and `impact_for()` never falls back silently across lengths.
- **Data-driven era-shift detection (`_detect_benchmark_era_shifts()`):**
  - Without hardcoding any date, detects longitudinal methodology discontinuities where `>= 2` models jump by `>= 15` points on `intelligence_index` on the same snapshot date while reference task benchmarks (`GPQA Diamond`, `LiveCodeBench`) change by `<= 2` points.
  - Dynamically detected `2026-01-07` (`30` models, `median Δ -23.0`) on the real dataset.
- **Validation accuracy:** Updated Chatbot Arena validation to check cleaned numeric values (`0% numeric (placeholders only) — pass`), and kept missing environmental impact values (`5` `Short`-length rows, `0.01%`) as `NaN` (never imputed to zero).

### C. Recommendation Engine & Agent Budget Guard (`ecopilot/engine.py`, `ecopilot/agent.py`)
- **Approved priority profile weights (`PRIORITY_PROFILES` & `resolve_profile()`):**
  - `green` / `eco`: `impact 70% · quality 20% · latency 10%`
  - `balanced`: `impact 40% · quality 40% · latency 20%`
  - `quality` / `intelligence`: `impact 20% · quality 70% · latency 10%`
  - Added optional `custom_weights` support (validated non-negative, normalized to sum to 1.0).
- **Environmental budget & safety guards (`max_impact`):**
  - Added optional `max_impact` constraint (in the chosen metric's unit) in Stage 1 filtering, with explicit input validation (`ValueError` on invalid `<= 0` limits or out-of-range thresholds).
  - Stage 1 explicitly rejects `NaN` or `<= 0` impact values (`"missing or non-positive ... data (never treated as zero)"`) so missing/zero data can never win an environmental ranking.
- **Snapshot-era reliability warnings:**
  - `Recommendation.era_warnings`, `explain()`, and `confidence()` surface both wide snapshot spans (`>90` days) and dynamically detected benchmark methodology shifts (`intelligence_index` on `2026-01-07`).
- **Agent budget & precision bugfix (`ecopilot/agent.py`):**
  - Baseline tests exposed two bugs on the real dataset: (1) `Attempt.cost_g` was rounded to 4 decimals while `total_cost_g` was unrounded, causing float-comparison drift; (2) `if passed:` executed before `if exceeded:`, allowing an attempt over budget to be marked `validated_by`!
  - Fixed `run_case()` to enforce `cumulative + cost > budget` *before* admitting an attempt and store unrounded floats in `Attempt`.

### D. Expanded Test Suite (`tests/test_ecopilot.py`)
- Expanded from `23` tests to **`32` tests**, adding regression and edge-case tests for:
  - `109/109` CSV column resolution on real dataset;
  - `"--"`, `"−"`, `"%"`, `","`, `"N/A"` numeric parsing;
  - order-invariant duplicate resolution & zero residual `(model, snapshot_date, length)` duplicates;
  - `NaN` and `0.0` environmental impact rejection;
  - approved `70/20/10`, `40/40/20`, `20/70/10` weights & aliases;
  - `max_impact` environmental budget filtering & invalid input `ValueError` checks;
  - identical scores & empty eligible set edge cases;
  - snapshot-era warning detection;
  - `Carbon ≈ Energy × CIF`, `Combined == 0.5 × (Min + Max)`, and `Water Total == Site + Source` physical consistency.

---

## 4. Verification Results (Executed in `.venv`)

1. **`pytest tests/ -v`:** **`32 passed`** in `13.20s` (up from `8 failed, 15 passed` at baseline).
2. **`python scripts/validate_data.py` (official `master_environmental_dataset.csv`):** Exit code `0`, **`0` failures**, `109/109` columns mapped, all `7/7` tasks usable, `100.0%` `carbon ≈ energy × CIF` within 5%. (3 informational `[WARN]` items: `519` resolved raw duplicates, `61/82` models on global latest date, and `2026-01-07` Intelligence Index methodology shift).
3. **`python scripts/validate_data.py data/synthetic_environmental_dataset.csv`:** Exit code `0`, **`0` failures**, `110/110` columns mapped, all `7/7` tasks usable.

---

## 5. Remaining Limitations (Handed Over to Stage 4)

- **UI pages (`ecopilot/ui/*.py` & `ecopilot/viz.py`) were intentionally NOT modified in Milestone 1:**
  - `ecopilot/ui/methodology.py` still displays the old `0.8/0.1/0.1` weight table in static markdown text.
  - `ecopilot/ui/router.py` does not yet expose the new `max_impact` environmental budget input or `era_warnings` banner.
  - `app.py` and `viz.py` still use the light theme and land on `Home` rather than the dark theme + `Smart Router` landing experience.
  - Stage 4 modules (`Quality Premium`, `Model Substitution Analysis`, `Sensitivity Analysis`, `Automatic Insight Discovery`, updated `EcoSimulator` daily/operating-days inputs) remain for Stage 4.
