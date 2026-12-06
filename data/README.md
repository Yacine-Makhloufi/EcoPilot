# Dataset setup

## Synthetic fallback

Generate and validate the synthetic fallback from the repository root:

```powershell
python scripts\generate_synthetic_dataset.py
python scripts\validate_data.py data\synthetic_environmental_dataset.csv
```

It is generated locally and does not require the official CSV or internet access. Synthetic values are illustrative assumptions, not observations about actual models or infrastructure.

## Official hackathon dataset

The application checks `data/master_environmental_dataset.csv` before the fallback. Both CSV paths are gitignored, so a clean clone contains neither. Project records describe the official file as 59,926 rows by 109 columns, but do not establish an upstream publisher, canonical download URL, terms, or redistribution license. Request the file and applicable terms from the hackathon organizer or original publisher. Do not commit or redistribute it until those rights are confirmed.

After obtaining an authorized copy, place it at `data/master_environmental_dataset.csv` and validate it:

```powershell
python scripts\validate_data.py data\master_environmental_dataset.csv
```

For a clean clone without the official file: create the virtual environment, install `requirements.txt`, generate the synthetic fallback, then launch `streamlit run app.py`. See the root README and data/methodology disclosures for limitations.
