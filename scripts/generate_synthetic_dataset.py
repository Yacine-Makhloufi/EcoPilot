"""
Generate `data/synthetic_environmental_dataset.csv` — a SYNTHETIC placeholder
that matches the schema of the hackathon dataset
(`master_environmental_dataset.csv`, 59,926 x 109) documented in Appendix A
of the challenge brief.

Why this exists
---------------
The real CSV is distributed to teams at the venue. EcoPilot auto-detects it
at `data/master_environmental_dataset.csv` and uses it when present. Until
then, this synthetic file lets the whole application run end-to-end and
serves as the "offline demo data" the build roadmap calls for.

Everything is INTERNALLY CONSISTENT so cross-checks hold:
    energy   = (GPU + non-GPU power) x utilisation x PUE x request duration
               (kW x s -> Wh, divided by a per-size batching factor)
    carbon   = energy x CIF            (Wh x kgCO2e/kWh -> gCO2e)
    water    = energy x WUE (site / source)   (kWh x L/kWh -> mL)
    Combined = 50% Min + 50% Max scenario, as documented.
No real provider or model is being measured: values are modelled estimates
for demonstration only and are clearly labelled as such in the UI.

Usage:  python scripts/generate_synthetic_dataset.py [--out data/...csv]
"""

from __future__ import annotations

import argparse
import sys
from datetime import date, timedelta
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from ecopilot.schema import (  # noqa: E402
    BENCHMARK_CANDIDATES, EQUIVALENT_NAMES, IMPACT_QUANTITIES,
    IDENTIFICATION, PERFORMANCE, INFRASTRUCTURE,
)

rng = np.random.default_rng(42)

PERIOD_START = date(2025, 9, 10)
PERIOD_END = date(2026, 11, 18)
SNAPSHOT_EVERY_N_DAYS = 12          # keep the fallback file light
LENGTHS = [("Short", 300), ("Medium", 1000), ("Long", 1500), ("Extra Long", 2000)]

# --------------------------------------------------------------------------
# Hosts: infrastructure constants (constant per host, per the dictionary)
#   PUE, WUE site (L/kWh), WUE source (L/kWh), CIF (kgCO2e/kWh)
# --------------------------------------------------------------------------

HOSTS = {
    "Azure":     dict(pue=1.11, wue_site=0.22, wue_source=3.10, cif=0.24),
    "AWS":       dict(pue=1.15, wue_site=0.55, wue_source=5.80, cif=0.39),
    "Anthropic": dict(pue=1.12, wue_site=0.31, wue_source=4.00, cif=0.31),
    "xAI":       dict(pue=1.28, wue_site=0.85, wue_source=6.50, cif=0.55),
    "Google":    dict(pue=1.09, wue_site=0.18, wue_source=2.40, cif=0.17),
    "DeepSeek":  dict(pue=1.35, wue_site=0.72, wue_source=7.20, cif=0.55),
}

# hardware -> (GPU power kW, non-GPU power kW)
HARDWARE = {
    "DGX H200/H100": (5.6, 1.4),
    "DGX H800": (3.2, 0.9),
    "DGX A100": (1.2, 0.5),
    "TPU V6e": (2.4, 0.6),
}

# size -> batching factor (concurrent requests sharing the node) and
# typical generation throughput (tokens/s) range
SIZE_PROFILE = {
    "Large":  dict(batch=8.0, tps=(28, 55)),
    "Medium": dict(batch=6.0, tps=(40, 85)),
    "Small":  dict(batch=5.0, tps=(70, 120)),
    "Micro":  dict(batch=4.0, tps=(100, 160)),
    "Nano":   dict(batch=4.0, tps=(120, 200)),
}

