# 03 — Initial Exploratory Data Analysis & Potential Discoveries

In accordance with Stage 1 guidelines, every statement below explicitly distinguishes **Measured Facts** (directly observed in `master_environmental_dataset.csv`), **Estimates**, **Assumptions**, and **Hypotheses**.

---

## 1. Initial Exploratory Data Analysis (Medium Output Length, 82 Models)

Using each model's own latest snapshot at `Medium` output length (`1,000` output tokens):

- **Extreme Environmental Spread (Measured Fact):**
  - **Carbon (`gCO2e / query`):** `0.0332` (`Llama 3.1 8B`) to `20.7646` (`DeepSeek R1 (DeepSeek)`), median `1.1103` — a **`625.2×` spread** per query for the exact same `1,000`-token output length!
  - **Energy (`Wh / query`):** `0.1107` (`Llama 3.1 8B`) to `34.6076` (`DeepSeek R1 (DeepSeek)`), median `3.2969` — a **`312.6×` spread**.
  - **Water (`mL / query`):** `0.5843` (`Llama 3.1 8B`) to `240.8995` (`DeepSeek R1 (DeepSeek)`), median `15.6707` — a **`412.3×` spread**.
- **Notice why Carbon spread (`625×`) exceeds Energy spread (`313×`) (Measured Fact + Inference):**
  - `DeepSeek` host has one of the highest `CIF` values (up to `0.600 kgCO2e/kWh`), whereas other hosts operate down to `0.231 kgCO2e/kWh`. Thus hardware/model energy and host grid carbon intensity compound multiplicatively.
- **Latency (`First AnswerToken (s)`) Skew (Measured Fact):**
  - Across all rows, TTFT spans `0.23s` to `232.4s` (median `2.90s`, p95 `78.31s`). Reasoning models (`DeepSeek R1`, `GPT-5 (high)`, `GPT-5.1 (high)`) have TTFTs of `19s–101s` because "First AnswerToken" includes thinking time.

---

## 2. High-Signal Discoveries & Useful Patterns

### Discovery 1: Huge Dominated Models & Immediate Substitution Wins (Measured Fact)
Looking at top-performing models on `Artificial Analysis Intelligence Index` ($\ge 50$) at `Medium` length:
- `GPT-5.1 (high)` (`OpenAI`, `Azure`) scores **`70.0`** on Intelligence Index, **`87%`** on LiveCodeBench, **`87%`** on GPQA Diamond, at **`1.888 gCO2e / query`** (`19.46s` TTFT).
- `DeepSeek R1 (DeepSeek)` scores **`54.0`** on Intelligence Index at **`20.765 gCO2e / query`** (`101.44s` TTFT).
- `DeepSeek R1 (DeepSeek) [128k]` scores **`66.0`** on Intelligence Index (`86%` LiveCodeBench, `84%` GPQA) at **`14.412 gCO2e / query`** (`69.87s` TTFT).
- `Gemini 2.5 Pro (AI_Studio)` (`Google`) scores **`60.0`** on Intelligence Index at **`0.605 gCO2e / query`**.
- **Implication:** `DeepSeek R1 (DeepSeek)` emits **11.0× more carbon** and is **5.2× slower** than `GPT-5.1 (high)` while scoring **16 points lower** on Intelligence Index — a textbook **strictly dominated** model. Replacing it with `Gemini 2.5 Pro (AI_Studio)` or `GPT-5.1 (high)` delivers higher Intelligence Index at **91%–97% lower carbon** (measured on each model's latest snapshot).

### Discovery 2: Reasoning-Effort Variants Offer Tunable Quality-vs-Carbon Knobs (Measured Fact + Hypothesis)
- The dataset explicitly separates reasoning effort levels sharing an `API ID`, e.g., `GPT-5 (high)` / `(medium)` / `(low)` / `(minimal)`, `GPT-5 mini (high)` / `(medium)` / `(minimal)`, `GPT-5.1` vs `GPT-5.1 (high)`.
- Comparing `GPT-5.1` (`Intel=43`, `LiveCodeBench=49%`, `GPQA=64%`, **`0.867 gCO2e`**, **`0.83s` TTFT**) vs `GPT-5.1 (high)` (`Intel=70`, `LiveCodeBench=87%`, `GPQA=87%`, **`1.888 gCO2e`**, **`19.46s` TTFT**):
  - **Quality Premium (Measured Estimate):** Moving from `GPT-5.1` to `GPT-5.1 (high)` adds `+1.021 gCO2e` (`2.18×` carbon) and `+18.6s` latency for `+27` Intelligence Index points (**`0.038 gCO2e` per point**) and `+38` LiveCodeBench points (**`0.027 gCO2e` per point**).
  - **Hypothesis to quantify in Stage 3:** On tasks where `GPT-5.1` already clears a user's quality threshold, routing to `GPT-5.1` saves `54%` carbon and `96%` latency; where high coding/reasoning quality is required, `GPT-5.1 (high)` has a remarkably *low* Quality Premium compared to `DeepSeek V3.2 Speciale` (`7.63 gCO2e` for `LiveCodeBench=90%` vs `GPT-5.1 (high)`'s `1.89 gCO2e` for `87%`, which costs `+5.74 gCO2e` for `+3` points = **`1.91 gCO2e / point`**, 71× steeper!).

