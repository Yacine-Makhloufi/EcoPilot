"""Shared UI building blocks: tiles, badges, cards, banners, provenance."""

from __future__ import annotations

import numpy as np
import streamlit as st

from ..data import EcoData
from .theme import PALETTE

GREEN = PALETTE["success"]
EMERALD = PALETTE["emerald"]
TEAL = PALETTE["teal"]
AMBER = PALETTE["warning"]
RED = PALETTE["error"]
BLUE = PALETTE["info"]

STATUS_COLOR = {"pass": GREEN, "warn": AMBER, "fail": RED}
CONF_COLOR = {"High": GREEN, "Medium": AMBER, "Low": RED}


def data_banner(data: EcoData) -> None:
    """Prominent, honest indicator of which file backs the analysis."""
    if data.is_synthetic:
        st.warning(
            "**Synthetic fallback dataset in use.** The official "
            "`master_environmental_dataset.csv` was not found in `./data/`. "
            "All numbers are modelled placeholders (internally consistent "
            "physics, same schema) so every feature works end-to-end. Drop "
            "the official CSV into `./data/` and restart to analyse real data.",
            icon="🧪",
        )
    else:
        st.info(
            f"Analysing **{data.provenance.file_name}** — "
            f"{data.provenance.rows:,} rows, {data.provenance.n_models} models, "
            f"{data.provenance.n_snapshots} snapshots "
            f"({data.provenance.snapshot_min} → {data.provenance.snapshot_max}).",
            icon="✅",
        )


def hero_banner(title: str, subtitle: str, description: str = "") -> None:
    """Primary hero surface styled with the Dark Emerald design system."""
    desc_html = (
        f'<p style="color:{PALETTE["text_secondary"]}; font-size:0.95rem; '
        f'margin:0.65rem 0 0;">{description}</p>'
        if description
        else ""
    )
    st.markdown(
        f"""
        <div class="eco-hero">
          <h1 style="color:{PALETTE['text_primary']}; margin:0; font-size:2.4rem;">{title}</h1>
          <p style="color:{PALETTE['emerald']}; font-size:1.15rem; font-weight:600;
                    margin:0.35rem 0 0;">{subtitle}</p>
          {desc_html}
        </div>
        """,
        unsafe_allow_html=True,
    )


def tile(label: str, value: str, hint: str = "", color: str | None = None) -> None:
    """One Dark Emerald metric tile inside a column."""
    val_color = color or PALETTE["text_primary"]
    st.markdown(
        f"""
        <div class="eco-card eco-tile-card">
          <div>
            <div class="eco-tile-label">{label}</div>
            <div class="eco-tile-value" style="color:{val_color};">{value}</div>
          </div>
          <div class="eco-tile-hint">{hint}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def confidence_badge(badge: str) -> str:
    col = CONF_COLOR.get(badge, PALETTE["text_secondary"])
    return (
        f'<span class="eco-pill" style="background:{col}24; color:{col}; '
        f'border:1px solid {col}55;">{badge} data confidence</span>'
    )


def confidence_card(conf: dict) -> None:
    """Reusable confidence tile backed by the shared Dark Emerald card surface."""
    rel_std_txt = f"±{conf['rel_std']:.0%}" if np.isfinite(conf["rel_std"]) else "±n/a"
    age_txt = f"{int(conf['age_days'])}d age" if np.isfinite(conf["age_days"]) else "age n/a"
    st.markdown(
        f"""
        <div class="eco-card eco-tile-card">
          <div>
            <div class="eco-tile-label">Data confidence</div>
            <div style="margin-top:8px;">{confidence_badge(conf['badge'])}</div>
          </div>
          <div class="eco-tile-hint" style="margin-top:8px;">
            coverage {conf['coverage']:.0%} · {rel_std_txt} std · {age_txt}
          </div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def selection_card(title: str, subtitle: str, *, selected: bool = False) -> None:
    """Reusable selectable card (e.g., Adaptive EcoAgent demo case picker)."""
    cls = "eco-card-selected" if selected else "eco-card"
    st.markdown(
        f"""
        <div class="{cls}">
          <div style="font-weight:700; color:{PALETTE['text_primary']};">{title}</div>
          <div style="color:{PALETTE['text_secondary']}; font-size:0.82rem; margin-top:4px;">
            {subtitle}
          </div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def status_chip(status: str) -> str:
    color = STATUS_COLOR.get(status, PALETTE["text_secondary"])
    icon = {"pass": "✔", "warn": "▲", "fail": "✖"}.get(status, "•")
    return f'<span style="color:{color}; font-weight:700;">{icon} {status}</span>'


def provenance_block(data: EcoData, extra: dict[str, str] | None = None) -> None:
    p = data.provenance
    with st.expander("Data provenance", expanded=False):
        left, right = st.columns(2)
        left.markdown(
            f"- **Source file:** `{p.file_name}`\n"
            f"- **Rows / columns:** {p.rows:,} / {p.columns}\n"
            f"- **Snapshots:** {p.n_snapshots} dates, {p.snapshot_min} → {p.snapshot_max}\n"
            f"- **Models:** {p.n_models} from {p.n_providers} providers"
        )
        right.markdown(
            f"- **Scenario:** {p.scenario}\n"
            f"- **Measurement:** {p.measurement}\n"
            "- **Snapshot rule:** each model uses its own latest snapshot\n"
            "- **Imputation:** none; missing scores exclude a model from that task"
        )
        for note in p.notes:
            st.caption(note)
        if extra:
            st.caption(" · ".join(f"{k}: {v}" for k, v in extra.items()))


def section(title: str, caption: str = "") -> None:
    st.markdown(f"### {title}")
    if caption:
        st.caption(caption)