# Benchmark archetypes.  Values are plausible late-2025/2026 magnitudes for
# a size class; None means "not published for this class".
ARCHETYPES = {
    "frontier": dict(intel=(68, 74), gpqa=(82, 88), hle=(18, 26), mmlu=(82, 88),
                     mmmu=(65, 72), critpt=(55, 65), lcb=(78, 85), sci=(36, 44),
                     human=(88, 94), term=(45, 58), tau=(70, 80), telecom=(48, 60),
                     apex=(58, 68), gdp=(62, 72), aime24=(84, 93), aime25=(80, 92),
                     math500=(92, 97), ifb=(82, 88), lcr=(52, 62),
                     omni=(78, 86), halluc=(80, 88), omni_idx=(74, 82)),
    "strong": dict(intel=(62, 68), gpqa=(76, 82), hle=(13, 19), mmlu=(78, 83),
                   mmmu=(58, 66), critpt=(45, 55), lcb=(70, 78), sci=(30, 38),
                   human=(83, 90), term=(35, 46), tau=(60, 70), telecom=(38, 50),
                   apex=(46, 58), gdp=(52, 62), aime24=(70, 84), aime25=(66, 80),
                   math500=(88, 94), ifb=(76, 83), lcr=(46, 56),
                   omni=(72, 80), halluc=(73, 82), omni_idx=(68, 76)),
    "mid": dict(intel=(55, 62), gpqa=(68, 76), hle=(8, 14), mmlu=(72, 79),
                mmmu=(50, 60), critpt=(35, 45), lcb=(58, 70), sci=(24, 32),
                human=(76, 85), term=(22, 34), tau=(45, 58), telecom=(28, 40),
                apex=(32, 44), gdp=(40, 52), aime24=(45, 65), aime25=(40, 60),
                math500=(80, 90), ifb=(68, 78), lcr=(38, 50),
                omni=(62, 72), halluc=(62, 74), omni_idx=(58, 68)),
    "small": dict(intel=(46, 55), gpqa=(58, 68), hle=(4, 9), mmlu=(63, 72),
                  mmmu=(40, 52), critpt=None, lcb=(46, 58), sci=None,
                  human=(65, 78), term=None, tau=(30, 44), telecom=None,
                  apex=(18, 30), gdp=(25, 38), aime24=(15, 35), aime25=(12, 30),
                  math500=(65, 82), ifb=(58, 70), lcr=(30, 42),
                  omni=(50, 62), halluc=(48, 62), omni_idx=(46, 58)),
    "micro": dict(intel=(36, 46), gpqa=(46, 58), hle=None, mmlu=(52, 63),
                  mmmu=(30, 42), critpt=None, lcb=(32, 45), sci=None,
                  human=(48, 62), term=None, tau=(15, 28), telecom=None,
                  apex=None, gdp=None, aime24=(5, 18), aime25=(4, 15),
                  math500=(45, 65), ifb=(45, 58), lcr=(20, 32),
                  omni=(36, 50), halluc=(35, 50), omni_idx=(34, 46)),
    "nano": dict(intel=(28, 38), gpqa=(36, 48), hle=None, mmlu=(42, 54),
                 mmmu=(22, 34), critpt=None, lcb=(24, 36), sci=None,
                 human=(35, 50), term=None, tau=(8, 18), telecom=None,
                 apex=None, gdp=None, aime24=None, aime25=None,
                 math500=(30, 50), ifb=(35, 50), lcr=(12, 24),
                 omni=(25, 38), halluc=(24, 38), omni_idx=(24, 36)),
}

# --------------------------------------------------------------------------
# Model catalogue: (name, api_id, company, size, host, hardware, context,
#                   archetype, launch_day, retire_day, reasoning, ttft_range)
# launch/retire are day offsets from PERIOD_START (None = open ended).
# A few models share an API ID (reasoning variants), as the dictionary notes.
# --------------------------------------------------------------------------

M = lambda *a: dict(zip(  # noqa: E731
    ("name", "api", "company", "size", "host", "hw", "ctx",
     "arch", "launch", "retire", "reasoning", "ttft"), a))

