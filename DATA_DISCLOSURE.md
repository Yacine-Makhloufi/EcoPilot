# Data and AI Disclosure

## Data in the application

EcoPilot consumes a CSV matching its schema dictionary. The code identifies `data/master_environmental_dataset.csv` as the official hackathon dataset and falls back to `data/synthetic_environmental_dataset.csv`. Both CSVs are gitignored. The official CSV is present in the current working environment, but the repository materials do not identify its original publisher/download URL or state a license or redistribution permission. This project therefore does not redistribute it. Obtain the official file and applicable terms from the hackathon organizer or original publisher before use or redistribution.

The official data's environmental impact fields are treated by the application as **dataset-provided modelled estimates**, not direct measurements by EcoPilot and not live measurements. Benchmark values are dataset-provided scores. EcoPilot's routing outputs, confidence indicator, and scenario projections are computed results based on those inputs. EcoSimulator outputs are projections from user-specified workload volumes and modelled per-query values.

The generated fallback is **synthetic**. Its model catalogue, benchmark scores, infrastructure characteristics, latency, energy, carbon, and water values are generated from assumptions in `scripts/generate_synthetic_dataset.py`. Its internal consistency is useful for exercising the application; it is not evidence about real provider models or infrastructure. The UI labels it synthetic.

## Missing data and assumptions

- Missing benchmark or impact values are not imputed; candidates without required data are excluded or the relevant metric is reported unavailable.
- Each model uses its own latest snapshot, so recommendations can compare data from different dates.
- The data's carbon value already incorporates grid carbon intensity (CIF); EcoPilot does not apply CIF a second time.
- Dataset standard deviations are surfaced as reported uncertainty. Their underlying statistical meaning is not independently established by this application.
- Real-world equivalence factors are illustrative assumptions, not precise conversions for a user's location or behavior.
- No API pricing is provided, so the app does not calculate financial savings.

## AI and network behavior

The Smart Router's core recommendation is deterministic: task selection uses local keyword rules unless the user explicitly clicks Gemini task analysis; candidate filtering and ranking use the local `DecisionEngine` and loaded CSV. The app does not silently call an LLM to choose the winning model.

The current working tree contains optional Gemini functionality in `ecopilot/ai.py`, surfaced by explicit UI controls. When a user configures `GEMINI_API_KEY` and invokes those controls, EcoPilot sends the entered prompt (and, for explanations, recommendation facts) to Google's Gemini API. The optional features are task analysis, a recommendation narrative, and prompt execution. Without the key, these controls report an unavailable state and the local deterministic path remains usable. API use requires network access and is subject to Google's service terms and the user's account settings. No OpenAI, Anthropic, or other provider inference is integrated; recommendations for those providers are benchmark-only.

Adaptive EcoAgent is a local demonstration using predetermined validation outcomes; it does not make LLM/API calls. Prompt Assistant operates locally with heuristics.

## Licensing status

The repository already has a tracked MIT `LICENSE` for the software. The available files do not establish who authorized selecting that license; the maintainers should confirm the project's authority and contributor rights. No license is asserted for either dataset by this disclosure. Keep the official dataset out of redistributed bundles until its rights are verified.
