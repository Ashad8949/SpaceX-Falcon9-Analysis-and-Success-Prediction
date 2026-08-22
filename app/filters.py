"""The shared filter bar.

Filters sit in one row directly above the charts they govern, not in a
sidebar drawer — the reader can see what the numbers are conditioned on
without opening anything.
"""

from __future__ import annotations

import pandas as pd
import streamlit as st

FAMILIES = ["Falcon 9", "Falcon Heavy", "Falcon 1"]


def launch_filters(df: pd.DataFrame, key: str) -> tuple[pd.DataFrame, str]:
    """Render the bar, return (filtered frame, human-readable description)."""
    years = df["launched_at"].dt.year
    lo, hi = int(years.min()), int(years.max())

    left, right = st.columns([3, 2], vertical_alignment="bottom")
    with left:
        span = st.slider(
            "Launch years",
            min_value=lo,
            max_value=hi,
            value=(lo, hi),
            key=f"{key}_years",
            label_visibility="visible",
        )
    with right:
        present = [f for f in FAMILIES if f in set(df["family"])]
        picked = st.pills(
            "Vehicle",
            present,
            selection_mode="multi",
            default=present,
            key=f"{key}_family",
        )

    picked = picked or present
    out = df[years.between(*span) & df["family"].isin(picked)]

    scope = f"{span[0]}–{span[1]}"
    if set(picked) != set(present):
        scope += " · " + ", ".join(picked)
    return out, scope


def empty_guard(df: pd.DataFrame) -> bool:
    """True when there is nothing to draw; renders the explanation itself."""
    if df.empty:
        st.info("No launches match these filters. Widen the year range or add a vehicle.")
        return True
    return False
