"""
Plotly visual helpers — one consistent style across EcoPilot.

Legends live outside the plot area; every axis is labelled with its unit;
colours are colour-blind safe (green = recommended/frontier, grey =
dominated, blue = baseline).
"""

from __future__ import annotations

import pandas as pd
import plotly.graph_objects as go

from .ui.theme import PALETTE

ACCENT = PALETTE["emerald"]        # recommended / frontier
TEAL = PALETTE["teal"]             # secondary accent / alternatives
GREY = "#64748B"                   # dominated / inactive
BLUE = PALETTE["info"]             # baseline
ORANGE = PALETTE["warning"]        # budget / warning

LAYOUT = dict(
    template="plotly_dark",
    paper_bgcolor="rgba(0,0,0,0)",
    plot_bgcolor=PALETTE["bg_secondary"],
    font=dict(family="Inter, sans-serif", size=13, color=PALETTE["text_primary"]),
    margin=dict(l=60, r=30, t=44, b=50),
    legend=dict(
        orientation="h",
        yanchor="bottom",
        y=1.02,
        xanchor="right",
        x=1,
        bgcolor="rgba(18, 35, 27, 0.85)",
        bordercolor=PALETTE["border"],
        borderwidth=1,
        font=dict(color=PALETTE["text_primary"], size=12),
    ),
    hoverlabel=dict(
        bgcolor=PALETTE["bg_card"],
        bordercolor=PALETTE["emerald"],
        font=dict(color=PALETTE["text_primary"], size=12),
    ),
    coloraxis_showscale=False,
)


def apply(fig: go.Figure) -> go.Figure:
    fig.update_layout(**LAYOUT)
    fig.update_xaxes(
        gridcolor="rgba(167, 184, 173, 0.12)",
        zerolinecolor="rgba(167, 184, 173, 0.22)",
        linecolor=PALETTE["border"],
        tickfont=dict(color=PALETTE["text_secondary"]),
        title_font=dict(color=PALETTE["text_primary"]),
    )
    fig.update_yaxes(
        gridcolor="rgba(167, 184, 173, 0.12)",
        zerolinecolor="rgba(167, 184, 173, 0.22)",
        linecolor=PALETTE["border"],
        tickfont=dict(color=PALETTE["text_secondary"]),
        title_font=dict(color=PALETTE["text_primary"]),
    )
    return fig


# --------------------------------------------------------------------------
# EcoExplorer — quality vs impact scatter with the Pareto frontier
# --------------------------------------------------------------------------


def pareto_scatter(df: pd.DataFrame, *, quality_col: str, impact_col: str,
                   frontier_col: str, impact_label: str, impact_unit: str,
                   quality_label: str) -> go.Figure:
    """df must have model names as index plus quality, impact and a boolean
    frontier column."""
    front = df[df[frontier_col]]
    dom = df[~df[frontier_col]]

    fig = go.Figure()
    if len(dom):
        fig.add_trace(go.Scatter(
            x=dom[impact_col], y=dom[quality_col], mode="markers",
            name="Dominated",
            marker=dict(color=GREY, size=9, opacity=0.75),
            customdata=list(dom.index),
            hovertemplate="<b>%{customdata}</b><br>%{y:.0f} quality<br>"
                          f"%{{x:.3g}} {impact_unit}<extra></extra>"))
    if len(front):
        front = front.sort_values(impact_col)
        fig.add_trace(go.Scatter(
            x=front[impact_col], y=front[quality_col], mode="markers+lines",
            name="Pareto frontier", line=dict(color=ACCENT, width=2, dash="dot"),
            marker=dict(color=ACCENT, size=12, line=dict(width=1.5, color=PALETTE["bg_main"])),
            customdata=list(front.index),
            hovertemplate="<b>%{customdata}</b><br>%{y:.0f} quality<br>"
                          f"%{{x:.3g}} {impact_unit}<extra></extra>"))
    fig.update_xaxes(title=f"{impact_label} ({impact_unit}) per query")
    fig.update_yaxes(title=f"{quality_label} score")
    return apply(fig)


