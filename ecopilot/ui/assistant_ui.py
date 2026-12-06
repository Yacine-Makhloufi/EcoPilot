"""Prompt Efficiency Assistant — a utility, honestly bounded."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from .. import viz
from ..data import ENV_METRICS
from .. import prompt_assistant as pa
from .components import data_banner, provenance_block, section
from .state import get_data

DEFAULT_PROMPT = ("Please note that I would like you to explain in great "
                  "detail everything about Python loops, including every "
                  "possible aspect, every possible aspect, and please note "
                  "that it is important to cover all possible examples and "
                  "more, etc...")


def render() -> None:
    data = get_data()
    if data is None:
        st.stop()

    st.title("Prompt Efficiency Assistant")
    st.caption("Avoid unnecessary computation while preserving your "
               "requirements. A lightweight utility — not a claim that short "
               "prompts cause short answers.")
    data_banner(data)

    text = st.text_area("Your prompt", value=DEFAULT_PROMPT, height=140)

    if text.strip():
        report = pa.analyse(text)
        t1, t2, t3, t4 = st.columns(4)
        with t1:
            st.metric("Estimated prompt tokens", report.est_tokens,
                      help="Heuristic: ~4 characters per token. An estimate, "
                           "not a tokenizer output.")
        with t2:
            st.metric("Words", report.words)
        with t3:
            st.metric("Filler phrases", len(report.fillers_found))
        with t4:
            st.metric("Repeated content",
                      len(report.repeated_phrases) + len(report.duplicate_sentences))

        if report.fillers_found or report.repeated_phrases \
                or report.duplicate_sentences:
            findings = []
            if report.fillers_found:
                findings.append("- Verbose filler: " + ", ".join(
                    f"\"{f}\"" for f in report.fillers_found))
            if report.repeated_phrases:
                findings.append("- Repeated phrases: " + ", ".join(
                    f"\"{p}\"" for p in report.repeated_phrases))
            if report.duplicate_sentences:
                findings.append("- Duplicate sentences: " + ", ".join(
                    f"\"{s[:40]}…\"" if len(s) > 40 else f"\"{s}\""
                    for s in report.duplicate_sentences))
            st.markdown("**Findings**\n\n" + "\n".join(findings))

        c_before, c_after = st.columns(2)
        with c_before:
            st.markdown("**Original** "
                        f"({report.est_tokens} est. tokens)")
            st.text(text)
        with c_after:
            st.markdown(f"**Suggested equivalent** "
                        f"({report.rewritten_est_tokens} est. tokens, "
                        f"−{max(0, report.est_tokens - report.rewritten_est_tokens)})")
            st.text(report.rewritten if report.rewritten else text)

    st.divider()

    # ---- output length targets ------------------------------------------------
    section("What actually drives impact: the output length target")
    st.caption("The dataset varies **output** tokens (300 / 1,000 / 1,500 / "
               "2,000), not prompt length. So impact differences are "
               "estimated for the answer-length target you choose — never "
               "for the rewrite above.")

    c1, c2 = st.columns([1, 2])
    with c1:
        model = st.selectbox("Model", data.models(),
                             index=data.models().index("gpt-5.2")
                             if "gpt-5.2" in data.models() else 0)
        metric = st.selectbox("Metric", list(ENV_METRICS),
                              format_func=lambda m: ENV_METRICS[m][1])
    with c2:
        rows = pa.output_target_impact(data, model, metric)
        if rows:
            m_unit = ENV_METRICS[metric][2]
            st.dataframe(pd.DataFrame(rows), use_container_width=True,
                         hide_index=True)
            st.caption(f"Per-query {ENV_METRICS[metric][1].lower()} "
                       f"({m_unit}, Combined scenario) for each output-length "
                       f"category. Choosing a 300-token target instead of "
                       "2,000 typically saves far more than any prompt edit.")
        else:
            st.info("No impact data for this model.")

    with st.expander("What this tool does NOT claim"):
        st.markdown(
            "- It does **not** claim a carbon saving from rewriting your "
            "prompt: a short question can require a long answer, and the "
            "dataset contains no prompt-length sensitivity.\n"
            "- Token counts are estimates (~4 characters/token), shown to "
            "make verbosity visible, not billed.\n"
            "- The only dataset-backed numbers on this page are the "
            "per-query impacts of the **output-length targets** above.")

    provenance_block(data)
