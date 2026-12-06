# EcoPilot

Environmental intelligence for AI model selection. EcoPilot helps compare model quality, latency, and dataset-reported environmental impact, then explains the constraints behind a recommendation.

Built for the MindShift 3.0 Data Science & AI Hackathon (GDSC ENET'Com, Dec 5–6, 2026).

## Quick start

Requires Python 3.12 (verified locally with Python 3.12.9). From the repository root, in PowerShell:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python scripts\generate_synthetic_dataset.py
python scripts\validate_data.py data\synthetic_environmental_dataset.csv
streamlit run app.py
```

Open the local URL printed by Streamlit, usually `http://localhost:8501`. The synthetic file is generated locally and is sufficient for an offline demonstration once the dependencies are installed. To use another dataset, put a compatible CSV at `data/master_environmental_dataset.csv` or provide its path to the validator. The loader checks the official file first if it exists, then the synthetic fallback.

The pinned runtime dependencies are in [requirements.txt](requirements.txt). No API key is needed for the core app. Optional live Gemini features require network access and a user-provided `GEMINI_API_KEY`; see [Data disclosure](DATA_DISCLOSURE.md).

### Gemini setup and use

1. Create an API key in [Google AI Studio](https://aistudio.google.com/apikey).
2. Copy `.env.example` to `.env`, then set `GEMINI_API_KEY`. Optionally set
   `GEMINI_MODEL` to a model enabled for your project.
3. Export the values in your shell (or use a secrets manager) before launching
   Streamlit. EcoPilot does not load `.env` files automatically.

The default model in `ecopilot/ai.py` is `gemini-2.5-flash` (configurable via `GEMINI_MODEL`). Check Google's current [Gemini API pricing page](https://ai.google.dev/gemini-api/docs/pricing) and rate-limit documentation for project-level free-tier availability and limits. Free-tier prompts may be used by Google to improve its products, so do not submit confidential or personal information.

On **Smart Router**, enter a natural-language task and select **Analyze task
with Gemini AI**. EcoPilot validates the returned task category, output length,
priority profile, and requirements before applying suggestions to the
deterministic router. The router's environmental recommendation and metrics
remain dataset-backed calculations. Select **Explain recommendation with
Gemini AI** for a narrative grounded in verified engine results, or **Run
prompt via Gemini** for a live response from the connected Gemini model. The
latter sends the entered prompt to Google; recommendations for other providers
remain benchmark-only.

Without a key, or when Gemini times out, returns an error, or reaches quota,
rule-based classification and deterministic routing remain available. The UI
shows the AI failure. The API client uses Python's standard library, so no new
dependency is required. Never commit `.env` or `.streamlit/secrets.toml`.

## Features

- **Smart Router:** deterministic two-stage recommendation. It filters models that lack usable task benchmark data, fall below the quality threshold, lack positive impact data, or violate optional latency/impact constraints. It ranks remaining candidates under Green, Balanced, or Quality weights and shows eligibility and baselines.
- **EcoExplorer:** compares benchmark quality and environmental impact, including Pareto and dominator views.
- **EcoSimulator:** projects a workload using task mix, output lengths, and per-query dataset values. Results are modelled estimates, not metered organizational measurements.
- **Adaptive EcoAgent:** demonstrates validation-gated escalation using prerecorded outcomes; it does not run a live autonomous agent.
- **Prompt Assistant:** local text/token heuristics and prompt cleanup. Its token estimate is approximate and does not establish actual energy savings.
- **Data & Methodology:** validation results, provenance, coverage, formulas, and limitations.
- **Optional Gemini controls:** when deliberately invoked and configured, task analysis, recommendation explanation, and prompt execution call Google's Gemini API. The ranked model recommendation remains based on EcoPilot's deterministic engine; other providers' model recommendations are benchmark-only in this integration.

## Dataset

The app expects the 109-column schema documented in `ecopilot/schema.py`. The official CSV is not included in Git. Although one exists in the current working environment, its upstream source URL, terms, and redistribution permission are not documented here. Do not redistribute it until the organizer/provider supplies a verifiable source and license. See [data/README.md](data/README.md) for the clean-clone setup and [DATA_DISCLOSURE.md](DATA_DISCLOSURE.md) for data boundaries.

Generate and validate synthetic data:

```powershell
python scripts\generate_synthetic_dataset.py
python scripts\validate_data.py data\synthetic_environmental_dataset.csv
```

Synthetic values are generated from assumptions and are not observations about actual models or data centers. The official dataset's environmental values are described by the project as modelled estimates, not metered per-query measurements. EcoPilot does not impute missing benchmarks or impact values. Snapshot ages can differ because each model uses its latest available snapshot. Carbon already embeds grid intensity in the provided data and is not multiplied by CIF again.

## Architecture

```text
CSV (official, if separately supplied; otherwise generated synthetic CSV)
  -> ecopilot.data: resolve schema, normalize, validate, deduplicate, retain provenance
  -> ecopilot.tasks: task taxonomy and keyword classifier
  -> ecopilot.engine: quality/feasibility gates then deterministic weighted ranking
  -> ecopilot.pareto / analytics / simulator: comparison and scenario calculations
  -> Streamlit pages: router, explorer, simulator, agent demo, assistant, methodology

Optional user-triggered Gemini requests are isolated in ecopilot.ai and do not
replace dataset-based environmental scoring or the DecisionEngine ranking.
```

See [ARCHITECTURE.md](ARCHITECTURE.md), [DATA_METHODOLOGY.md](DATA_METHODOLOGY.md), and [DEMO_SCRIPT.md](DEMO_SCRIPT.md).

## License

The repository contains a tracked [MIT License](LICENSE) for the project. The project team should confirm it has authority to apply that license to all included code. Dataset rights are separate and remain unverified.
