"""
EcoPilot task taxonomy.

Engine step 1: map a user's request to a *task type*, and each task type to
the benchmark columns that measure it. A model is only eligible for a task if
it has at least one of the task's benchmarks — missing benchmarks are never
imputed (a model without a coding score cannot prove it meets a coding
quality bar, so it is excluded from coding recommendations, not scored on a
guessed value).
"""

from __future__ import annotations

import re
from dataclasses import dataclass


@dataclass(frozen=True)
class TaskType:
    key: str
    label: str
    description: str
    # Benchmark keys in priority order: the first one a model has is used as
    # its task-quality score; the others act as fallback / coverage signal.
    benchmarks: tuple[str, ...]
    # Keywords for the lightweight classifier.
    keywords: tuple[str, ...]


TASKS: dict[str, TaskType] = {
    "coding": TaskType(
        "coding", "Coding",
        "Writing, reviewing or debugging code.",
        ("livecodebench", "humaneval", "scicode", "terminal_bench"),
        ("code", "python", "javascript", "function", "bug", "debug", "sql",
         "compile", "refactor", "unit test", "api endpoint", "script",
         "regex", "algorithm", "class", "html", "css", "java", "c++", "rust"),
    ),
    "reasoning": TaskType(
        "reasoning", "Reasoning & analysis",
        "Multi-step reasoning, science, knowledge questions.",
        ("gpqa", "mmlu_pro", "mmmu_pro", "hle", "critpt"),
        ("why", "explain", "analyse", "analyze", "reason", "prove", "physics",
         "chemistry", "biology", "compare", "evaluate", "argue", "strategy",
         "diagnose", "root cause", "trade-off", "tradeoff"),
    ),
    "math": TaskType(
        "math", "Mathematics",
        "Competition-style mathematics and exact calculation.",
        ("aime_2025", "aime_2024", "math_500"),
        ("math", "equation", "solve for", "integral", "derivative",
         "probability", "matrix", "proof", "calculate", "geometry", "algebra"),
    ),
    "instruction": TaskType(
        "instruction", "Instruction following",
        "Following detailed formatting and constraint instructions.",
        ("ifbench", "intelligence_index"),
        ("format", "exactly", "word limit", "list of", "in json", "table with",
         "follow these instructions", "max 3", "no more than", "only use"),
    ),
    "long_context": TaskType(
        "long_context", "Long context",
        "Working over long documents or large contexts.",
        ("aa_lcr", "intelligence_index"),
        ("document", "pdf", "transcript", "whole file", "entire article",
         "summarize this", "summarise this", "long text", "chapter", "log file",
         "extract from"),
    ),
    "tool_use": TaskType(
        "tool_use", "Tool use & agents",
        "Agentic workflows, tool calling, professional tasks.",
        ("tau_bench", "apex_agents", "gdpval", "telecom", "terminal_bench"),
        ("agent", "tool", "function call", "browse", "search the web",
         "book", "schedule", "workflow", "multi-step task", "autonomous",
         "api call", "orchestrate"),
    ),
    "general": TaskType(
        "general", "General assistance",
        "Everyday questions, writing and chat.",
        ("intelligence_index", "gpqa", "mmlu_pro"),
        (),  # default fallback
    ),
}

TASK_ORDER = ("coding", "reasoning", "math", "instruction",
              "long_context", "tool_use", "general")


def classify_text(text: str) -> tuple[str, float]:
    """Lightweight keyword classifier.

    Returns (task_key, confidence 0-1). Confidence is the share of matched
    keyword hits attributable to the winning task — a rough signal that the
    UI always lets the user override.
    """
    text_l = " " + re.sub(r"[^a-z0-9+# ]", " ", text.lower()) + " "
    scores: dict[str, int] = {}
    for task in TASKS.values():
        hits = 0
        for kw in task.keywords:
            if f" {kw} " in text_l or text_l.strip().startswith(kw + " "):
                hits += 1
        if hits:
            scores[task.key] = hits
    if not scores:
        return "general", 0.0
    best = max(scores, key=lambda k: scores[k])
    total = sum(scores.values())
    return best, round(scores[best] / total, 2)


def task_for(task_key: str) -> TaskType:
    return TASKS.get(task_key, TASKS["general"])
