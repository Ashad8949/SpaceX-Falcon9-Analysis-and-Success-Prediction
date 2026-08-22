"""Missions — where the payloads go, and who they belong to."""

from __future__ import annotations

import orbit_view
import queries as Q
import streamlit as st


def render() -> None:
    df = Q.missions()
    if df.empty:
        st.info("The warehouse is empty. Run `make all` to populate it.")
        return

    _kpis(df)
    orbit_view.render_section()
    orbit_view.render_browser()


def _kpis(df) -> None:
    internal = df[df["customer"] == "Starlink (internal)"]
    recent = df[
        df["launched_at"] >= df["launched_at"].max() - __import__("pandas").Timedelta(days=365)
    ]
    recent_internal = (
        100 * (recent["customer"] == "Starlink (internal)").mean() if len(recent) else 0
    )
    leo = 100 * df["orbit_abbrev"].eq("LEO").mean()
    value = df["launch_cost_usd"].sum()

    c = st.columns(5, gap="small")
    c[0].metric("Missions flown", f"{len(df):,}")
    c[1].metric(
        "Distinct mission types",
        f"{df['mission_type'].nunique()}",
        help="Communications dominates; the tail is science, resupply and defence.",
    )
    c[2].metric(
        "Bound for low Earth orbit",
        f"{leo:.0f}%",
        help="Share of all completed launches whose destination class was LEO.",
    )
    c[3].metric(
        "Flown for SpaceX itself",
        f"{recent_internal:.0f}%",
        delta=f"{recent_internal - 100 * len(internal) / len(df):+.0f} pts vs all-time",
        help="Starlink share of the last 12 months.",
    )
    c[4].metric(
        "List value flown",
        f"${value / 1e9:.1f} B",
        help="Sum of LL2's published vehicle list prices. A price, not a cost, and not "
        "what SpaceX charges itself.",
    )
