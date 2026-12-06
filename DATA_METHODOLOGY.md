# Data Methodology

This document describes the implemented data and calculation path in `ecopilot/data.py`, `ecopilot/schema.py`, `ecopilot/engine.py`, `ecopilot/pareto.py`, and `ecopilot/simulator.py`.

## Input and validation

The loader checks `data/master_environmental_dataset.csv` first, then `data/synthetic_environmental_dataset.csv`; a caller can also supply a path. `schema.py` maps raw column names to logical fields. `data.py` parses dates and numeric strings (including percent signs, thousands separators, Unicode minus, and common missing-value placeholders), records validation and provenance, and does not fill missing values with guessed data.

Duplicate rows sharing `(model, snapshot_date, length)` are resolved deterministically: prefer the largest context window, then the greatest non-null benchmark coverage, then the highest Intelligence Index, preserving source order for a complete tie. A duplicate audit is retained. Per-model analysis uses each model's latest snapshot at the requested output length rather than assuming the global latest date is complete.

Run validation with `python scripts/validate_data.py [path-to-csv]`. Validation reports schema resolution, benchmark coverage, snapshot completeness, missing core fields, duplicate handling, and physical consistency checks where the fields are present. A successful schema/physics check does not establish the dataset's provenance, measurement quality, license, or representativeness.

## Provenance and data types

The project labels `master_environmental_dataset.csv` as the official hackathon dataset. The checked-in project records inspected for this submission do not identify the original publisher, canonical download URL, version terms, or redistribution license. These must be obtained from the organizer/provider; see [DATA_DISCLOSURE.md](DATA_DISCLOSURE.md).

The source columns include benchmarks, performance, infrastructure assumptions, energy/carbon/water impact, standard deviations, and derived scale/equivalence fields. The project treats environmental quantities as **modelled estimates supplied by the dataset**. They are not EcoPilot meter readings. Benchmark results are supplied benchmark scores, not guarantees for a user's workload. The synthetic generator uses declared catalogue and infrastructure assumptions and produces illustrative values only.

## Smart Router

1. `tasks.py` classifies text locally with a keyword-count heuristic, or accepts a user's explicit task selection. Optional Gemini task analysis runs only after explicit invocation and API configuration; see disclosure.
2. `DecisionEngine.recommend` chooses a task benchmark according to the task's priority list and data coverage. Missing scores are not imputed.
3. Stage one excludes candidates with missing quality evidence, quality below the configured threshold/floor, invalid or missing impact, or violations of selected latency/environmental limits.
4. Stage two ranks eligible candidates using the selected normalized weights: Green (impact 0.70, quality 0.20, latency 0.10), Balanced (0.40, 0.40, 0.20), or Quality (0.20, 0.70, 0.10). Impact is log-normalized; latency normalization is capped at 30 seconds. This is deterministic for fixed input data and controls.
5. Results include a strongest eligible quality baseline and, when supplied, a current-model baseline. Optional Gemini narration does not alter the ranked result.

## Environmental quantities and projections

Energy, carbon, and water are taken from the dataset's per-query Combined mean fields where available. Combined is defined in the project methodology as a 50/50 Min-Max blend. The loader checks the relationship `carbon ≈ energy × CIF`; since CIF is already reflected in carbon, it is not applied again. Water is read from the dataset's total site-plus-source field. No missing impact is converted to zero.

EcoSimulator multiplies per-query estimates by the selected volume and task mix, output length, and allocation scenario to compute daily/monthly/annual projections. Coverage is tracked and unavailable totals are not represented as zero. Uncertainty is propagated from the dataset's standard-deviation fields, with independent and fully correlated bounds shown by the implementation. These are scenario calculations, not forecasts validated against an organization's measured usage.

## Limitations

- Different models may use snapshots from different dates; benchmark versions and model/provider conditions can change.
- Public benchmark scores are imperfect proxies for a user's actual quality requirements.
- The dataset's uncertainty definitions are not fully established in the repository.
- The synthetic dataset is unsuitable for claims about real models or comparative performance.
- No provider pricing, live production telemetry, or user workload calibration is included.
- The router's local prompt classifier is a simple keyword heuristic and can be overridden.
- Optional Gemini features require external network/API access and do not provide inference through other model providers.

## Roadmap

1. Obtain and document canonical dataset provenance, version, license, and an authorized handoff procedure.
2. Confirm code licensing authority and contributor rights.
3. Add a reproducible dataset acquisition/checksum procedure that respects the source terms.
4. Validate estimates and benchmark versions against documented source methodology; record dataset update dates and uncertainty definitions.
5. If desired, add provider integrations only with explicit user consent, secure key handling, provider-specific cost disclosure, and tests that keep environmental ranking separate from live inference.
6. Calibrate projections with opt-in measured workload telemetry and explain remaining uncertainty.
