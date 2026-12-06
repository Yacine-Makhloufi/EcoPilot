# EcoPilot 2-Minute Demonstration Script

## Before the demo

1. Install pinned dependencies and verify/generate the dataset as described in [README.md](README.md) (`data/master_environmental_dataset.csv` if provided, otherwise `data/synthetic_environmental_dataset.csv`).
2. Validate it with `python scripts/validate_data.py data/synthetic_environmental_dataset.csv`.
3. Launch with `streamlit run app.py` and open `http://localhost:8501`.
4. Confirm the sidebar badge (`OFFICIAL DATASET` or `SYNTHETIC FALLBACK DATA`). Do not present synthetic values as measured facts.
5. Leave Gemini unconfigured for a fully offline demo. If demonstrating optional Gemini controls, export `GEMINI_API_KEY` beforehand, disclose the external API call, and use only a non-confidential prompt.

## 2-Minute Jury Walkthrough

**0:00–0:25 — Problem & Integrity Rules (Smart Router Top)**
“AI teams rarely compare carbon, energy, water, quality, and latency together. EcoPilot enforces quality first, never imputes missing data, and never multiplies CIF twice.” Point to the three-pillar header and sidebar dataset provenance badge.

**0:25–1:05 — Smart Router (Core Decision + Optional Gemini AI)**
Click a preset (e.g. `📐 Math` or `💻 Coding`), or run **Analyze task with Gemini AI** if configured. Explain Stage 1 (quality threshold, TTFT, impact budget gates) and Stage 2 (weighted ranking across Green/Balanced/Quality). Highlight the winner rationale card, 8 telemetry KPIs, the **Live AI Execution & Provider Scope** badge distinguishing Gemini execution vs benchmark-only providers, and the unclipped 9-column alternatives table.

**1:05–1:35 — EcoExplorer & EcoSimulator**
Click **Scale in EcoSimulator** from Smart Router so task, output length, baseline, and constraints prefill automatically. Show the multi-horizon daily/monthly/annual projections and explicit calculation expanders. Mention **EcoExplorer** shows the Pareto frontier and strictly dominated quick-win models.

**1:35–2:00 — Adaptive EcoAgent & Data Methodology**
Briefly show **Adaptive EcoAgent** (validation-gated escalation under a carbon budget using pre-recorded demo validation outcomes) and **Data & Methodology** (109-column schema validation, snapshot eras, and exact `70/20/10`, `40/40/20`, `20/70/10` formulas). Close: “Every recommendation traces directly to verified inputs and deterministic constraints.”

## Optional Deep-Dive Notes (5–7 Minute Q&A Extension)

- **Prompt Assistant:** Local filler/repeat cleanup and dataset-backed comparison across `300 / 1,000 / 1,500 / 2,000` output token buckets (no claimed prompt-length energy savings).
- **Optional Gemini controls:** When `GEMINI_API_KEY` is configured and clicked, **Analyze task with Gemini AI**, **Explain recommendation with Gemini AI**, and **Run prompt via Gemini** call `gemini-2.5-flash` (or `GEMINI_MODEL`) without altering `DecisionEngine` scores; without a key, everything falls back offline seamlessly.
