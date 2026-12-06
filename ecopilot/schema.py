"""
EcoPilot column schema.

Maps the *logical* fields used by the decision engine to the physical columns
of `master_environmental_dataset.csv` (59,926 x 109) while remaining backward
compatible with `synthetic_environmental_dataset.csv`.

Because we validate rather than trust the file, every logical field carries a
list of candidate column names (exact real-CSV name first, known variants after).
The loader resolves each field against the actual CSV header and reports both
resolved fields and any unmapped CSV columns.

Families (109 documented columns):
    Identification  10 | Quality  22 | Performance 11
    Infrastructure   9 | Per-query impact 30 | Projections 9 | Equivalents 18
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class FieldSpec:
    """A logical field and the physical columns that may carry it."""

    key: str                     # logical name used across the code base
    candidates: tuple[str, ...]  # physical column candidates, best first
    family: str
    unit: str = ""               # unit as documented in the dictionary
    required: bool = False       # does the decision engine hard-require it?


# --------------------------------------------------------------------------
# Identification (10)
# --------------------------------------------------------------------------

IDENTIFICATION = [
    FieldSpec("snapshot_date", ("SnapshotDate", "Snapshot Date", "Date"),
              "Identification", required=True),
    FieldSpec("model", ("Model", "Model Name"), "Identification", required=True),
    FieldSpec("api_id", ("API ID", "API_ID", "ApiId"), "Identification"),
    FieldSpec("company", ("Company", "Provider"), "Identification", required=True),
    FieldSpec("size", ("Size", "Size Category"), "Identification"),
    FieldSpec("hardware", ("Hardware", "Inferred Hardware"), "Identification"),
    FieldSpec("host", ("Host", "Hosting Provider"), "Identification"),
    FieldSpec("context_window", ("ContextWindow", "Context Window"), "Identification"),
    FieldSpec("length", ("length", "Length", "Length Category"), "Identification", required=True),
    FieldSpec("query_length", ("Query Length", "QueryLength", "Generated Tokens"),
              "Identification", "output tokens", required=True),
]

# --------------------------------------------------------------------------
# Quality benchmarks (22 documented columns in master_environmental_dataset.csv)
#
# `BENCHMARK_CANDIDATES` maps each logical benchmark key to its physical column
# candidates (real CSV with category suffixes first, synthetic/short aliases
# after). `telecom` is retained as an optional alias for datasets (such as the
# synthetic fallback) that carry a separate `Telecom` column.
# --------------------------------------------------------------------------

BENCHMARK_CANDIDATES: dict[str, tuple[str, ...]] = {
    "intelligence_index": (
        "Artificial Analysis Intelligence Index",
        "ArtificialAnalysis Intelligence Index",
        "Intelligence Index",
    ),
    "gpqa": (
        "GPQA Diamond (Scientific Reasoning)",
        "GPQA Diamond",
        "GPQA",
    ),
    "hle": (
        "Humanity's Last Exam (Reasoning & Knowledge)",
        "Humanity's Last Exam",
        "Humanitys Last Exam",
    ),
    "mmlu_pro": (
        "MMLU-Pro (Reasoning & Knowledge)",
        "MMLU-Pro",
        "MMLU Pro",
    ),
    "mmmu_pro": (
        "MMMU-Pro (Visual Reasoning)",
        "MMMU-Pro",
        "MMMU Pro",
    ),
    "critpt": (
        "CritPt (Physics Reasoning)",
        "CritPt",
    ),
    "livecodebench": (
        "LiveCodeBench (Coding)",
        "LiveCodeBench",
    ),
    "scicode": (
        "SciCode (Coding)",
        "SciCode",
    ),
    "humaneval": (
        "HumanEval (Coding)",
        "HumanEval",
    ),
    "terminal_bench": (
        "Terminal-Bench Hard (Agentic Coding & Terminal Use)",
        "Terminal-Bench Hard",
        "Terminal Bench Hard",
    ),
    "tau_bench": (
        "\U0001d70f\u00b2-Bench Telecom (Agentic Tool Use)",
        "Tau-Bench 2",
        "\u03c4-Bench 2",
        "Tau-Bench",
        "tau_bench_2",
    ),
    "telecom": (
        "Telecom",
    ),
    "apex_agents": (
        "APEX-Agents-AA",
        "APEX Agents AA",
    ),
    "gdpval": (
        "GDPval-AA",
        "GDPval AA",
    ),
    "aime_2024": (
        "AIME 2024 (Competition Math)",
        "AIME 2024",
    ),
    "aime_2025": (
        "AIME 2025 (Competition Math)",
        "AIME 2025",
    ),
    "math_500": (
        "Math 500 (Competition Math)",
        "Math 500",
        "MATH-500",
    ),
    "ifbench": (
        "IFBench (Instruction Following)",
        "IFBench",
        "IFBench (instruction following)",
    ),
    "aa_lcr": (
        "AA-LCR (Long Context Reasoning)",
        "AA-LCR",
    ),
    "omniscience_acc": (
        "AA-OmniscienceAccuracy",
        "AA-Omniscience Accuracy",
        "AA Omniscience Accuracy",
    ),
    "omniscience_halluc": (
        "AA-OmniscienceNon-HallucinationRate",
        "AA-Omniscience Non-Hallucination Rate",
        "AA Omniscience Non-Hallucination Rate",
    ),
    "omniscience_index": (
        "ArtificialAnalysisOmniscience Index",
        "Artificial Analysis Omniscience Index",
    ),
    # Documented as effectively empty ('--' placeholders only); kept for validation.
    "chatbot_arena": (
        "Chatbot Arena",
        "ChatbotArena",
    ),
}

# Benchmarks whose native scale is NOT a bounded 0-100 percentage score.
NON_PERCENT_BENCHMARKS: frozenset[str] = frozenset({"omniscience_index"})

QUALITY = [
    FieldSpec(
        f"bench_{key}",
        candidates,
        "Quality",
        "signed index" if key in NON_PERCENT_BENCHMARKS else "score 0-100",
    )
    for key, candidates in BENCHMARK_CANDIDATES.items()
]

# --------------------------------------------------------------------------
# Performance (11) — first token delay in seconds, throughput in tokens/s
# --------------------------------------------------------------------------

PERFORMANCE = [
    FieldSpec("ttft", ("First AnswerToken (s)", "First Answer Token (s)",
                       "MedianFirst Chunk (s)", "Median First Chunk (s)"),
              "Performance", "s", required=True),
    FieldSpec("ttft_median", ("MedianFirst Chunk (s)", "Median First Chunk (s)"),
              "Performance", "s"),
    FieldSpec("ttft_p5", ("P5First Chunk (s)", "P5 First Chunk (s)"), "Performance", "s"),
    FieldSpec("ttft_p25", ("P25First Chunk (s)", "P25 First Chunk (s)"), "Performance", "s"),
    FieldSpec("ttft_p75", ("P75First Chunk (s)", "P75 First Chunk (s)"), "Performance", "s"),
    FieldSpec("ttft_p95", ("P95First Chunk (s)", "P95 First Chunk (s)"), "Performance", "s"),
    FieldSpec("tps_median", ("MedianTokens/s", "Median Tokens/s"),
              "Performance", "tokens/s", required=True),
    FieldSpec("tps_p5", ("P5Tokens/s", "P5 Tokens/s"), "Performance", "tokens/s"),
    FieldSpec("tps_p25", ("P25Tokens/s", "P25 Tokens/s"), "Performance", "tokens/s"),
    FieldSpec("tps_p75", ("P75Tokens/s", "P75 Tokens/s"), "Performance", "tokens/s"),
    FieldSpec("tps_p95", ("P95Tokens/s", "P95 Tokens/s"), "Performance", "tokens/s"),
]

# --------------------------------------------------------------------------
# Infrastructure (9) — constants per host/configuration
# --------------------------------------------------------------------------

INFRASTRUCTURE = [
    FieldSpec("gpu_power", ("GPUs Power Draw", "GPU Power Draw"),
              "Infrastructure", "kW"),
    FieldSpec("non_gpu_power", ("Non-GPUs Power Draw", "Non-GPU Power Draw"),
              "Infrastructure", "kW"),
    FieldSpec("gpu_util_max", ("Max GPU Power Utilization",), "Infrastructure", "fraction"),
    FieldSpec("gpu_util_min", ("Min GPU Power Utilization",), "Infrastructure", "fraction"),
    FieldSpec("non_gpu_util", ("Non-GPU Power Utilization",), "Infrastructure", "fraction"),
    FieldSpec("pue", ("PUE",), "Infrastructure", "unitless"),
    FieldSpec("wue_site", ("WUE (Site)", "WUE Site"), "Infrastructure", "L/kWh"),
    FieldSpec("wue_source", ("WUE (Source)", "WUE Source"), "Infrastructure", "L/kWh"),
    FieldSpec("cif", ("CIF", "Grid Carbon Intensity"), "Infrastructure", "kgCO2e/kWh"),
]

# --------------------------------------------------------------------------
# Per-query impact (30): [Mean|Std] [Min|Max|Combined] <quantity>
#   5 quantities x 3 scenarios x 2 statistics.
# The Combined scenario is the headline value (50% Max + 50% Min).
# --------------------------------------------------------------------------

IMPACT_QUANTITIES: dict[str, tuple[str, ...]] = {
    "energy_wh": ("Energy (Wh)",),
    "carbon_gco2e": ("Carbon (gCO2e)", "Carbon (gCO2 e)"),
    "water_site_ml": ("Water (Site, mL)", "Water (Site, ml)"),
    "water_source_ml": ("Water (Source, mL)", "Water (Source, ml)"),
    "water_total_ml": ("Water (Site & Source, mL)", "Water (Site & Source, ml)",
                       "Water (Site+Source, mL)"),
}

IMPACT_SCENARIOS = ("Min", "Max", "Combined")
IMPACT_STATS = ("Mean", "Std")


def _impact_fields() -> list[FieldSpec]:
    fields: list[FieldSpec] = []
    for qkey, qnames in IMPACT_QUANTITIES.items():
        for scenario in IMPACT_SCENARIOS:
            for stat in IMPACT_STATS:
                unit = qnames[0].split("(")[-1].rstrip(")") if "(" in qnames[0] else ""
                candidates = tuple(f"{stat} {scenario} {q}" for q in qnames)
                required = (scenario == "Combined" and stat == "Mean"
                            and qkey in ("energy_wh", "carbon_gco2e", "water_total_ml"))
                fields.append(FieldSpec(f"{qkey}__{scenario.lower()}__{stat.lower()}",
                                        candidates, "Per-query impact", unit,
                                        required=required))
    return fields


PER_QUERY_IMPACT = _impact_fields()

# --------------------------------------------------------------------------
# Projections (9) and equivalents (18) — informational; EcoPilot recomputes
# projections itself so the simulator stays traceable to per-query values.
# --------------------------------------------------------------------------

PROJECTION_SCALES = (1, 50, 100)

PROJECTIONS = [
    FieldSpec(
        f"proj_energy_{n}b",
        (
            f"Energy Consumption of {n} Billion Prompts (MWh)",
            f"Energy Consumption of {n} Billion Prompts",
        ),
        "Projections",
        "MWh",
    )
    for n in PROJECTION_SCALES
] + [
    FieldSpec(
        f"proj_carbon_{n}b",
        (
            f"Carbon Emissions of {n} Billion Prompts (TonsCO2e)",
            f"Carbon Emissions of {n} Billion Prompts (tCO2e)",
            f"Carbon Emissions of {n} Billion Prompts",
        ),
        "Projections",
        "tCO2e",
    )
    for n in PROJECTION_SCALES
] + [
    FieldSpec(
        f"proj_water_{n}b",
        (
            f"Water Consumption of {n} Billion Prompts (Kiloliter)",
            f"Water Consumption of {n} Billion Prompts (kL)",
            f"Water Consumption of {n} Billion Prompts",
        ),
        "Projections",
        "kL",
    )
    for n in PROJECTION_SCALES
]

EQUIVALENT_SPECS: tuple[tuple[str, str], ...] = (
    ("Household Energy Equiv.", "MWh"),
    ("University Energy Equiv.", "MWh"),
    ("Gasoline Car Equiv.", "TonsCO2e"),
    ("Atlantic Flight Equiv.", "TonsCO2e"),
    ("Olympic Swimming Pools Equiv.", "kL"),
    ("People Annual Drinking Water Equiv.", "kL"),
)

EQUIVALENT_NAMES = tuple(name for name, _ in EQUIVALENT_SPECS)

EQUIVALENTS = [
    FieldSpec(
        f"equiv_{slug}_{n}b",
        (
            f"{name} \u2013 {n}B Prompts ({unit})",
            f"{name} - {n}B Prompts ({unit})",
            f"{name} \u2013 {n}B Prompts",
            f"{name} of {n} Billion Prompts",
            f"{name} ({n}B)",
        ),
        "Equivalents",
        unit,
    )
    for name, unit in EQUIVALENT_SPECS
    for slug in (name.lower().replace(".", "").replace(" ", "_")
                 .replace("&", "and").replace("__", "_"),)
    for n in PROJECTION_SCALES
]

# --------------------------------------------------------------------------
# Assembled registry
# --------------------------------------------------------------------------

ALL_FIELDS: list[FieldSpec] = (
    IDENTIFICATION + QUALITY + PERFORMANCE + INFRASTRUCTURE
    + PER_QUERY_IMPACT + PROJECTIONS + EQUIVALENTS
)

FAMILY_ORDER = (
    "Identification", "Quality", "Performance", "Infrastructure",
    "Per-query impact", "Projections", "Equivalents",
)

FAMILY_DOC_COUNTS = {
    "Identification": 10, "Quality": 22, "Performance": 11,
    "Infrastructure": 9, "Per-query impact": 30, "Projections": 9,
    "Equivalents": 18,
}

# Logical keys the engine needs at minimum to produce a recommendation.
REQUIRED_KEYS = [f.key for f in ALL_FIELDS if f.required]


def _normalise(name: str) -> str:
    return "".join(ch for ch in name.casefold() if ch.isalnum())


def resolve_columns(columns: list[str]) -> dict[str, str | None]:
    """Map each logical field key to an existing physical column.

    Exact (case-sensitive) match wins; then case-insensitive match; then a
    normalised match (lower-case, punctuation stripped) as a last resort.
    Unresolved fields map to None.
    """
    exact = set(columns)
    folded = {c.casefold(): c for c in columns}
    normal = {_normalise(c): c for c in columns}

    mapping: dict[str, str | None] = {}
    for spec in ALL_FIELDS:
        found = None
        for cand in spec.candidates:
            if cand in exact:
                found = cand
                break
        if found is None:
            for cand in spec.candidates:
                hit = folded.get(cand.casefold())
                if hit:
                    found = hit
                    break
        if found is None:
            for cand in spec.candidates:
                hit = normal.get(_normalise(cand))
                if hit:
                    found = hit
                    break
        mapping[spec.key] = found
    return mapping


def unmapped_columns(columns: list[str],
                     colmap: dict[str, str | None] | None = None) -> list[str]:
    """Return physical CSV columns not matched by any logical FieldSpec."""
    resolved = colmap if colmap is not None else resolve_columns(columns)
    mapped = {phys for phys in resolved.values() if phys is not None}
    return [c for c in columns if c not in mapped]


def benchmark_column_map(columns: list[str]) -> dict[str, str]:
    """Benchmark key -> physical column, for columns that actually exist."""
    resolution = resolve_columns(columns)
    out = {}
    for key in BENCHMARK_CANDIDATES:
        col = resolution.get(f"bench_{key}")
        if col:
            out[key] = col
    return out
