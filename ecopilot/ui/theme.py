"""Shared Dark Emerald design tokens and Streamlit stylesheet for EcoPilot.

All UI pages and components read palette constants from `PALETTE` and rely on
`.eco-*` utility classes + `:root` CSS variables rather than scattering ad-hoc
colors or fragile Streamlit selectors across modules.
"""

from __future__ import annotations

import streamlit as st

PALETTE: dict[str, str] = {
    "bg_main": "#07110E",
    "bg_secondary": "#0D1B16",
    "bg_card": "#12231B",
    "bg_card_hover": "#172D23",
    "emerald": "#10B981",
    "emerald_dark": "#059669",
    "teal": "#2DD4BF",
    "text_primary": "#F0FDF4",
    "text_secondary": "#A7B8AD",
    "text_muted": "#849B8E",
    "border": "#244234",
    "border_strong": "#10B981",
    "success": "#34D399",
    "warning": "#FBBF24",
    "error": "#F87171",
    "info": "#38BDF8",
}


def get_theme_css() -> str:
    """Return shared Dark Emerald CSS rules anchored on CSS variables."""
    p = PALETTE
    return f"""
<style>
:root {{
  --eco-bg: {p['bg_main']};
  --eco-bg-2: {p['bg_secondary']};
  --eco-card: {p['bg_card']};
  --eco-card-hover: {p['bg_card_hover']};
  --eco-emerald: {p['emerald']};
  --eco-emerald-dark: {p['emerald_dark']};
  --eco-teal: {p['teal']};
  --eco-text: {p['text_primary']};
  --eco-text-2: {p['text_secondary']};
  --eco-text-muted: {p['text_muted']};
  --eco-border: {p['border']};
  --eco-success: {p['success']};
  --eco-warning: {p['warning']};
  --eco-error: {p['error']};
  --eco-info: {p['info']};
  --eco-radius: 12px;
}}

/* App & sidebar surfaces */
.stApp {{
  background-color: var(--eco-bg);
  color: var(--eco-text);
}}
[data-testid="stSidebar"] {{
  background-color: var(--eco-bg-2);
  border-right: 1px solid var(--eco-border);
}}

/* Typography hierarchy */
h1, h2, h3, h4 {{
  color: var(--eco-text);
  letter-spacing: -0.015em;
}}
.stCaption, [data-testid="stCaptionContainer"] {{
  color: var(--eco-text-2);
}}

/* Borders on Streamlit containers, metrics & expanders */
[data-testid="stMetric"] {{
  background-color: var(--eco-card);
  border: 1px solid var(--eco-border);
  border-radius: var(--eco-radius);
  padding: 12px 16px;
}}
[data-testid="stMetricLabel"] {{
  color: var(--eco-text-2);
}}
[data-testid="stMetricValue"] {{
  color: var(--eco-text);
}}
[data-testid="stVerticalBlockBorderWrapper"] > div {{
  border-color: var(--eco-border);
  border-radius: var(--eco-radius);
}}
[data-testid="stExpander"] {{
  background-color: var(--eco-bg-2);
  border: 1px solid var(--eco-border);
  border-radius: var(--eco-radius);
}}

/* Buttons */
.stButton > button {{
  border-radius: 10px;
  border: 1px solid var(--eco-border);
  transition: background-color 120ms ease, border-color 120ms ease;
}}
.stButton > button[kind="primary"] {{
  background-color: var(--eco-emerald);
  border-color: var(--eco-emerald);
  color: #041A12;
  font-weight: 600;
}}
.stButton > button[kind="primary"]:hover {{
  background-color: var(--eco-emerald-dark);
  border-color: var(--eco-emerald-dark);
  color: var(--eco-text);
}}
.stButton > button[kind="secondary"]:hover {{
  border-color: var(--eco-emerald);
  background-color: var(--eco-card);
}}

/* Shared EcoPilot semantic components */
.eco-card {{
  background-color: var(--eco-card);
  border: 1px solid var(--eco-border);
  border-radius: var(--eco-radius);
  padding: 14px 16px;
  height: 100%;
}}
.eco-tile-card {{
  min-height: 132px;
  display: flex;
  flex-direction: column;
  justify-content: space-between;
}}
.eco-card-selected {{
  background-color: var(--eco-card-hover);
  border: 2px solid var(--eco-emerald);
  border-radius: var(--eco-radius);
  padding: 14px 16px;
  height: 100%;
}}
.eco-tile-label {{
  font-size: 0.76rem;
  color: var(--eco-text-2);
  text-transform: uppercase;
  letter-spacing: 0.05em;
  font-weight: 600;
}}
.eco-tile-value {{
  font-size: 1.7rem;
  font-weight: 700;
  color: var(--eco-text);
  margin-top: 3px;
  line-height: 1.2;
}}
.eco-tile-hint {{
  font-size: 0.78rem;
  color: var(--eco-text-muted);
  margin-top: 4px;
}}
.eco-hero {{
  padding: 2rem 2rem;
  border-radius: 16px;
  margin-bottom: 1.4rem;
  background: linear-gradient(135deg, #071A14 0%, #0D2920 60%, #11382B 100%);
  border: 1px solid var(--eco-border);
  border-left: 4px solid var(--eco-emerald);
}}
.eco-sidebar-brand {{
  padding: 0.9rem 0.75rem;
  border-radius: var(--eco-radius);
  background: linear-gradient(135deg, #0B221A 0%, #113327 100%);
  border: 1px solid var(--eco-border);
  margin-bottom: 0.8rem;
}}
.eco-step-card {{
  background-color: var(--eco-card);
  border: 1px solid var(--eco-border);
  border-top: 3px solid var(--eco-emerald);
  border-radius: var(--eco-radius);
  padding: 12px 14px;
  height: 100%;
}}
.eco-pill {{
  display: inline-block;
  padding: 2px 10px;
  border-radius: 999px;
  font-size: 0.75rem;
  font-weight: 600;
  letter-spacing: 0.02em;
}}
.eco-pillar-grid {{
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(220px, 1fr));
  gap: 0.75rem;
  margin-top: 0.9rem;
}}
.eco-pillar {{
  background-color: rgba(13, 27, 22, 0.85);
  border: 1px solid var(--eco-border);
  border-top: 2px solid var(--eco-emerald);
  border-radius: 10px;
  padding: 0.75rem 0.9rem;
}}
.eco-pillar-title {{
  font-size: 0.85rem;
  font-weight: 700;
  color: var(--eco-text);
}}
.eco-pillar-body {{
  font-size: 0.82rem;
  color: var(--eco-text-2);
  margin-top: 0.25rem;
  line-height: 1.4;
}}
.eco-rationale-list {{
  margin: 0.45rem 0 0 1.1rem;
  padding: 0;
  color: var(--eco-text-2);
  font-size: 0.9rem;
  line-height: 1.5;
}}

/* Audit & HTML tables */
table.eco-audit-table {{
  width: 100%;
  border-collapse: collapse;
  background-color: var(--eco-bg-2);
  border: 1px solid var(--eco-border);
  border-radius: var(--eco-radius);
  overflow: hidden;
  font-size: 0.88rem;
}}
table.eco-audit-table th {{
  background-color: var(--eco-card);
  color: var(--eco-text);
  text-align: left;
  padding: 10px 12px;
  border-bottom: 1px solid var(--eco-border);
  font-weight: 600;
}}
table.eco-audit-table td {{
  color: var(--eco-text-2);
  padding: 9px 12px;
  border-bottom: 1px solid var(--eco-border);
  vertical-align: top;
}}
table.eco-audit-table tr:nth-child(even) td {{
  background-color: rgba(18, 35, 27, 0.45);
}}
</style>
"""


def inject_theme() -> None:
    """Inject the shared Dark Emerald CSS once per page render."""
    st.markdown(get_theme_css(), unsafe_allow_html=True)
