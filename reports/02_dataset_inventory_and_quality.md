# 02 — Dataset Inventory, Data Quality, Metrics & Benchmark Coverage

All numbers below are **measured facts** obtained directly by inspecting `D:\mine\Piped\EcoPilot\EcoPilot\data\master_environmental_dataset.csv` using `pandas 2.0.3`.

---

## 1. Dataset Inventory & Structure

- **File:** `data/master_environmental_dataset.csv` (`75,253,272` bytes / `71.77 MiB`)
- **Dimensions:** `59,926` rows × `109` columns
- **Temporal span:** `402` distinct `SnapshotDate` values from `2025-09-10` to `2026-11-18` (`0` date parse failures). Note: dates extend into Nov 2026 (consistent with the dataset's provided snapshot timeline).
- **Models & Providers:** `82` unique `Model` names across `8` `Company` providers:
  - `OpenAI` (`25,861` rows; `31` models at latest snapshot)
  - `Meta` (`12,956` rows; `14` models)
  - `Anthropic` (`6,217` rows; `10` models)
  - `DeepSeek` (`4,309` rows; `9` models)
  - `xAI` (`4,059` rows; `7` models)
  - `Google` (`3,025` rows; `4` models)
  - `Mistral AI` (`2,761` rows; `6` models)
  - `Moonshot` (`738` rows; `1` model)
- **Hosts (`6`):** `Azure` (`29,748` rows; `38` models), `AWS` (`14,598`; `16`), `Anthropic` (`6,217`; `10`), `xAI` (`4,059`; `7`), `Google` (`3,025`; `4`), `DeepSeek` (`2,279`; `7`).
- **Hardware (`4`):** `DGX H200/H100` (`51,680`), `TPU V6e` (`3,025`), `DGX A100` (`2,942`), `DGX H800` (`2,279`).
- **Size categories (`5`):** `Large` (`35,039` rows; `52` models), `Medium` (`13,924`; `17`), `Micro` (`4,516`; `5`), `Small` (`4,417`; `6`), `Nano` (`2,030`; `2`).
- **Output length categories (`4`):** `Long` (`1,500` tokens, `22,672` rows), `Medium` (`1,000` tokens, `18,848`), `Short` (`300` tokens, `13,933`), `Extra Long` (`2,000` tokens, `4,473`).

### Column Families (109 total columns)
1. **Identification (10):** `SnapshotDate`, `Model`, `API ID`, `Company`, `Size`, `Hardware`, `Host`, `ContextWindow`, `length`, `Query Length`.
2. **Quality Benchmarks (22):** `Artificial Analysis Intelligence Index`, `GPQA Diamond (Scientific Reasoning)`, `Humanity's Last Exam (Reasoning & Knowledge)`, `MMLU-Pro (Reasoning & Knowledge)`, `MMMU-Pro (Visual Reasoning)`, `CritPt (Physics Reasoning)`, `LiveCodeBench (Coding)`, `SciCode (Coding)`, `HumanEval (Coding)`, `Terminal-Bench Hard (Agentic Coding & Terminal Use)`, `𝜏²-Bench Telecom (Agentic Tool Use)`, `APEX-Agents-AA`, `GDPval-AA`, `AIME 2024 (Competition Math)`, `AIME 2025 (Competition Math)`, `Math 500 (Competition Math)`, `IFBench (Instruction Following)`, `AA-LCR (Long Context Reasoning)`, `AA-OmniscienceAccuracy`, `AA-OmniscienceNon-HallucinationRate`, `ArtificialAnalysisOmniscience Index`, `Chatbot Arena`.
3. **Performance (11):** `First AnswerToken (s)`, `MedianFirst Chunk (s)`, `P5First Chunk (s)`, `P25First Chunk (s)`, `P75First Chunk (s)`, `P95First Chunk (s)`, `MedianTokens/s`, `P5Tokens/s`, `P25Tokens/s`, `P75Tokens/s`, `P95Tokens/s`.
4. **Infrastructure (9):** `GPUs Power Draw`, `Non-GPUs Power Draw`, `Max GPU Power Utilization`, `Min GPU Power Utilization`, `Non-GPU Power Utilization`, `PUE`, `WUE (Site)`, `WUE (Source)`, `CIF`.
5. **Per-Query Impact (30):** `[Mean | Std] [Min | Max | Combined] [Energy (Wh) | Carbon (gCO2e) | Water (Site, mL) | Water (Source, mL) | Water (Site & Source, mL)]`.
6. **Projections (9):** `[Energy Consumption (MWh) | Carbon Emissions (TonsCO2e) | Water Consumption (Kiloliter)] of [1 | 50 | 100] Billion Prompts`.
7. **Equivalents (18):** `[Atlantic Flight | Gasoline Car | Household Energy | University Energy | Olympic Swimming Pools | People Annual Drinking Water] Equiv. – [1B | 50B | 100B] Prompts (...)`.

*(Note: `schema.py` previously counted 110 fields because it listed both `tau_bench` and `telecom` separately for `𝜏²-Bench Telecom`.)*

---

## 2. Data-Quality Report

Running `scripts/validate_data.py` on the unmodified codebase surfaced **3 hard failures** and **3 warnings**:

1. **CRITICAL — Schema Resolution Mismatch (Code Bug vs Real CSV):**
   - `ecopilot/schema.py` resolved only **68 / 110** fields (`42` unresolved):
     - **Quality:** `8 / 23` resolved (`15` unresolved because the real CSV appends category labels like `(Coding)`, `(Scientific Reasoning)`, `(Competition Math)`, uses `𝜏²-Bench Telecom (Agentic Tool Use)`, etc.).
     - **Projections:** `0 / 9` resolved (e.g., real CSV uses `(TonsCO2e)`, `(Kiloliter)`).
     - **Equivalents:** `0 / 18` resolved (real CSV uses en-dash `–` and scale suffixes like `– 1B Prompts (TonsCO2e)`).
   - **Impact:** In the existing app, **Coding, Reasoning & analysis, and Mathematics tasks are completely disabled (`0` benchmarks usable)**.
2. **Duplicate `(Model, SnapshotDate, length)` Rows (`519` rows):**
   - Caused by `DeepSeek R1 (DeepSeek)` and `DeepSeek V3 (DeepSeek)` appearing with both `128k` and `64k` `ContextWindow` on the same `SnapshotDate` and `length`.
   - `data.py` currently uses `idxmax()` without sorting/deduplicating by `ContextWindow`, picking an arbitrary context-window variant.
3. **Shared `API ID` Across Model Variants (`11` API IDs):**
   - Reasoning effort levels (`GPT-5 (high)/(medium)/(low)/(minimal)`) and host/context variants share the same `API ID`. Keying on `Model` avoids collapsing distinct reasoning levels, though the `519` `(Model, SnapshotDate, length)` duplicates also need deterministic disambiguation.
4. **Placeholder Strings (`"--"`) and Unicode Minus (`"−"`):**
   - String benchmark columns use `"--"` for unpublished/missing scores. For example, `Chatbot Arena` has `386` non-null entries (`0.6%`), **all `"--"`** (`0.0%` numeric), which caused `data.py`'s raw `.isna().all()` check to emit a false warning.
   - `ArtificialAnalysisOmniscience Index` contains Unicode minus signs (`'−11'`, `'−14'`), which fail standard `pd.to_numeric` unless `'−'` is normalized to `'-'`. Also note this index is **not** on a `0–100` scale!
5. **Snapshot Incompleteness Over Time:**
   - The globally latest date (`2026-11-18`) covers only **`61 / 82` models** (`74.4%`). Across all 402 dates, model counts range from `50` (min) to `69` (max), median `61`. Using each model's own latest snapshot preserves all `82` models, but introduces **snapshot age differences** (some models' latest data is from Sept 2025 vs Nov 2026).