MODELS = [
    # OpenAI (Azure)
    M("gpt-5.2", "openai/gpt-5.2", "OpenAI", "Large", "Azure", "DGX H200/H100",
      "400k", "frontier", 320, None, False, (0.9, 1.6)),
    M("gpt-5.2-thinking", "openai/gpt-5.2", "OpenAI", "Large", "Azure",
      "DGX H200/H100", "400k", "frontier", 330, None, True, (28, 55)),
    M("gpt-5.1", "openai/gpt-5.1", "OpenAI", "Large", "Azure", "DGX H200/H100",
      "400k", "frontier", 190, None, False, (0.8, 1.5)),
    M("gpt-5", "openai/gpt-5", "OpenAI", "Large", "Azure", "DGX H200/H100",
      "400k", "strong", 60, None, False, (0.8, 1.5)),
    M("gpt-5-thinking", "openai/gpt-5", "OpenAI", "Large", "Azure",
      "DGX H200/H100", "400k", "strong", 80, None, True, (30, 60)),
    M("gpt-5-mini", "openai/gpt-5-mini", "OpenAI", "Small", "Azure", "DGX A100",
      "400k", "small", 60, None, False, (0.4, 0.9)),
    M("gpt-5-nano", "openai/gpt-5-nano", "OpenAI", "Nano", "Azure", "DGX A100",
      "400k", "nano", 60, None, False, (0.3, 0.7)),
    M("o4-mini", "openai/o4-mini", "OpenAI", "Small", "Azure", "DGX A100",
      "200k", "small", 0, None, True, (12, 30)),
    M("o3-pro", "openai/o3-pro", "OpenAI", "Large", "Azure", "DGX H200/H100",
      "200k", "strong", 0, 210, True, (60, 150)),
    M("gpt-4.1", "openai/gpt-4.1", "OpenAI", "Medium", "Azure", "DGX H800",
      "1m", "mid", 0, None, False, (0.7, 1.4)),

    # Anthropic
    M("claude-opus-4.5", "anthropic/claude-opus-4.5", "Anthropic", "Large",
      "Anthropic", "DGX H200/H100", "200k", "frontier", 260, None, False, (2.0, 4.0)),
    M("claude-opus-4.5-thinking", "anthropic/claude-opus-4.5", "Anthropic",
      "Large", "Anthropic", "DGX H200/H100", "200k", "frontier", 270, None, True, (35, 90)),
    M("claude-sonnet-4.5", "anthropic/claude-sonnet-4.5", "Anthropic",
      "Medium", "Anthropic", "DGX H800", "200k", "strong", 160, None, False, (1.5, 3.0)),
    M("claude-haiku-4.5", "anthropic/claude-haiku-4.5", "Anthropic",
      "Small", "Anthropic", "DGX A100", "200k", "small", 160, None, False, (0.9, 1.8)),
    M("claude-opus-4.1", "anthropic/claude-opus-4.1", "Anthropic", "Large",
      "Anthropic", "DGX H200/H100", "200k", "strong", 30, None, False, (2.0, 4.0)),
    M("claude-3.7-sonnet", "anthropic/claude-3.7-sonnet", "Anthropic",
      "Medium", "Anthropic", "DGX H800", "200k", "mid", 0, 250, False, (1.6, 3.2)),
    M("claude-3.5-haiku", "anthropic/claude-3.5-haiku", "Anthropic",
      "Micro", "Anthropic", "DGX A100", "200k", "micro", 0, 300, False, (0.8, 1.5)),

    # Google (TPU)
    M("gemini-3-pro", "google/gemini-3-pro", "Google", "Large", "Google",
      "TPU V6e", "1m", "frontier", 300, None, False, (1.2, 2.4)),
    M("gemini-3-pro-thinking", "google/gemini-3-pro", "Google", "Large",
      "Google", "TPU V6e", "1m", "frontier", 305, None, True, (20, 45)),
    M("gemini-3-flash", "google/gemini-3-flash", "Google", "Small", "Google",
      "TPU V6e", "1m", "strong", 310, None, False, (0.5, 1.1)),
    M("gemini-2.5-pro", "google/gemini-2.5-pro", "Google", "Large", "Google",
      "TPU V6e", "1m", "strong", 0, None, False, (1.4, 2.8)),
    M("gemini-2.5-flash", "google/gemini-2.5-flash", "Google", "Micro",
      "Google", "TPU V6e", "1m", "mid", 0, None, False, (0.4, 0.9)),
    M("gemini-2.5-flash-lite", "google/gemini-2.5-flash-lite", "Google",
      "Nano", "Google", "TPU V6e", "1m", "nano", 90, None, False, (0.3, 0.7)),

    # Meta (AWS)
    M("llama-4-behemoth", "meta/llama-4-behemoth", "Meta", "Large", "AWS",
      "DGX H200/H100", "128k", "strong", 230, None, False, (2.5, 5.0)),
    M("llama-4-maverick", "meta/llama-4-maverick", "Meta", "Medium", "AWS",
      "DGX H800", "128k", "mid", 0, None, False, (1.8, 3.5)),
    M("llama-4-scout", "meta/llama-4-scout", "Meta", "Small", "AWS",
      "DGX A100", "128k", "small", 0, None, False, (1.0, 2.0)),
    M("llama-3.3-70b", "meta/llama-3.3-70b", "Meta", "Medium", "AWS",
      "DGX A100", "128k", "mid", 0, 280, False, (1.9, 3.8)),

    # Mistral (Azure)
    M("mistral-large-3", "mistral/mistral-large-3", "Mistral AI", "Medium",
      "Azure", "DGX H800", "128k", "mid", 200, None, False, (1.2, 2.4)),
    M("magistral-medium", "mistral/magistral-medium", "Mistral AI", "Medium",
      "Azure", "DGX H800", "128k", "mid", 210, None, True, (15, 40)),
    M("mistral-small-3.2", "mistral/mistral-small-3.2", "Mistral AI", "Small",
      "Azure", "DGX A100", "128k", "small", 120, None, False, (0.7, 1.4)),
    M("mistral-medium-3.1", "mistral/mistral-medium-3.1", "Mistral AI",
      "Medium", "Azure", "DGX H800", "128k", "mid", 0, 260, False, (1.1, 2.2)),

    # DeepSeek
    M("deepseek-v3.2", "deepseek/deepseek-v3.2", "DeepSeek", "Medium",
      "DeepSeek", "DGX H800", "128k", "strong", 170, None, False, (1.5, 3.0)),
    M("deepseek-v3.2-reasoner", "deepseek/deepseek-v3.2", "DeepSeek",
      "Medium", "DeepSeek", "DGX H800", "128k", "strong", 175, None, True, (25, 70)),
    M("deepseek-r1-0528", "deepseek/deepseek-r1-0528", "DeepSeek", "Medium",
      "DeepSeek", "DGX H800", "128k", "mid", 0, 240, True, (20, 60)),
    M("deepseek-v3.1-exp", "deepseek/deepseek-v3.1-exp", "DeepSeek", "Medium",
      "DeepSeek", "DGX H800", "128k", "mid", 0, 190, False, (1.6, 3.2)),

    # xAI
    M("grok-4.1", "xai/grok-4.1", "xAI", "Large", "xAI", "DGX H200/H100",
      "256k", "frontier", 290, None, False, (1.6, 3.2)),
    M("grok-4.1-heavy", "xai/grok-4.1", "xAI", "Large", "xAI",
      "DGX H200/H100", "256k", "frontier", 340, None, True, (80, 230)),
    M("grok-4", "xai/grok-4", "xAI", "Large", "xAI", "DGX H200/H100",
      "256k", "strong", 55, None, False, (1.7, 3.4)),
    M("grok-4-fast", "xai/grok-4-fast", "xAI", "Medium", "xAI", "DGX H800",
      "256k", "mid", 100, None, False, (0.9, 1.8)),
    M("grok-3-mini", "xai/grok-3-mini", "xAI", "Micro", "xAI", "DGX A100",
      "128k", "micro", 0, None, True, (10, 28)),

    # Alibaba (AWS)
    M("qwen3-max", "alibaba/qwen3-max", "Alibaba", "Large", "AWS",
      "DGX H200/H100", "256k", "strong", 240, None, False, (1.9, 3.8)),
    M("qwen3-235b-a22b", "alibaba/qwen3-235b-a22b", "Alibaba", "Medium",
      "AWS", "DGX H800", "256k", "mid", 0, None, False, (1.8, 3.6)),
    M("qwen3-235b-a22b-thinking", "alibaba/qwen3-235b-a22b", "Alibaba",
      "Medium", "AWS", "DGX H800", "256k", "mid", 10, None, True, (18, 50)),
    M("qwen3-32b", "alibaba/qwen3-32b", "Alibaba", "Small", "AWS",
      "DGX A100", "128k", "small", 0, None, False, (1.1, 2.2)),
    M("qwen3-14b", "alibaba/qwen3-14b", "Alibaba", "Micro", "AWS",
      "DGX A100", "128k", "micro", 0, None, False, (0.8, 1.6)),
    M("qwen3-4b", "alibaba/qwen3-4b", "Alibaba", "Nano", "AWS", "DGX A100",
      "128k", "nano", 0, None, False, (0.6, 1.2)),

]

