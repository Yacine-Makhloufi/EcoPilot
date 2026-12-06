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

The current working tree contains optional Gemini functionality in `ecopilot/ai.py`, surfaced by explicit UI controls. When a user configures `GEMINI_API_KEY` and invokes those controls, EcoPilot sends the entered task/prompt to Google's Gemini `generateContent` API. Task analysis sends the task plus EcoPilot's task taxonomy; explanation sends the task and recommendation facts; prompt execution sends the prompt. The client sends JSON over HTTPS using Python's standard library, with the key in the `x-goog-api-key` header. The default model in code is `gemini-3.5-flash`; `GEMINI_MODEL` overrides it. Google processes these requests under its service terms and account settings. Review Google's current terms before use; EcoPilot cannot assert how long Google retains or uses the submitted content. Do not submit confidential or personal information.

These calls occur only from an explicit UI action. Without a key, or if a request fails, the local deterministic path remains available and the UI reports the failure. No OpenAI, Anthropic, or other provider inference is integrated; recommendations for those providers are benchmark-only. Analytics/telemetry behavior of the hosting environment and browser is outside the code audited here and is not characterized as absent.

## Collection, storage, and processing

- **Inputs:** Users enter task text, optional baseline model, task/profile/metric/length choices, constraints, workload volumes, task mix, and prompt text. These are processed by the running Streamlit app. Streamlit widget values and selected demo state are held in session state while the session is active; the dataset and engine are cached as Streamlit resources. The repository contains no application database or account system.
- **Local files:** The app reads the selected CSV from the local `data/` directory. It does not save submitted router prompts or simulator inputs to a project data file. The synthetic generator intentionally writes its generated CSV to `data/synthetic_environmental_dataset.csv`. User deployment, hosting, terminal, and browser logs are not controlled or audited by this repository.
- **Secrets:** Gemini keys are read from `GEMINI_API_KEY` in the process environment or `st.secrets`. `.env` and `.streamlit/secrets.toml` are ignored by Git. This is repository hygiene, not a guarantee of secure secret storage in a user's deployment.
- **Sharing:** In offline use, the reviewed code makes no external AI request. When Gemini actions are invoked, the relevant entered text and, for explanations, result facts are sent to Google. Streamlit hosting itself may involve a remote host if deployed; this project does not configure or audit that host's data handling.
- **Retention:** EcoPilot defines no persistent user-input retention mechanism. Streamlit session/resource caching and external provider retention are governed by their respective runtimes and configurations; this repository does not establish deletion timing.

Adaptive EcoAgent is a local demonstration using predetermined validation outcomes; it does not make LLM/API calls. Prompt Assistant operates locally with heuristics.

## Licensing status

The repository already has a tracked MIT `LICENSE` for project software. `requirements.txt` pins pandas, NumPy, Streamlit, Plotly and pytest as external Python dependencies; this project license does not grant rights to those packages or either dataset; their applicable terms must be followed separately. The available files do not establish who authorized selecting MIT for all contributed project code, so maintainers should confirm contributor rights before release. No license is asserted for either dataset by this disclosure. Keep the official dataset out of redistributed bundles until its rights are verified.
