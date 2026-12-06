"""
Prompt Efficiency Assistant — a lightweight utility, not a second optimizer.

What it does (concept, feature 4):
    * estimates the prompt's token count (heuristic, labelled as such)
    * detects unnecessary repetition and verbose filler
    * proposes a shorter equivalent prompt (rule-based, user-editable)
    * shows the estimated per-query impact of OUTPUT-length targets, using
      the dataset's length categories (300 / 1,000 / 1,500 / 2,000 tokens)

What it deliberately does NOT do:
    * claim that a rewritten prompt saves carbon. A prompt's length does not
      determine the answer's length, and the dataset varies OUTPUT tokens
      only — so carbon differences are estimated solely for the chosen
      output-length target, never for the rewrite itself.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

import numpy as np

FILLER_PATTERNS: list[tuple[str, str]] = [
    (r"\bin great detail\b", ""),
    (r"\bevery possible aspect(s)? of\b", ""),
    (r"\bevery possible aspect\b", ""),
    (r"\ball possible\b", ""),
    (r"\bevery conceivable\b", ""),
    (r"\bas much as possible\b", ""),
    (r"\bit is important to note that\b", ""),
    (r"\bit is important to\b", ""),
    (r"\bplease note that\b", ""),
    (r"\bkeep in mind that\b", ""),
    (r"\bi would like you to\b", ""),
    (r"\bi want you to\b", ""),
    (r"\bif you could\b", ""),
    (r"\bat your earliest convenience\b", ""),
    (r"\bkindly\b", ""),
    (r"\bbasically\b", ""),
    (r"\bactually\b", ""),
    (r"\bin order to\b", "to"),
    (r"\bdue to the fact that\b", "because"),
    (r"\bat this point in time\b", "now"),
    (r"\bthe vast majority of\b", "most"),
]

REPEAT_ENDINGS = [r"\.{3,}", r"\u2026", r"\betc\.\s*(etc\.)?", r"\band so on\b",
                  r"\band more\b", r"\bamong others\b"]


@dataclass
class PromptReport:
    chars: int
    words: int
    est_tokens: int
    fillers_found: list[str]
    repeated_phrases: list[str]
    duplicate_sentences: list[str]
    rewritten: str
    rewritten_est_tokens: int


def estimate_tokens(text: str) -> int:
    """Rough token estimate (~4 characters per token for English)."""
    if not text.strip():
        return 0
    return max(1, int(round(len(text) / 4.0)))


def _find_repeats(text: str) -> list[str]:
    """3+-word phrases that appear more than once."""
    words = re.findall(r"[A-Za-z0-9']+", text.lower())
    seen: dict[str, int] = {}
    for n in (4, 3):
        for i in range(len(words) - n + 1):
            gram = " ".join(words[i:i + n])
            seen[gram] = seen.get(gram, 0) + 1
    return sorted([g for g, c in seen.items() if c > 1 and len(g) > 12])[:8]


def _find_duplicate_sentences(text: str) -> list[str]:
    parts = [s.strip() for s in re.split(r"[.!?]+", text) if len(s.strip()) > 10]
    seen, dups = set(), []
    for s in parts:
        key = re.sub(r"\W+", " ", s.lower()).strip()
        if key in seen and s not in dups:
            dups.append(s)
        seen.add(key)
    return dups


def analyse(text: str) -> PromptReport:
    est = estimate_tokens(text)

    fillers = []
    for pattern, _ in FILLER_PATTERNS:
        m = re.search(pattern, text, flags=re.IGNORECASE)
        if m:
            fillers.append(m.group(0))

    # ---- rule-based shorter equivalent ----------------------------------
    rewritten = text
    for pattern, repl in FILLER_PATTERNS:
        rewritten = re.sub(pattern, repl, rewritten, flags=re.IGNORECASE)
    for pattern in REPEAT_ENDINGS:
        rewritten = re.sub(pattern, ".", rewritten, flags=re.IGNORECASE)
    # drop duplicate sentences
    parts = [s.strip() for s in re.split(r"(?<=[.!?])\s+", rewritten) if s.strip()]
    seen, kept = set(), []
    for s in parts:
        key = re.sub(r"\W+", " ", s.lower()).strip()
        if key not in seen:
            kept.append(s)
        seen.add(key)
    rewritten = re.sub(r"\s{2,}", " ", " ".join(kept)).strip()
    # clean up punctuation orphaned by filler removal (", ," etc.)
    rewritten = re.sub(r"\s+([,.;:!])", r"\1", rewritten)      # space before punct
    rewritten = re.sub(r"(?:,\s*){2,}", ", ", rewritten)      # stacked commas
    rewritten = re.sub(r"\b(including|and|or|but|with)\s*,\s*(and|or)\b",
                       r"\2", rewritten, flags=re.IGNORECASE)  # "including, and"
    rewritten = re.sub(r"(?:\b(and|or)\s+){2,}", r"\1 ", rewritten,
                       flags=re.IGNORECASE)                    # stacked and/or
    rewritten = re.sub(r",\s*\.", ".", rewritten)            # comma before dot
    rewritten = re.sub(r"\b(including|with|for|and|or)\s*[,.;]", r"\1",
                       rewritten, flags=re.IGNORECASE)   # dangling connectors
    rewritten = re.sub(r"\.{2,}", ".", rewritten)            # stacked dots
    rewritten = re.sub(r"\s{2,}", " ", rewritten).strip()
    rewritten = rewritten.rstrip(" ,")
    if rewritten and not rewritten.endswith((".", "!", "?", ":")):
        rewritten += "."

    return PromptReport(
        chars=len(text),
        words=len(text.split()),
        est_tokens=est,
        fillers_found=fillers,
        repeated_phrases=_find_repeats(text),
        duplicate_sentences=_find_duplicate_sentences(text),
        rewritten=rewritten,
        rewritten_est_tokens=estimate_tokens(rewritten),
    )


def output_target_impact(data, model: str, metric: str = "carbon") -> list[dict]:
    """Per-query impact for each output-length category (dataset-backed)."""
    from .data import LENGTH_ORDER, LENGTH_TOKENS  # local import: avoid cycle
    rows = []
    for length in LENGTH_ORDER:
        mean, std = data.impact_for(model, length, metric)
        if np.isnan(mean):
            continue
        rows.append({
            "output target": f"{LENGTH_TOKENS[length]:,} tokens ({length})",
            "per-query impact": round(mean, 4),
            "± (reported std)": round(std, 4) if not np.isnan(std) else None,
        })
    if rows:
        base = rows[0]["per-query impact"]
        for r in rows:
            r["vs shortest"] = f"×{r['per-query impact'] / base:.1f}" if base else ""
    return rows