BENCH_KEYS = list(BENCHMARK_CANDIDATES.keys())
# Columns actually populated in the synthetic file (Chatbot Arena left empty).
POPULATED_BENCHES = [k for k in BENCH_KEYS if k != "chatbot_arena"]
ARCH_KEY = {"intel": "intelligence_index", "gpqa": "gpqa", "hle": "hle",
            "mmlu": "mmlu_pro", "mmmu": "mmmu_pro", "critpt": "critpt",
            "lcb": "livecodebench", "sci": "scicode", "human": "humaneval",
            "term": "terminal_bench", "tau": "tau_bench", "telecom": "telecom",
            "apex": "apex_agents", "gdp": "gdpval", "aime24": "aime_2024",
            "aime25": "aime_2025", "math500": "math_500", "ifb": "ifbench",
            "lcr": "aa_lcr", "omni": "omniscience_acc",
            "halluc": "omniscience_halluc", "omni_idx": "omniscience_index"}


def sample_benchmarks(model: dict) -> dict[str, float]:
    arch = ARCHETYPES[model["arch"]]
    scores: dict[str, float] = {}
    for short, key in ARCH_KEY.items():
        rng_val = arch.get(short)
        if rng_val is None:
            continue
        scores[key] = round(float(rng.uniform(*rng_val)), 1)
    # specialisation nudges keep the landscape non-uniform
    if model["reasoning"]:
        for k in ("aime_2024", "aime_2025", "math_500", "gpqa"):
            if k in scores:
                scores[k] = min(99.0, scores[k] + rng.uniform(3, 9))
    if model["arch"] in ("nano", "micro"):
        # small models often skip specialised agentic benchmarks entirely
        for k in ("terminal_bench", "apex_agents", "gdpval", "telecom",
                  "scicode", "critpt", "hle"):
            scores.pop(k, None)
    # ~a fifth of models do not publish the Intelligence Index (the real file
    # documents it missing in ~27% of rows)
    if model["arch"] in ("micro", "nano") or rng.random() < 0.13:
        scores.pop("intelligence_index", None)
    return scores