---

## 3. Missing-Value & Reliability Analysis

- **Environmental Impact & Performance Missingness:**
  - `Performance` (`First AnswerToken (s)`, `MedianTokens/s`, etc.): **`0.00%` missing** (`59,926 / 59,926`).
  - `Infrastructure` (`CIF`, `PUE`, `WUE`, power/utilization): **`0.00%` missing** (`59,926 / 59,926`).
  - `Per-query impact`, `Projections`, `Equivalents`: **`0.01%` missing** — exactly **`5` rows** out of `59,926` (`GPT-5 nano (minimal)` on `2025-11-06`, `GPT-4o (ChatGPT)` on `2025-11-14/15/16`, `Gemini 2.5 Flash (Vertex)` on `2026-02-26`, all at `Short` length). Zero negative values in Mean columns.
- **Reported Uncertainty (`Std / Mean`):**
  - `Std Combined Carbon / Mean Combined Carbon` has a **median of `21%`** and **p95 of `54%`**. Around `196–256` rows have `Std = 0` (no variation or single-point estimate).
  - **Limitation:** The CSV does not document whether `Std` represents temporal variance across runs, hardware/batching scenario spread, or benchmark-token variance. EcoPilot treats it strictly as *reported variation* and surfaces it rather than hiding it.

---