### Discovery 3: Water Footprint Is Dominated by Indirect Source Water (Measured Fact)
- Across the dataset, median `Water (Site)` is **`0.76 mL/query`**, whereas median `Water (Source)` is **`13.48 mL/query`** (`94.7%` of total `14.20 mL/query` water!).
- **Insight for EcoPilot:** Focusing only on data-center cooling (`Site` water) misses ~95% of the total water footprint caused by upstream electricity generation (`Source` water). Surfacing the Site vs Source breakdown in EcoExplorer is scientifically valuable and prevents misleading comparisons.

### Discovery 4: Snapshot Methodology Drift on `Artificial Analysis Intelligence Index` (Measured Fact + Hypothesis)
- **Measured anomaly observed:** `GPT-5.1 (high)` on `2025-11-21` has `Intelligence Index = 70.0` (`GPQA=87%`, `LiveCodeBench=87%`), whereas `GPT-5 (high)` on `2026-11-18` has `Intelligence Index = 45.0` despite having `GPQA=85%` and `LiveCodeBench=85%`!
- **Hypothesis:** Artificial Analysis likely recalibrated/updated its composite `Intelligence Index` formula between late 2025 and late 2026, whereas individual task benchmarks (`GPQA Diamond`, `LiveCodeBench`, `AIME 2025`, `IFBench`) remained comparable percentages.
- **Actionable Risk Mitigation:** Using task-specific benchmarks (`LiveCodeBench`, `GPQA Diamond`, `AIME 2025`, `IFBench`, `AA-LCR`, `𝜏²-Bench Telecom`) as primary quality gates—and checking/flagging snapshot-age disparities when using `Intelligence Index`—prevents comparing stale pre-recalibration `Intelligence Index` scores against post-recalibration scores!

### Discovery 5: Output Length Multiplies Impact Nonlinearly/Linearly Across Models (Hypothesis to verify in Stage 3)
- The dataset measures `4` explicit output token targets (`300`, `1,000`, `1,500`, `2,000`). Quantifying the exact per-model scaling from `Short` to `Extra Long` will strengthen both `EcoSimulator` and `Prompt Efficiency Assistant` (output-target lever).

### Discovery 6: Host/Infrastructure Efficiency Differences (Measured Fact)
- Hosting platforms differ markedly in `PUE` (`1.09` to `1.50`), `WUE (Site)` (`0.18` to `1.20`), and `CIF` (`0.231` to `0.600 kgCO2e/kWh`). Same-tier models hosted on cleaner grids (`Google`, `Azure`, `Anthropic`) systematically achieve lower carbon per Wh than hosts with higher `CIF` and `PUE`.
