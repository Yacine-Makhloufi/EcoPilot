# Architecture

## Runtime flow

```text
app.py (Streamlit navigation and theme)
  -> ecopilot.ui.state loads/caches EcoData
  -> ecopilot.data reads CSV, maps schema, normalizes, validates, deduplicates
  -> UI pages call local domain modules
       tasks.py       task taxonomy and deterministic keyword classifier
       engine.py      quality/feasibility filtering and deterministic ranking
       pareto.py      dominance and frontier analysis
       analytics.py   data-backed comparison and insight calculations
       simulator.py   workload projections and uncertainty aggregation
       agent.py       prerecorded validation-gated escalation demonstration
       prompt_assistant.py local token/redundancy heuristics
       viz.py         Plotly chart helpers
  -> ecopilot.ai      optional user-triggered Gemini REST requests
```

## Data loading

`EcoData.load()` checks the official CSV path followed by the generated synthetic CSV. `EcoData` resolves column aliases with `schema.py`, normalizes dates and numeric fields, deterministically resolves `(model, snapshot_date, length)` duplicates, and builds validation/provenance details. Missing values remain missing. Model views use each model's latest available snapshot at the selected output length.

## Recommendation engine

The router's deterministic recommendation code runs in `DecisionEngine.recommend`. It picks a usable task benchmark, filters candidates on benchmark presence, quality threshold/floor, valid impact, and optional latency/environmental budgets. It then ranks eligible candidates using the selected profile weights, with log-normalized impact and bounded latency. Explanation and baseline facts are derived from the same recommendation object. Optional Gemini analysis may suggest task/profile/length after explicit user action; Gemini narrative is separate from scoring and does not alter the engine's winner.

## Optional external API boundary

`ecopilot.ai` uses Python standard-library HTTP to call Google's Gemini `generateContent` endpoint. UI requests require an explicit button action and a configured key from the environment or Streamlit secrets. Without a key, the local flow reports the missing-key state. If enabled, prompts are transmitted to Google; no other provider inference API is connected. Keep secrets out of source control. Core scoring and environmental calculations remain local.

## User interface

`app.py` sets page configuration, injects the visual theme, obtains shared data, and declares seven Streamlit pages. Page renderers live in `ecopilot/ui/`. Data status is exposed in the sidebar. The application is a single-process local Streamlit app with no database or service backend.

## State and persistence boundaries

`ecopilot.ui.state` caches `EcoData` and `DecisionEngine` with `st.cache_resource`; widget selections and selected demo state use Streamlit session state. The reviewed application modules read the CSV and calculate in memory. The synthetic generator is the explicit path that writes a dataset CSV. Optional Gemini requests are the external data path described above. No application database, user account store, or prompt-to-disk feature appears in this repository; hosting and Streamlit/browser operational logs are deployment-specific and were not audited.

## Reproducibility and limits

Python dependencies are pinned in `requirements.txt`. The synthetic dataset can be regenerated with `scripts/generate_synthetic_dataset.py`; random seeds and assumptions are defined in that script. The official dataset is ignored by Git and currently lacks a documented upstream license/handoff procedure. Full input and interpretation limitations are in [DATA_METHODOLOGY.md](DATA_METHODOLOGY.md) and [DATA_DISCLOSURE.md](DATA_DISCLOSURE.md).
