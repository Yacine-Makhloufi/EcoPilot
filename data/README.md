# Data directory

Place the official hackathon dataset here:

    data/master_environmental_dataset.csv

EcoPilot auto-detects it at startup (restart the app after adding it).

Until then, the app runs on `synthetic_environmental_dataset.csv` — a
clearly-labelled, schema-matching placeholder with internally consistent
physics. Regenerate it with:

    python scripts/generate_synthetic_dataset.py

Validate any file with:

    python scripts/validate_data.py
