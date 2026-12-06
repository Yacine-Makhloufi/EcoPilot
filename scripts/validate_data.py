"""CLI data validation: python scripts/validate_data.py [path]

Runs the same validation as the Data & Methodology page and prints a
report. Exit code 1 if any check fails — usable in CI or as a pre-flight
before a demo.
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from ecopilot.data import EcoData  # noqa: E402


def main() -> int:
    # Windows PowerShell commonly uses cp1252; validation details can contain
    # symbols such as the approximation sign, so keep the CLI from crashing
    # while reporting otherwise successful checks.
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="backslashreplace")

    path = sys.argv[1] if len(sys.argv) > 1 else None
    try:
        data = EcoData.load(path)
    except FileNotFoundError as exc:
        print(f"ERROR: {exc}")
        return 2

    p = data.provenance
    print("=" * 70)
    print("EcoPilot data validation")
    print("=" * 70)
    print(f"file      : {p.file_path}")
    print(f"synthetic : {'YES' if p.is_synthetic else 'no (official dataset)'}")
    print(f"shape     : {p.rows:,} rows x {p.columns} columns")
    print(f"snapshots : {p.n_snapshots} ({p.snapshot_min} -> {p.snapshot_max})")
    print(f"models    : {p.n_models} across {p.n_providers} providers")
    print("-" * 70)

    failures = 0
    for c in data.validation.checks:
        mark = {"pass": "[PASS]", "warn": "[WARN]", "fail": "[FAIL]"}[c["status"]]
        if c["status"] == "fail":
            failures += 1
        print(f"{mark} {c['check']}")
        print(f"       {c['detail']}")

    if data.validation.schema_rows is not None:
        print("-" * 70)
        print("schema resolution by family:")
        for _, r in data.validation.schema_rows.iterrows():
            print(f"  {r['family']:<18} {r['resolved']}/{r['total']} resolved "
                  f"(dictionary documents {r['documented']})")

    print("=" * 70)
    if failures:
        print(f"{failures} check(s) FAILED")
        return 1
    print("all checks passed (warnings are informational)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