## 4. Environmental Metric Definitions, Units & Physics Cross-Checks

All environmental impact metrics in the dataset are **per-query modelled estimates**, reported under three scenarios (`Min`, `Max`, `Combined`) with `Mean` and `Std`:

| Metric | Column (`Combined Mean`) | Unit | Measured Range (All rows) | Median (All rows) |
|---|---|---|---|---|
| **Energy** | `Mean Combined Energy (Wh)` | `Wh / query` | `0.0424` – `62.61` | `3.155` |
| **Carbon** | `Mean Combined Carbon (gCO2e)` | `gCO2e / query` | `0.0129` – `25.83` | `1.078` |
| **Water (Site)** | `Mean Combined Water (Site, mL)` | `mL / query` | `0.0067` – `40.67` | `0.761` |
| **Water (Source)** | `Mean Combined Water (Source, mL)` | `mL / query` | `0.1332` – `259.0` | `13.48` |
| **Water (Total)** | `Mean Combined Water (Site & Source, mL)` | `mL / query` | `0.1399` – `299.6` | `14.20` |
| **Latency (TTFT)** | `First AnswerToken (s)` | `s` | `0.23` – `232.4` | `2.90` |
| **Throughput** | `MedianTokens/s` | `tokens / s` | `7.0` – `1,079` | `87.95` |

### Verified Internal Physics & System Boundaries (Measured Facts)
1. **Carbon already embeds grid intensity (`CIF`):** Across all `59,921` non-null rows, `Carbon / (Energy_Wh × CIF)` has min `1.0000`, median `1.0000`, max `1.0000` (`100.00%` within 5%). Note that `1 Wh × 1 kgCO2e/kWh = 1 gCO2e`. **Rule:** Never multiply per-query carbon by CIF again (prevents double counting).
2. **Combined scenario definition:** `Combined == 0.5 × (Min + Max)` holds within 1% on **`100.00%`** of `59,921` rows.
3. **Total water additivity:** `Water (Site & Source) == Water (Site) + Water (Source)` holds within 1% on **`100.00%`** of `59,921` rows.
4. **Site water boundary nuance:** `Water Site / (Energy_Wh × WUE_site)` has a median of `0.8929` (range `0.6667–0.9174`), which equals `1 / PUE` (`1/1.12 ≈ 0.893`). That indicates `PUE` is already included in `Energy (Wh)` while `WUE (Site)` applies to IT energy—consistent with standard data-center accounting and confirming no manual recomputation is needed when using dataset water columns directly.
5. **Infrastructure variability within hosts:** `PUE` (`1.09–1.50`) and `WUE (Site)` (`0.18–1.20`) are constant per host (`0` hosts vary), whereas `CIF` (`0.231–0.600`), `WUE (Source)` (`1.10–6.016`), and GPU/Non-GPU utilization vary within 3 hosts (likely reflecting model/hardware or temporal updates).

---

## 5. Benchmark Coverage Analysis (`82` Models, Latest Snapshot at `Medium` Length)

After stripping `"%"` and treating `"--"` as `NaN`:

