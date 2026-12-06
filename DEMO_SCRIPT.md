# EcoPilot Demo Recording Plan

**Target runtime:** 2 minutes 30 seconds. **Format:** 16:9 screen recording with narration; capture the Streamlit app at a readable desktop resolution. This plan is not a video file. No video is included in the repository.

## Before recording

1. From the repository root, install `requirements.txt` in the supported Python environment and run `python scripts/validate_data.py data/master_environmental_dataset.csv` if the organizer-provided file is available. Otherwise generate `data/synthetic_environmental_dataset.csv` and validate that file. The official CSV is not tracked; verify the visible sidebar badge and say “synthetic demonstration data” if that is the loaded source.
2. Start with `streamlit run app.py`, open the printed local URL, and confirm the app reaches Smart Router. If no compatible CSV exists, the app cannot load its data; resolve that before recording.
3. Leave Gemini off for the default offline walkthrough. If showing Gemini, set `GEMINI_API_KEY`, use a non-confidential example, disclose that the selected prompt is sent to Google, and confirm the configured model shown by the app. The code default is `gemini-3.5-flash`; `GEMINI_MODEL` can override it.
4. Close unrelated windows and notifications. Keep the dataset badge visible when discussing results.

## Recording sequence

| Time | Exact action | Narration | Expected result |
|---|---|---|---|
| 0:00–0:20 | Begin on **Smart Router**. Show the sidebar dataset badge and seven-page navigation. | “EcoPilot compares model quality, response latency, and dataset-reported environmental impact. The badge tells us whether this run uses the organizer dataset or synthetic demonstration data.” | Loaded app and honest data-source label visible. |
| 0:20–0:55 | In **Your task**, enter `Write Python code to parse a CSV and test edge cases`. Keep the task type as auto-detected or select **Coding**. Show priority profile **Green** and output length **Medium**. | “For a coding request, the local classifier selects a task family. The router first applies benchmark quality and data-availability gates, then ranks eligible models using the selected impact, quality, and latency weights.” | Recommendation and candidate table update. No specific winning model or savings claim is scripted; read the actual on-screen result. |
| 0:55–1:20 | Scroll to the recommendation explanation and eligibility/alternatives view. Point to at least one exclusion reason or constraint control. | “A recommendation is conditional on the selected quality bar and any latency or impact limits. Missing benchmark or impact values remain unavailable; they are not treated as zero.” | The current recommendation and eligibility evidence are visible. |
| 1:20–1:50 | Open **EcoExplorer** from the sidebar. Show its quality-versus-impact comparison and Pareto/dominator view. | “EcoExplorer makes the trade-off visible. The Pareto view separates candidates that have a better quality-impact combination from options with a trade-off.” | Explorer charts render for the loaded dataset. Describe only comparisons actually visible. |
| 1:50–2:15 | Open **EcoSimulator**. Keep or set a modest daily request volume and show the task mix and projected horizon results. | “The simulator scales the dataset’s per-query estimates by this example workload. These are scenario projections, not measured production emissions.” | Daily/monthly/annual scenario outputs appear with the selected mix. |
| 2:15–2:30 | Open **Data & Methodology** and show validation/provenance panel. | “EcoPilot exposes schema checks, snapshot coverage, and calculation assumptions alongside the product. Environmental values come from the loaded dataset; they are not live meter readings.” | Methodology page shows source and validation status. |

## Optional Gemini insert (add 15–25 seconds)

On Smart Router, click **Analyze task with Gemini AI** only when a key is configured. Say: “This optional action sends the task text to Google Gemini for task hints. EcoPilot validates those hints; its deterministic local engine still calculates the recommendation.” The UI should display the configured model or an error. Do not include confidential text. To demonstrate live prompt execution, use the separate **Run prompt via Gemini** control and state clearly that the prompt is transmitted to Google and a live Gemini response is being shown.

## Recording acceptance checks

- The sidebar badge matches the actual data source throughout the recording.
- No synthetic value is described as an observation about a real provider or data center.
- No unverified savings, benchmark, or performance figure is narrated.
- If Gemini is used, the external transmission is disclosed before the click.
- Export the screen recording to a video file and review playback/audio before claiming a demo video exists. This script alone is not a video deliverable.
