"""Missions — where the payloads go, and who they belong to."""

from __future__ import annotations

import orbit3d
import orbit_view
import queries as Q
import streamlit as st
import theme as T


def render() -> None:
    df = Q.missions()
    if df.empty:
        st.info("The warehouse is empty. Run `make all` to populate it.")
        return

    _kpis(df)
    _scene()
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


def _scene() -> None:
    T.section(
        "Two decades of Falcon, flown",
        eyebrow="Live scene",
        body="Press play. Every launch lifts from the pad it actually flew from, releases its "
        "payload onto the orbit class it actually reached, and the booster meets the fate the "
        "record says it met — a blue ring for a recovery, a burst for a landing lost. Drag to "
        "turn the Earth, scroll to close in, hover a payload for its mission.",
    )
    orbit3d.render()