def energy_wh(hw_gpu_kw: float, hw_non_kw: float, util: float, non_util: float,
              pue: float, seconds: float, batch: float) -> float:
    """(kW x s) -> kJ -> Wh, divided by concurrent-request batching."""
    kj = (hw_gpu_kw * util + hw_non_kw * non_util) * pue * seconds
    return kj * 1000.0 / 3600.0 / batch


def build_rows() -> list[dict]:
    days_total = (PERIOD_END - PERIOD_START).days
    dates = [PERIOD_START + timedelta(days=d)
             for d in range(0, days_total + 1, SNAPSHOT_EVERY_N_DAYS)]
    if dates[-1] != PERIOD_END:
        dates.append(PERIOD_END)

    # static per-model attributes
    catalog = []
    for m in MODELS:
        prof = SIZE_PROFILE[m["size"]]
        catalog.append({
            **m,
            "bench": sample_benchmarks(m),
            "tps": float(rng.uniform(*prof["tps"])),
            "rel_std": float(rng.uniform(0.13, 0.34)),
            "util_min": float(rng.uniform(0.32, 0.45)),
            "util_max": float(rng.uniform(0.72, 0.88)),
            "non_util": float(rng.uniform(0.55, 0.70)),
        })

    rows = []
    for d in dates:
        day = (d - PERIOD_START).days
        for m in catalog:
            if m["launch"] > day or (m["retire"] is not None and day > m["retire"]):
                continue
            host = HOSTS[m["host"]]
            gpu_kw, non_kw = HARDWARE[m["hw"]]
            batch = SIZE_PROFILE[m["size"]]["batch"]
            # small per-snapshot drift keeps snapshot selection meaningful
            tps = m["tps"] * float(rng.uniform(0.95, 1.05))
            ttft = float(rng.uniform(*m["ttft"])) * float(rng.uniform(0.9, 1.15))
            u_min = m["util_min"] * float(rng.uniform(0.97, 1.03))
            u_max = m["util_max"] * float(rng.uniform(0.97, 1.03))

            for length_label, n_tokens in LENGTHS:
                gen_s = n_tokens / max(tps, 1.0)
                total_s = ttft + gen_s
                e_min = energy_wh(gpu_kw, non_kw, u_min, m["non_util"],
                                  host["pue"], total_s, batch)
                e_max = energy_wh(gpu_kw, non_kw, u_max, m["non_util"],
                                  host["pue"], total_s, batch)
                e_comb = 0.5 * (e_min + e_max)

                def impacts(e_wh: float) -> dict:
                    kwh = e_wh / 1000.0
                    return {
                        "energy_wh": e_wh,
                        "carbon_gco2e": e_wh * host["cif"],
                        "water_site_ml": kwh * host["wue_site"] * 1000.0,
                        "water_source_ml": kwh * host["wue_source"] * 1000.0,
                        "water_total_ml": kwh * (host["wue_site"] + host["wue_source"]) * 1000.0,
                    }

                imp_min, imp_max = impacts(e_min), impacts(e_max)
                imp_comb = impacts(e_comb)

                row: dict = {
                    "SnapshotDate": d.isoformat(),
                    "Model": m["name"],
                    "API ID": m["api"],
                    "Company": m["company"],
                    "Size": m["size"],
                    "Hardware": m["hw"],
                    "Host": m["host"],
                    "ContextWindow": m["ctx"],
                    "length": length_label,
                    "Query Length": n_tokens,
                }
                # quality
                for key in BENCH_KEYS:
                    col = BENCHMARK_CANDIDATES[key][0]
                    if key == "chatbot_arena":
                        row[col] = np.nan          # documented empty
                    else:
                        row[col] = m["bench"].get(key, np.nan)
                # performance
                row["First AnswerToken (s)"] = round(ttft, 4)
                row["MedianFirst Chunk (s)"] = round(ttft * rng.uniform(0.93, 1.0), 4)
                for p, mult in (("P5", 0.55), ("P25", 0.78), ("P75", 1.35), ("P95", 2.1)):
                    row[f"{p} First Chunk (s)"] = round(ttft * mult * rng.uniform(0.97, 1.03), 4)
                row["MedianTokens/s"] = round(tps, 4)
                for p, mult in (("P5", 0.6), ("P25", 0.82), ("P75", 1.25), ("P95", 1.7)):
                    row[f"{p} Tokens/s"] = round(tps * mult * rng.uniform(0.98, 1.02), 4)
                # infrastructure (constant per host, per the dictionary)
                row["GPUs Power Draw"] = gpu_kw
                row["Non-GPUs Power Draw"] = non_kw
                row["Max GPU Power Utilization"] = round(u_max, 4)
                row["Min GPU Power Utilization"] = round(u_min, 4)
                row["Non-GPU Power Utilization"] = round(m["non_util"], 4)
                row["PUE"] = host["pue"]
                row["WUE (Site)"] = host["wue_site"]
                row["WUE (Source)"] = host["wue_source"]
                row["CIF"] = host["cif"]

                # per-query impact: 5 quantities x 3 scenarios x 2 statistics
                qty_cols = {"energy_wh": "Energy (Wh)",
                            "carbon_gco2e": "Carbon (gCO2e)",
                            "water_site_ml": "Water (Site, mL)",
                            "water_source_ml": "Water (Source, mL)",
                            "water_total_ml": "Water (Site & Source, mL)"}
                for qkey, qcol in qty_cols.items():
                    for scen, imp in (("Min", imp_min), ("Max", imp_max),
                                      ("Combined", imp_comb)):
                        mean = imp[qkey]
                        std = mean * m["rel_std"] * rng.uniform(0.92, 1.08)
                        row[f"Mean {scen} {qcol}"] = round(mean, 4)
                        row[f"Std {scen} {qcol}"] = round(std, 4)

                # projections & equivalents from this row's Combined means
                for n in (1, 50, 100):
                    e_mwh = imp_comb["energy_wh"] * n * 1e9 / 1e6
                    c_t = imp_comb["carbon_gco2e"] * n * 1e9 / 1e6
                    w_kl = imp_comb["water_total_ml"] * n * 1e9 / 1e6
                    row[f"Energy Consumption of {n} Billion Prompts"] = round(e_mwh, 4)
                    row[f"Carbon Emissions of {n} Billion Prompts"] = round(c_t, 4)
                    row[f"Water Consumption of {n} Billion Prompts"] = round(w_kl, 4)
                    row[f"Household Energy Equiv. of {n} Billion Prompts"] = round(e_mwh / 10.5, 1)
                    row[f"University Energy Equiv. of {n} Billion Prompts"] = round(e_mwh / 1e5, 1)
                    row[f"Gasoline Car Equiv. of {n} Billion Prompts"] = round(c_t / 4.6, 1)
                    row[f"Atlantic Flight Equiv. of {n} Billion Prompts"] = round(c_t / 1.0, 1)
                    row[f"Olympic Swimming Pools Equiv. of {n} Billion Prompts"] = round(w_kl / 2500.0, 1)
                    row[f"People Annual Drinking Water Equiv. of {n} Billion Prompts"] = round(w_kl / 1.0, 1)
                rows.append(row)
    return rows