| Benchmark | Row Numeric % | Latest-Model Numeric % (n=82) | Observed Score Range | Usability Assessment |
|---|---|---|---|---|
| `GPQA Diamond (Scientific Reasoning)` | `84.1%` | **`89.0%`** | `20.0 – 88.0` | **High** — Primary Reasoning yardstick |
| `Humanity's Last Exam` | `83.5%` | **`87.8%`** | `3.0 – 27.0` | **High** — Hard Reasoning (very low ceiling) |
| `SciCode (Coding)` | `83.7%` | **`87.8%`** | `2.0 – 47.0` | **High** — Scientific Coding |
| `LiveCodeBench (Coding)` | `83.5%` | **`86.6%`** | `2.0 – 90.0` | **High** — Primary Coding yardstick |
| `𝜏²-Bench Telecom (Agentic Tool Use)` | `83.1%` | **`80.5%`** | `0.0 – 93.0` | **High** — Primary Tool Use yardstick |
| `AA-LCR (Long Context Reasoning)` | `81.3%` | **`79.3%`** | `0.0 – 76.0` | **High** — Primary Long Context yardstick |
| `Terminal-Bench Hard` | `79.0%` | **`78.0%`** | `0.0 – 43.0` | **High** — Agentic Terminal/Coding |
| `IFBench (Instruction Following)` | `74.0%` | **`74.4%`** | `23.0 – 75.0` | **High** — Primary Instruction yardstick |
| `Artificial Analysis Intelligence Index` | `73.4%` | **`73.2%`** | `6.0 – 70.0` | **High** — General composite (caveat: check version drift) |
| `AIME 2025 (Competition Math)` | `69.9%` | **`67.1%`** | `0.0 – 97.0` | **High** — Primary Math yardstick |
| `CritPt (Physics Reasoning)` | `58.1%` | **`65.9%`** | `0.0 – 7.0` | **Medium** — Extreme floor/ceiling compression |
| `AA-OmniscienceAccuracy` | `51.9%` | **`62.2%`** | `7.0 – 41.0` | **Medium** — Factuality/knowledge |
| `AA-OmniscienceNon-HallucinationRate` | `40.3%` | **`59.8%`** | `7.0 – 75.0` | **Medium** — Hallucination resistance |
| `GDPval-AA` | `44.1%` | **`57.3%`** | `0.0 – 41.0` | **Medium** — Professional task eval |
| `MMMU-Pro (Visual Reasoning)` | `40.2%` | **`39.0%`** | `29.0 – 75.0` | **Low** — Visual reasoning subset only |
| `MMLU-Pro (Reasoning & Knowledge)` | `20.6%` | **`12.2%`** | `40.0 – 87.0` | **Low** — Legacy/retired benchmark |
| `AIME 2024 (Competition Math)` | `10.2%` | **`4.9%`** | `11.0 – 89.0` | **Very Low** — Replaced by AIME 2025 |
| `Math 500 (Competition Math)` | `10.4%` | **`4.9%`** | `74.0 – 98.0` | **Very Low** — Legacy/saturated |
| `HumanEval (Coding)` | `9.4%` | **`3.7%`** | `90.0 – 97.0` | **Very Low** — Legacy/saturated |
| `ArtificialAnalysisOmniscience Index` | `2.9%` positive | **`3.7%`** (has `−` values) | `−14 – 4` | **Avoid as 0–100** — Signed non-0-100 scale |
| `APEX-Agents-AA` | `0.2%` | **`1.2%`** | `14.0 – 14.0` | **Unusable** — Virtually empty |
| `Chatbot Arena` | `0.0%` | **`0.0%`** | `N/A` | **Empty** (`386` `"--"` placeholders) |

**Key Takeaway:** Every one of EcoPilot's 7 task categories has a strong primary benchmark with **67%–89% model coverage** once `schema.py` is fixed (`LiveCodeBench` 86.6%, `GPQA Diamond` 89.0%, `AIME 2025` 67.1%, `IFBench` 74.4%, `AA-LCR` 79.3%, `𝜏²-Bench Telecom` 80.5%, `Intelligence Index` 73.2%). Legacy benchmarks (`HumanEval`, `MMLU-Pro`, `Math 500`, `AIME 2024`) have <13% latest-snapshot coverage and must not be mixed with modern benchmarks.
