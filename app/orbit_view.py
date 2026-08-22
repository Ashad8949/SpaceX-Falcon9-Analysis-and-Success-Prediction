"""The mission browser: the full manifest as a searchable table.

The 3D destination scene that used to live here moved to `orbit3d.py`,
which renders it in WebGL. This module keeps the tabular view, which is
what carries the information when the scene cannot run.
"""

from __future__ import annotations

import queries as Q
import streamlit as st
import theme as T

EARTH_RADIUS_KM = 6371

# orbit_abbrev -> (label, nominal altitude km, plot radius, typical inclination deg)
# Altitudes and inclinations are published characteristics of each orbit class,
# not measurements of individual missions. Plot radius is a deliberate
# compression: the ordering is true, the spacing is not.
ORBITS: dict[str, tuple[str, float, float, float]] = {
    "LEO": ("Low Earth", 550, 1.20, 50),
    "SSO": ("Sun-synchronous", 700, 1.30, 98),
    "PO": ("Polar", 800, 1.38, 90),
    "MEO": ("Medium Earth", 20_200, 1.66, 55),
    "Elliptical": ("Elliptical", 20_000, 1.74, 30),
    "GTO": ("Geo transfer", 35_786, 1.86, 27),
    "HEO": ("High Earth", 35_000, 1.94, 40),
    "Direct-GEO": ("Geostationary", 35_786, 2.02, 0),
    "Super-GTO": ("Supersync transfer", 60_000, 2.10, 27),
    "LO": ("Lunar", 384_400, 2.30, 20),
    "Sub": ("Suborbital", 100, 1.06, 30),
}
# Everything past lunar — heliocentric, the Lagrange points, the asteroid
# mission — is an escape trajectory rather than an orbit of Earth.
ESCAPE = ("Escape trajectory", float("nan"), 2.46, 15)


def render_browser() -> None:
    df = Q.missions()
    if df.empty:
        return
    T.section(
        "Every mission on the record",
        eyebrow="Browse",
        body="The full manifest with destination, customer and the published list price for the "
        "vehicle that flew it.",
    )
    term = st.text_input(
        "Search missions", placeholder="Starlink, Crew, GPS, Europa…", label_visibility="collapsed"
    )
    view = df
    if term:
        mask = (
            view["launch_name"].str.contains(term, case=False, na=False)
            | view["mission_description"].str.contains(term, case=False, na=False)
            | view["mission_type"].str.contains(term, case=False, na=False)
        )
        view = view[mask]
        st.caption(f"{len(view):,} of {len(df):,} missions match “{term}”.")

    st.dataframe(
        view[
            [
                "launched_at",
                "launch_name",
                "mission_type",
                "orbit_abbrev",
                "customer",
                "launch_cost_usd",
                "landing_outcome",
                "mission_description",
            ]
        ].sort_values("launched_at", ascending=False),
        hide_index=True,
        width="stretch",
        height=420,
        column_config={
            "launched_at": st.column_config.DatetimeColumn("Launched", format="YYYY-MM-DD"),
            "launch_name": st.column_config.TextColumn("Mission", width="medium"),
            "mission_type": st.column_config.TextColumn("Type", width="small"),
            "orbit_abbrev": st.column_config.TextColumn("Orbit", width="small"),
            "customer": st.column_config.TextColumn("Customer", width="small"),
            "launch_cost_usd": st.column_config.NumberColumn(
                "List price",
                format="dollar",
                help="LL2's published price for the vehicle configuration — the whole launch, "
                "not the payload.",
            ),
            "landing_outcome": st.column_config.TextColumn("Recovery", width="small"),
            "mission_description": st.column_config.TextColumn("Description", width="large"),
        },
    )