# --------------------------------------------------------------------------
# Smart Router — savings vs baselines
# --------------------------------------------------------------------------


def savings_bars(labels: list[str], values: list[float | None],
                 metric_label: str, unit: str) -> go.Figure:
    colors = [
        ACCENT if (v is not None and pd.notna(v) and float(v) >= 0) else ORANGE
        for v in values
    ]
    text = [
        f"{float(v):+.0%}" if (v is not None and pd.notna(v)) else "n/a"
        for v in values
    ]
    y_vals = [float(v) if (v is not None and pd.notna(v)) else 0.0 for v in values]
    fig = go.Figure(go.Bar(
        x=labels, y=y_vals,
        marker_color=colors, text=text, textposition="outside",
        textfont=dict(color=PALETTE["text_primary"]),
        cliponaxis=False,
        hovertemplate="%{x}: %{text}<extra></extra>"))
    fig.update_yaxes(title=f"{metric_label} saving vs baseline ({unit} avoided)")
    fig.update_yaxes(tickformat=".0%")
    return apply(fig)


def router_tradeoff_scatter(
    df: pd.DataFrame,
    *,
    winner: str | None,
    quality_baseline: str | None,
    current_model: str | None,
    quality_floor: float | None,
    max_impact: float | None,
    impact_label: str,
    impact_unit: str,
    quality_label: str,
) -> go.Figure:
    """Trade-off scatter for Smart Router: eligible vs filtered models with gates."""
    fig = go.Figure()
    work = df.dropna(subset=["quality", "impact"]).copy()
    work = work[work["impact"] > 0]
    if work.empty:
        return apply(fig)

    highlights = {m for m in (winner, quality_baseline, current_model) if m}
    rejected = work[(~work["eligible"]) & (~work.index.isin(highlights))]
    other_elig = work[work["eligible"] & (~work.index.isin(highlights))]

    if not rejected.empty:
        fig.add_trace(go.Scatter(
            x=rejected["impact"], y=rejected["quality"], mode="markers",
            name="Filtered out (Stage 1)",
            marker=dict(color=GREY, size=8, opacity=0.45, symbol="x"),
            customdata=list(rejected.index),
            hovertemplate="<b>%{customdata}</b> (rejected)<br>Quality %{y:.1f}<br>"
                          f"%{{x:.3g}} {impact_unit}<extra></extra>"))

    if not other_elig.empty:
        fig.add_trace(go.Scatter(
            x=other_elig["impact"], y=other_elig["quality"], mode="markers",
            name="Eligible alternatives",
            marker=dict(color=TEAL, size=10, opacity=0.85, line=dict(width=1, color=ACCENT)),
            customdata=list(other_elig.index),
            hovertemplate="<b>%{customdata}</b><br>Quality %{y:.1f}<br>"
                          f"%{{x:.3g}} {impact_unit}<extra></extra>"))

    for model_name, label, color, symbol, size in (
        (current_model, "Your baseline", ORANGE, "diamond", 13),
        (quality_baseline, "Strongest eligible", BLUE, "square", 13),
        (winner, "Recommended", ACCENT, "star", 16),
    ):
        if model_name and model_name in work.index:
            r = work.loc[model_name]
            fig.add_trace(go.Scatter(
                x=[r["impact"]], y=[r["quality"]], mode="markers",
                name=f"{label}: {model_name}",
                marker=dict(color=color, size=size, symbol=symbol, line=dict(width=1.5, color=PALETTE["bg_main"])),
                hovertemplate=f"<b>{model_name}</b> ({label})<br>Quality %{{y:.1f}}<br>"
                              f"%{{x:.3g}} {impact_unit}<extra></extra>"))

    if quality_floor is not None and pd.notna(quality_floor):
        fig.add_hline(
            y=float(quality_floor), line_dash="dash", line_color=BLUE,
            annotation_text=f"Quality gate ({quality_floor:.1f})",
            annotation_position="top right",
        )
    if max_impact is not None and pd.notna(max_impact):
        fig.add_vline(
            x=float(max_impact), line_dash="dash", line_color=ORANGE,
            annotation_text=f"Budget cap ({max_impact:.3g} {impact_unit})",
            annotation_position="top left",
        )

    fig.update_xaxes(title=f"{impact_label} ({impact_unit} / query)")
    fig.update_yaxes(title=f"{quality_label} score")
    return apply(fig)


