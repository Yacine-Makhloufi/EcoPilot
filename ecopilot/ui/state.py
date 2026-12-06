"""Shared, cached application state (data + engine), built once per session."""

from __future__ import annotations

import streamlit as st

from ..data import EcoData
from ..engine import DecisionEngine


@st.cache_resource(show_spinner="Loading and validating the dataset…")
def get_data() -> EcoData | None:
    try:
        return EcoData.load()
    except FileNotFoundError as exc:
        st.error(str(exc))
        return None


@st.cache_resource(show_spinner=False)
def get_engine() -> DecisionEngine:
    return DecisionEngine(get_data())