COLUMN_ORDER = (
    [s.candidates[0] for s in IDENTIFICATION]
    + [BENCHMARK_CANDIDATES[k][0] for k in BENCH_KEYS]
    + [s.candidates[0] for s in PERFORMANCE]
    + [s.candidates[0] for s in INFRASTRUCTURE]
    + [f"{stat} {scen} {qname}"
       for qname in (names[0] for names in IMPACT_QUANTITIES.values())
       for scen in ("Min", "Max", "Combined")
       for stat in ("Mean", "Std")]
    + [f"Energy Consumption of {n} Billion Prompts" for n in (1, 50, 100)]
    + [f"Carbon Emissions of {n} Billion Prompts" for n in (1, 50, 100)]
    + [f"Water Consumption of {n} Billion Prompts" for n in (1, 50, 100)]
    + [f"{name} of {n} Billion Prompts"
       for name in EQUIVALENT_NAMES for n in (1, 50, 100)]
)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", default="data/synthetic_environmental_dataset.csv")
    args = parser.parse_args()

    rows = build_rows()
    df = pd.DataFrame(rows)
    df = df[COLUMN_ORDER]                      # enforce dictionary order
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(out, index=False)

    n_rows, n_cols = df.shape
    intel_col = "Artificial Analysis Intelligence Index"
    intel_missing = df[intel_col].isna().mean()
    print(f"wrote {out}")
    print(f"rows={n_rows} cols={n_cols}")
    print(f"snapshots={df['SnapshotDate'].nunique()} "
          f"models={df['Model'].nunique()} providers={df['Company'].nunique()} "
          f"hosts={df['Host'].nunique()}")
    print(f"intelligence index missing: {intel_missing:.1%} "
          f"(dictionary documents ~27%)")
    print(f"period: {df['SnapshotDate'].min()} .. {df['SnapshotDate'].max()}")
    sizes = df.groupby("SnapshotDate")["Model"].nunique()
    print(f"models per snapshot: min={sizes.min()} max={sizes.max()}")
    # internal consistency spot-check: carbon ~= energy x CIF
    e = df["Mean Combined Energy (Wh)"]
    c = df["Mean Combined Carbon (gCO2e)"]
    cif = df["CIF"]
    err = ((c - e * cif).abs() / c).max()
    print(f"consistency |carbon - energy*CIF|/carbon max rel err: {err:.2e}")


if __name__ == "__main__":
    main()
