"""
Plotly visual helpers — one consistent style across EcoPilot.

Legends live outside the plot area; every axis is labelled with its unit;
colours are colour-blind safe (green = recommended/frontier, grey =
dominated, blue = baseline).
"""

from __future__ import annotations

import pandas as pd
import plotly.graph_objects as go

ACCENT = "#0e9f6e"        # recommended / frontier
GREY = "#9ca3af"          # dominated / inactive
BLUE = "#3b82f6"          # baseline
ORANGE = "#f59e0b"        # budget / warning

LAYOUT = dict(
    template="plotly_white",
    font=dict(family="Inter, sans-serif", size=13),
    margin=dict(l=60, r=30, t=40, b=50),
    legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
    coloraxis_showscale=False,
)


def apply(fig: go.Figure) -> go.Figure:
    fig.update_layout(**LAYOUT)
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
            marker=dict(color=ACCENT, size=12, line=dict(width=1, color="white")),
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
    colors = [ACCENT if (v is not None and v >= 0) else ORANGE
              for v in values]
    text = [f"{v:+.0%}" if v is not None and pd.notna(v) else "n/a"
            for v in values]
    fig = go.Figure(go.Bar(
        x=labels, y=[v if v is not None and pd.notna(v) else 0 for v in values],
        marker_color=colors, text=text, textposition="outside",
        hovertemplate="%{x}: %{text}<extra></extra>"))
    fig.update_yaxes(title=f"{metric_label} saving vs baseline ({unit} avoided)")
    fig.update_yaxes(tickformat=".0%")
    return apply(fig)


# --------------------------------------------------------------------------
# EcoAgent — carbon budget gauge
# --------------------------------------------------------------------------


def budget_gauge(spent: float, budget: float, unit: str = "gCO2e") -> go.Figure:
    ratio = spent / budget if budget else 0.0
    fig = go.Figure(go.Indicator(
        mode="gauge+number",
        value=spent,
        number=dict(valueformat=".2f", suffix=f" {unit}"),
        title=dict(text=f"Carbon budget: {budget:.1f} {unit}", font=dict(size=14)),
        gauge=dict(
            axis=dict(range=[0, max(budget, spent * 1.05)], tickwidth=1),
            bar=dict(color=ACCENT if spent <= budget else ORANGE),
            bgcolor="white",
            steps=[
                dict(range=[0, budget], color="#e6f6ef"),
            ],
            threshold=dict(line=dict(color=ORANGE, width=3), value=budget),
        )))
    fig.update_layout(height=230, margin=dict(l=40, r=40, t=60, b=20))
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
    colors = [BLUE, ACCENT, "#7ee0b3"][: len(results)]
    fig = go.Figure(go.Bar(
        x=names, y=y_vals, marker_color=colors,
        text=[_fmt_bar_value(v, unit) for v in raw_vals],
        textposition="outside",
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
