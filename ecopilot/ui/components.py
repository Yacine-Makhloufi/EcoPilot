"""Shared UI building blocks: tiles, badges, banners, provenance."""

from __future__ import annotations

import streamlit as st

from ..data import EcoData

GREEN = "#0e9f6e"
AMBER = "#f59e0b"
RED = "#ef4444"
BLUE = "#3b82f6"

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
            icon="🧪")
    else:
        st.info(
            f"Analysing **{data.provenance.file_name}** — "
            f"{data.provenance.rows:,} rows, {data.provenance.n_models} models, "
            f"{data.provenance.n_snapshots} snapshots "
            f"({data.provenance.snapshot_min} → {data.provenance.snapshot_max}).",
            icon="✅")


def tile(label: str, value: str, hint: str = "", color: str | None = None) -> None:
    """One metric tile inside a column."""
    st.markdown(
        f"""
        <div style="border:1px solid #e5e7eb; border-radius:12px; padding:14px 16px;
                    background:#ffffff; height:100%;">
          <div style="font-size:0.78rem; color:#6b7280; text-transform:uppercase;
                      letter-spacing:0.04em;">{label}</div>
          <div style="font-size:1.75rem; font-weight:700; color:{color or '#111827'};
                      margin-top:2px;">{value}</div>
          <div style="font-size:0.78rem; color:#9ca3af; margin-top:2px;">{hint}</div>
        </div>
        """, unsafe_allow_html=True)


def confidence_badge(badge: str) -> str:
    return f"""<span style="background:{CONF_COLOR.get(badge, '#9ca3af')}1a;
        color:{CONF_COLOR.get(badge, '#4b5563')}; padding:2px 10px; border-radius:999px;
        font-weight:600; font-size:0.85rem;">{badge} data confidence</span>"""


def status_chip(status: str) -> str:
    color = STATUS_COLOR.get(status, "#9ca3af")
    icon = {"pass": "✔", "warn": "▲", "fail": "✖"}.get(status, "•")
    return (f'<span style="color:{color}; font-weight:700;">{icon} {status}</span>')


def provenance_block(data: EcoData, extra: dict[str, str] | None = None) -> None:
    p = data.provenance
    with st.expander("Data provenance", expanded=False):
        left, right = st.columns(2)
        left.markdown(f"""
**Source file** — `{p.file_name}`
**Rows / columns** — {p.rows:,} / {p.columns}
**Snapshots** — {p.n_snapshots} dates, {p.snapshot_min} → {p.snapshot_max}
**Models** — {p.n_models} from {p.n_providers} providers
        """)
        right.markdown(f"""
**Scenario** — {p.scenario}
**Measurement** — {p.measurement}
**Snapshot rule** — each model uses its own latest snapshot
**Imputation** — none; missing scores exclude a model from that task
        """)
        for note in p.notes:
            st.caption(note)
        if extra:
            st.caption(" · ".join(f"{k}: {v}" for k, v in extra.items()))


def section(title: str, caption: str = "") -> None:
    st.markdown(f"### {title}")
    if caption:
        st.caption(caption)