# --------------------------------------------------------------------------
# EcoAgent — carbon budget gauge
# --------------------------------------------------------------------------


def budget_gauge(spent: float, budget: float, unit: str = "gCO2e") -> go.Figure:
    ratio = spent / budget if budget else 0.0
    fig = go.Figure(go.Indicator(
        mode="gauge+number",
        value=spent,
        number=dict(valueformat=".2f", suffix=f" {unit}", font=dict(color=PALETTE["text_primary"])),
        title=dict(text=f"Carbon budget: {budget:.1f} {unit}", font=dict(size=14, color=PALETTE["text_primary"])),
        gauge=dict(
            axis=dict(range=[0, max(budget, spent * 1.05)], tickwidth=1,
                      tickcolor=PALETTE["text_secondary"],
                      tickfont=dict(color=PALETTE["text_secondary"])),
            bar=dict(color=ACCENT if spent <= budget else ORANGE),
            bgcolor=PALETTE["bg_card"],
            bordercolor=PALETTE["border"],
            steps=[
                dict(range=[0, budget], color="rgba(16, 185, 129, 0.18)"),
            ],
            threshold=dict(line=dict(color=ORANGE, width=3), value=budget),
        )))
    fig.update_layout(
        height=230,
        margin=dict(l=40, r=40, t=60, b=20),
        paper_bgcolor="rgba(0,0,0,0)",
        font=dict(color=PALETTE["text_primary"]),
    )
    return fig


# --------------------------------------------------------------------------
# EcoSimulator — scenario comparison
# --------------------------------------------------------------------------


def _fmt_bar_value(v: float | None, unit: str) -> str:
    if v is None or pd.isna(v):
        return "n/a"
    v = float(v)
    if abs(v) < 10:
        return f"{v:.2f} {unit}"
    if abs(v) < 100:
        return f"{v:,.1f} {unit}"
    return f"{v:,.0f} {unit}"


def scenario_bars(results, attribute: str, title: str, unit: str) -> go.Figure:
    names = [r.name for r in results]
    raw_vals = [getattr(r, attribute) for r in results]
    y_vals = [float(v) if (v is not None and pd.notna(v)) else 0.0 for v in raw_vals]
    colors = [BLUE, ACCENT, TEAL][: len(results)]
    fig = go.Figure(go.Bar(
        x=names, y=y_vals, marker_color=colors,
        text=[_fmt_bar_value(v, unit) for v in raw_vals],
        textposition="outside",
        textfont=dict(color=PALETTE["text_primary"]),
        cliponaxis=False,
        hovertemplate="<b>%{x}</b><br>%{text}<extra></extra>"))
    fig.update_yaxes(title=f"{title} ({unit})")
    return apply(fig)


# --------------------------------------------------------------------------
# Data & Methodology — snapshot completeness
# --------------------------------------------------------------------------


def snapshot_completeness(completeness: pd.DataFrame) -> go.Figure:
    fig = go.Figure(go.Scatter(
        x=completeness["snapshot_date"], y=completeness["models"],
        mode="lines+markers", line=dict(color=BLUE, width=2),
        hovertemplate="%{x}<br>%{y} models with data<extra></extra>"))
    fig.update_xaxes(title="Snapshot date")
    fig.update_yaxes(title="Models with data")
    return apply(fig)


def benchmark_coverage_bars(cov: pd.DataFrame) -> go.Figure:
    fig = go.Figure(go.Bar(
        x=cov["benchmark"], y=cov["% models scored"],
        marker_color=[ACCENT if v >= 50 else ORANGE
                      for v in cov["% models scored"]],
        hovertemplate="<b>%{x}</b><br>%{y:.0f}% of models scored<extra></extra>"))
    fig.update_xaxes(title=None, tickangle=-45)
    fig.update_yaxes(title="% of models with a score", range=[0, 105])
    return apply(fig)
