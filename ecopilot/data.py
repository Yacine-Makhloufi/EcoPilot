"""
EcoPilot data layer.

Responsibilities:
1. Load `data/master_environmental_dataset.csv` when available, otherwise the
   clearly-labelled synthetic fallback.
2. Normalise string placeholders (`"--"`, `"N/A"`, Unicode minus `"−"`, `"%"`,
   thousand separators) without ever silently imputing missing values.
3. Deterministically resolve `(model, snapshot_date, length)` duplicates caused by
   `ContextWindow` or release variants sharing a model name, while preserving a
   complete duplicate audit trail.
4. Validate schema coverage (109/109 real CSV columns), snapshot completeness,
   benchmark coverage, physics cross-checks (`carbon ≈ energy × CIF`), and
   longitudinal benchmark-scale shifts.
5. Expose clean per-model views keyed by each model's latest snapshot at the
   requested output length.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
import re

import numpy as np
import pandas as pd

from . import schema
from .tasks import TASKS, TASK_ORDER

# --------------------------------------------------------------------------
# Configuration
# --------------------------------------------------------------------------

PROJECT_ROOT = Path(__file__).resolve().parents[1]
DATA_CANDIDATES = (
    PROJECT_ROOT / "data" / "master_environmental_dataset.csv",
    PROJECT_ROOT / "data" / "synthetic_environmental_dataset.csv",
)

ENV_METRICS = {          # logical metric -> (impact quantity key, label, unit)
    "carbon": ("carbon_gco2e", "Carbon emissions", "gCO2e / query"),
    "energy": ("energy_wh", "Energy consumption", "Wh / query"),
    "water":  ("water_total_ml", "Water consumption (site + source)", "mL / query"),
}

LENGTH_ORDER = ("Short", "Medium", "Long", "Extra Long")
LENGTH_TOKENS = {"Short": 300, "Medium": 1000, "Long": 1500, "Extra Long": 2000}

_MISSING_TOKENS = frozenset({"", "--", "-", "n/a", "na", "null", "none", "nan"})


def clean_numeric_series(s: pd.Series) -> pd.Series:
    """Parse numeric series, tolerating '%', ',', Unicode minus '−', and '--'."""
    if pd.api.types.is_numeric_dtype(s):
        return pd.to_numeric(s, errors="coerce")
    cleaned = (
        s.astype(str)
        .str.replace("\u2212", "-", regex=False)
        .str.replace("%", "", regex=False)
        .str.replace(",", "", regex=False)
        .str.strip()
    )
    cleaned = cleaned.where(~cleaned.str.casefold().isin(_MISSING_TOKENS), np.nan)
    return pd.to_numeric(cleaned, errors="coerce")


def parse_context_window_tokens(val: object) -> float:
    """Convert context-window labels like '400k', '128k', '1M' to numeric tokens."""
    if pd.isna(val):
        return 0.0
    txt = str(val).strip().lower().replace(",", "")
    m = re.match(r"^(\d+(?:\.\d+)?)\s*([km]?)$", txt)
    if not m:
        return 0.0
    num = float(m.group(1))
    unit = m.group(2)
    if unit == "k":
        return num * 1_000.0
    if unit == "m":
        return num * 1_000_000.0
    return num


@dataclass
class Provenance:
    """Where the numbers come from — shown next to results."""

    file_name: str
    file_path: str
    is_synthetic: bool
    rows: int
    columns: int
    snapshot_min: str
    snapshot_max: str
    n_snapshots: int
    n_models: int
    n_providers: int
    scenario: str = "Combined (50% Min + 50% Max)"
    measurement: str = "modelled estimates (per the dataset documentation)"
    notes: list[str] = field(default_factory=list)

    def as_dict(self) -> dict:
        return dict(self.__dict__)


@dataclass
class DuplicateAudit:
    """Audit summary of duplicate (model, snapshot_date, length) records."""

    raw_duplicate_rows: int = 0
    duplicate_groups: int = 0
    affected_models: list[str] = field(default_factory=list)
    context_window_diff_groups: int = 0
    same_context_diff_groups: int = 0
    resolution_rule: str = (
        "Retain largest ContextWindow, then highest non-null benchmark coverage, "
        "then highest Intelligence Index (preserving original order on exact ties)."
    )


@dataclass
class ValidationReport:
    checks: list[dict] = field(default_factory=list)   # {check, status, detail}
    schema_rows: pd.DataFrame | None = None            # per-family match table
    benchmark_coverage: pd.DataFrame | None = None     # benchmark -> % present
    snapshot_completeness: pd.DataFrame | None = None  # date -> models, fields
    missing_core: pd.DataFrame | None = None           # core field -> % missing
    duplicate_audit: DuplicateAudit = field(default_factory=DuplicateAudit)

    def add(self, name: str, status: str, detail: str) -> None:
        self.checks.append({"check": name, "status": status, "detail": detail})


def _status(ok: bool, warn: bool = False) -> str:
    return "pass" if ok else ("warn" if warn else "fail")


# --------------------------------------------------------------------------
# Main container
# --------------------------------------------------------------------------


class EcoData:
    """Validated, versioned access to the environmental dataset."""

    def __init__(self, df: pd.DataFrame, source: Path):
        self.raw = df
        self.source = source
        self.is_synthetic = "synthetic" in source.name.lower()

        self.columns = list(df.columns)
        self.colmap: dict[str, str | None] = schema.resolve_columns(self.columns)
        self.unmapped_csv_columns: list[str] = schema.unmapped_columns(
            self.columns, self.colmap
        )

        normalised = self._normalise(df)
        self._df, self.duplicate_audit = self._deduplicate(normalised)
        self.era_shifts: dict[str, list[dict]] = self._detect_benchmark_era_shifts()

        self.provenance = Provenance(
            file_name=source.name,
            file_path=str(source),
            is_synthetic=self.is_synthetic,
            rows=int(len(df)),
            columns=int(df.shape[1]),
            snapshot_min=str(self._df["snapshot_date"].min().date()),
            snapshot_max=str(self._df["snapshot_date"].max().date()),
            n_snapshots=int(self._df["snapshot_date"].nunique()),
            n_models=int(self._df["model"].nunique()),
            n_providers=int(self._df["company"].nunique()),
        )
        if self.is_synthetic:
            self.provenance.notes.append(
                "SYNTHETIC FALLBACK — the official master_environmental_dataset.csv "
                "was not found in ./data/. Values are modelled placeholders with "
                "internally consistent physics; drop the official CSV in ./data/ "
                "and restart to analyse real data.")

        self.validation = self._validate()

    # -- loading -----------------------------------------------------------

    @classmethod
    def load(cls, path: str | Path | None = None) -> "EcoData":
        candidates = [Path(path)] if path else list(DATA_CANDIDATES)
        for cand in candidates:
            if cand.exists():
                df = pd.read_csv(cand, low_memory=False)
                return cls(df, cand)
        raise FileNotFoundError(
            "No dataset found. Place master_environmental_dataset.csv (or the "
            "synthetic fallback) in ./data/. You can regenerate the fallback "
            "with: python scripts/generate_synthetic_dataset.py")

    # -- normalisation & deterministic deduplication -----------------------

    def _normalise(self, df: pd.DataFrame) -> pd.DataFrame:
        """Copy with logical column names and parsed dates/numerics."""
        text_keys = {"snapshot_date", "model", "api_id", "company", "size",
                     "hardware", "host", "context_window", "length"}
        data: dict[str, pd.Series] = {}
        for key, col in self.colmap.items():
            if col is not None:
                data[key] = df[col]
        out = pd.DataFrame(data)
        out["snapshot_date"] = pd.to_datetime(out["snapshot_date"], errors="coerce")

        for col in ("model", "company", "host", "hardware", "api_id", "context_window"):
            if col in out.columns:
                out[col] = out[col].where(out[col].notna(), np.nan)
                mask = out[col].notna()
                out.loc[mask, col] = out.loc[mask, col].astype(str).str.strip()

        for col in ("length", "size"):
            if col in out.columns:
                mask = out[col].notna()
                out.loc[mask, col] = out.loc[mask, col].astype(str).str.strip().str.title()

        numeric_keys = [k for k in out.columns if k not in text_keys]
        if numeric_keys:
            out[numeric_keys] = out[numeric_keys].apply(clean_numeric_series)
        return out

    def _deduplicate(self, df: pd.DataFrame) -> tuple[pd.DataFrame, DuplicateAudit]:
        """Deterministically resolve duplicate (model, snapshot_date, length) rows."""
        key_cols = ["model", "snapshot_date", "length"]
        if not all(c in df.columns for c in key_cols):
            return df, DuplicateAudit()

        dup_mask = df.duplicated(subset=key_cols, keep=False)
        if not dup_mask.any():
            return df.reset_index(drop=True), DuplicateAudit()

        dup_rows = df.loc[dup_mask]
        n_extra = int(df.duplicated(subset=key_cols, keep="first").sum())
        n_groups = int(dup_rows.groupby(key_cols, dropna=False).ngroups)
        affected = sorted(dup_rows["model"].dropna().unique().tolist())

        ctx_diffs = 0
        same_ctx_diffs = 0
        if "context_window" in dup_rows.columns:
            ctx_nunq = dup_rows.groupby(key_cols, dropna=False)["context_window"].nunique(dropna=False)
            ctx_diffs = int((ctx_nunq > 1).sum())
            same_ctx_diffs = n_groups - ctx_diffs

        bench_cols = [c for c in df.columns if c.startswith("bench_") and c != "bench_chatbot_arena"]
        work = df.copy()
        work["_orig_order"] = np.arange(len(work))
        work["_ctx_tokens"] = (
            work["context_window"].map(parse_context_window_tokens)
            if "context_window" in work.columns
            else 0.0
        )
        work["_bench_cov"] = work[bench_cols].notna().sum(axis=1) if bench_cols else 0
        work["_intel"] = (
            work["bench_intelligence_index"].fillna(-np.inf)
            if "bench_intelligence_index" in work.columns
            else -np.inf
        )

        work = work.sort_values(
            by=["model", "snapshot_date", "length", "_ctx_tokens", "_bench_cov", "_intel", "_orig_order"],
            ascending=[True, True, True, False, False, False, True],
            kind="mergesort",
        )
        deduped = (
            work.drop_duplicates(subset=key_cols, keep="first")
            .drop(columns=["_orig_order", "_ctx_tokens", "_bench_cov", "_intel"])
            .reset_index(drop=True)
        )
        audit = DuplicateAudit(
            raw_duplicate_rows=n_extra,
            duplicate_groups=n_groups,
            affected_models=affected,
            context_window_diff_groups=ctx_diffs,
            same_context_diff_groups=same_ctx_diffs,
        )
        return deduped, audit

    def _detect_benchmark_era_shifts(
        self,
        bench_key: str = "intelligence_index",
        min_jump: float = 15.0,
    ) -> dict[str, list[dict]]:
        """Detect data-driven longitudinal methodology jumps in a composite benchmark.

        An era shift is flagged when at least two models show a step change of
        >= `min_jump` points on `bench_key` on the same date while stable
        reference benchmarks (GPQA Diamond / LiveCodeBench) change by <= 2 pts.
        """
        col = f"bench_{bench_key}"
        d = self._df
        if col not in d.columns or "snapshot_date" not in d.columns:
            return {}

        med = d[d["length"] == "Medium"] if "length" in d.columns else d
        if med.empty:
            return {}

        ref_cols = [c for c in ("bench_gpqa", "bench_livecodebench") if c in med.columns]
        work = med.sort_values(["model", "snapshot_date"]).copy()
        work["_delta"] = work.groupby("model")[col].diff()
        jump_mask = work["_delta"].abs() >= min_jump
        if not jump_mask.any():
            return {}

        if ref_cols:
            ref_stable = pd.Series(True, index=work.index)
            for rc in ref_cols:
                rdelta = work.groupby("model")[rc].diff().abs()
                ref_stable = ref_stable & (rdelta.isna() | (rdelta <= 2.0))
            jump_mask = jump_mask & ref_stable

        jumps = work.loc[jump_mask]
        if jumps.empty:
            return {}

        by_date = jumps.groupby("snapshot_date").agg(
            models=("model", "nunique"),
            median_delta=("_delta", "median"),
        )
        major = by_date[by_date["models"] >= 2]
        if major.empty:
            return {}

        shifts = [
            {
                "date": str(dt.date()),
                "models_shifted": int(row["models"]),
                "median_delta": round(float(row["median_delta"]), 1),
            }
            for dt, row in major.iterrows()
        ]
        return {bench_key: shifts}

    # -- views -------------------------------------------------------------

    def _latest_snapshot_frame(self, length: str) -> pd.DataFrame:
        """One row per model, from THAT MODEL'S latest snapshot at `length`.

        The globally-latest date may contain only a subset of models, so we
        take each model's own most recent observation.
        """
        d = self._df[self._df["length"] == length]
        if d.empty:
            d = self._df
        idx = d.groupby("model")["snapshot_date"].idxmax()
        view = d.loc[idx].set_index("model")
        return view

    def model_view(self, length: str = "Medium") -> pd.DataFrame:
        """Per-model frame with quality, performance and impact fields."""
        view = self._latest_snapshot_frame(length).copy()
        view["quality_source"] = ""
        return view

    def models(self) -> list[str]:
        return sorted(self._df["model"].dropna().unique())

    def benchmark_scores(self, length: str = "Medium") -> pd.DataFrame:
        """Model x benchmark score frame (latest snapshot per model).

        Columns are benchmark KEYS (livecodebench, gpqa, ...), matching tasks.py.
        """
        view = self._latest_snapshot_frame(length)
        cols = {}
        for key in schema.BENCHMARK_CANDIDATES:
            logical = f"bench_{key}"
            if logical in view.columns:
                cols[key] = view[logical]
        return pd.DataFrame(cols, index=view.index)

    def impact_table(self, metric: str = "carbon") -> tuple[pd.DataFrame, pd.DataFrame]:
        """(mean table, std table): model x length -> per-query impact (latest snapshot)."""
        qkey = ENV_METRICS[metric][0]
        mean_col = f"{qkey}__combined__mean"
        std_col = f"{qkey}__combined__std"
        d = self._df.sort_values("snapshot_date")
        d = d.assign(
            _mean=d[mean_col] if mean_col in d else np.nan,
            _std=d[std_col] if std_col in d else np.nan,
        )
        mean = d.pivot_table(index="model", columns="length",
                             values="_mean", aggfunc="last")
        std = d.pivot_table(index="model", columns="length",
                            values="_std", aggfunc="last")
        return mean, std

    def impact_for(self, model: str, length: str,
                   metric: str = "carbon") -> tuple[float, float]:
        """(mean, std) per query for a model at a length; NaN if unknown."""
        qkey = ENV_METRICS[metric][0]
        d = self._df[(self._df["model"] == model) & (self._df["length"] == length)]
        if d.empty:
            return float("nan"), float("nan")
        mean_col = f"{qkey}__combined__mean"
        std_col = f"{qkey}__combined__std"
        latest = d.loc[d["snapshot_date"].idxmax()]
        mean = float(latest[mean_col]) if mean_col in d else float("nan")
        std = float(latest[std_col]) if std_col in d else float("nan")
        return mean, std

    # -- validation --------------------------------------------------------

    def _validate(self) -> ValidationReport:
        rep = ValidationReport(duplicate_audit=self.duplicate_audit)
        d = self._df

        # 1. required fields present?
        missing_required = [k for k in schema.REQUIRED_KEYS if self.colmap.get(k) is None]
        rep.add("Required columns",
                _status(not missing_required, warn=bool(missing_required)),
                "all present" if not missing_required
                else f"unresolved: {', '.join(missing_required)}")

        # 2. all physical CSV columns mapped?
        n_unmapped = len(self.unmapped_csv_columns)
        rep.add(
            "CSV column mapping completeness",
            _status(n_unmapped == 0, warn=n_unmapped > 0),
            f"all {len(self.columns)} CSV columns mapped"
            if n_unmapped == 0
            else f"{n_unmapped} unmapped CSV column(s): {', '.join(self.unmapped_csv_columns[:5])}",
        )

        # 3. schema coverage per family (unique physical columns resolved)
        rows = []
        for fam in schema.FAMILY_ORDER:
            fam_fields = [f for f in schema.ALL_FIELDS if f.family == fam]
            resolved_phys = {
                self.colmap[f.key] for f in fam_fields if self.colmap.get(f.key)
            }
            doc = schema.FAMILY_DOC_COUNTS.get(fam, len(fam_fields))
            # Quality includes optional synthetic alias `telecom`; official CSV has 22.
            target = doc if len(resolved_phys) >= doc else len(fam_fields)
            rows.append({
                "family": fam,
                "resolved": len(resolved_phys),
                "total": target,
                "documented": doc,
                "status": _status(len(resolved_phys) >= doc, warn=len(resolved_phys) < doc),
            })
        rep.schema_rows = pd.DataFrame(rows)

        # 4. duplicate identifiers (audit before deterministic resolution)
        aud = self.duplicate_audit
        if aud.raw_duplicate_rows > 0:
            rep.add(
                "Duplicate rows (model x snapshot x length)",
                "warn",
                f"{aud.raw_duplicate_rows} raw duplicate row(s) across {aud.duplicate_groups} group(s) "
                f"({', '.join(aud.affected_models)}) — deterministically resolved "
                f"({aud.context_window_diff_groups} ContextWindow variants, "
                f"{aud.same_context_diff_groups} same-context release variants)",
            )
        else:
            rep.add("Duplicate rows (model x snapshot x length)", "pass", "none")

        # 5. API IDs shared by several models (informational)
        if "api_id" in d.columns:
            shared = (d.dropna(subset=["api_id"]).groupby("api_id")["model"].nunique())
            n_shared = int((shared > 1).sum())
            rep.add("API IDs shared by >1 model name", "pass",
                    f"{n_shared} shared IDs (reasoning/host variants) — handled by "
                    "keying analysis on Model")

        # 6. snapshot completeness over time
        if "snapshot_date" in d.columns:
            per_date = (d.groupby("snapshot_date")
                        .agg(models=("model", "nunique"),
                             rows=("model", "size")).reset_index())
            per_date["snapshot_date"] = per_date["snapshot_date"].dt.date.astype(str)
            rep.snapshot_completeness = per_date
            latest_date = d["snapshot_date"].max()
            n_latest = int(d[d["snapshot_date"] == latest_date]["model"].nunique())
            n_global = int(d["model"].nunique())
            rep.add("Latest snapshot completeness", "pass" if n_latest >= 0.9 * n_global
                    else "warn",
                    f"{n_latest}/{n_global} models on {latest_date.date()} — "
                    "per-model latest snapshots are used so no model is dropped")

        # 7. benchmark coverage per task
        bench = self.benchmark_scores()
        cov_rows = []
        for task_key in TASK_ORDER:
            task = TASKS[task_key]
            for bkey in task.benchmarks:
                if bkey in bench.columns:
                    cov_rows.append({
                        "task": task.label,
                        "benchmark": bkey,
                        "% models scored": round(100 * bench[bkey].notna().mean(), 1),
                    })
        if cov_rows:
            rep.benchmark_coverage = pd.DataFrame(cov_rows)
        for task_key in TASK_ORDER:
            task = TASKS[task_key]
            avail = [b for b in task.benchmarks if b in bench.columns
                     and bench[b].notna().any()]
            rep.add(f"Benchmark availability — {task.label}",
                    _status(bool(avail)),
                    f"{len(avail)}/{len(task.benchmarks)} benchmarks usable"
                    + ("" if avail else " — task disabled"))

        # 8. environmental columns sanity
        problems = []
        missing_details = []
        for qkey in ("energy_wh", "carbon_gco2e", "water_total_ml"):
            col = f"{qkey}__combined__mean"
            if col in d.columns:
                s = d[col]
                n_miss = int(s.isna().sum())
                if n_miss > 0:
                    missing_details.append(f"{qkey}: {n_miss} missing ({100 * s.isna().mean():.2f}%)")
                if s.notna().mean() < 0.95:
                    problems.append(f"{qkey}: {100 * s.isna().mean():.1f}% missing")
                if (s <= 0).any():
                    problems.append(f"{qkey}: non-positive values")
        detail_msg = (
            "; ".join(problems)
            if problems
            else ("no non-positive values; " + ("; ".join(missing_details) if missing_details else "0% missing")
                  + " (never imputed)")
        )
        rep.add("Impact columns sanity", _status(not problems, warn=bool(problems)), detail_msg)

        # 9. carbon ~ energy x CIF cross-check
        if all(c in d.columns for c in ("energy_wh__combined__mean",
                                        "carbon_gco2e__combined__mean", "cif")):
            mask = (d["energy_wh__combined__mean"].notna()
                    & d["carbon_gco2e__combined__mean"].notna()
                    & (d["carbon_gco2e__combined__mean"] > 0)
                    & d["cif"].notna())
            if mask.any():
                pred = d.loc[mask, "energy_wh__combined__mean"] * d.loc[mask, "cif"]
                rel = ((d.loc[mask, "carbon_gco2e__combined__mean"] - pred)
                       / d.loc[mask, "carbon_gco2e__combined__mean"]).abs()
                consistent = (rel < 0.05).mean()
                rep.add("Cross-check carbon ≈ energy x CIF",
                        _status(consistent > 0.95, warn=consistent > 0.5),
                        f"{100 * consistent:.1f}% of rows within 5% — grid factor "
                        "already included in the dataset (we never multiply again)")

        # 10. Chatbot Arena documented empty (check cleaned numeric series)
        if "bench_chatbot_arena" in d.columns:
            empty = d["bench_chatbot_arena"].isna().all()
            rep.add("Chatbot Arena column", "pass" if empty else "warn",
                    "0% numeric (placeholders only) — excluded from quality "
                    "metrics" if empty else "contains numeric values")

        # 11. length categories
        if "length" in d.columns:
            cats = sorted(d["length"].dropna().unique())
            rep.add("Length categories", _status(len(cats) >= 1),
                    f"{', '.join(cats)} (output tokens per category: "
                    + ", ".join(f"{LENGTH_TOKENS.get(c, '?')}" for c in cats) + ")")

        # 12. core-field missing profile
        core = ["energy_wh__combined__mean", "carbon_gco2e__combined__mean",
                "water_total_ml__combined__mean", "carbon_gco2e__combined__std",
                "ttft", "tps_median"]
        rows = []
        for c in core:
            if c in d.columns:
                rows.append({"field": c, "% missing": round(100 * d[c].isna().mean(), 2)})
        if rows:
            rep.missing_core = pd.DataFrame(rows)

        # 13. relative uncertainty distribution
        if "carbon_gco2e__combined__std" in d.columns:
            m = d["carbon_gco2e__combined__mean"]
            s = d["carbon_gco2e__combined__std"]
            rel = (s / m).replace([np.inf, -np.inf], np.nan).dropna()
            if len(rel):
                rep.add("Relative uncertainty (Std/Mean carbon)",
                        "pass",
                        f"median {rel.median():.0%}, p95 {rel.quantile(.95):.0%} "
                        "— treated as reported variation, propagated into the "
                        "confidence score")

        # 14. longitudinal benchmark scale shifts (e.g. Intelligence Index recalibration)
        shifts = self.era_shifts.get("intelligence_index", [])
        if shifts:
            desc = ", ".join(
                f"{s['date']} ({s['models_shifted']} models, median Δ {s['median_delta']:+.1f})"
                for s in shifts
            )
            rep.add("Benchmark era stability (Intelligence Index)", "warn",
                    f"detected methodology shift on {desc} — prefer task-specific "
                    "benchmarks and compare snapshot eras carefully")

        return rep
