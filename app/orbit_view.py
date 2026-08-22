"""The 3D destination view: where Falcon's payloads actually go.

What this can and cannot show, stated plainly because the distinction matters:

Launch Library 2 records an orbit **class** per mission — LEO, GTO, SSO — not
orbital elements. There are no perigees, no RAANs, no TLEs anywhere in the
payload. So this is not a satellite tracker and does not pretend to be: nothing
here is a real orbital position, and no marker is a real satellite's location at
a real moment.

Rather than scatter points randomly and let the picture imply precision it does
not have, all three axes carry information that is true at the class level:

  radius     nominal altitude for the orbit class (published figures, compressed
             on a non-linear scale — LEO to lunar is a 700x span and no honest
             linear plot shows both)
  latitude   the typical inclination that class is flown at, which is real:
             sun-synchronous really is near-polar, GTO really is near-equatorial
  longitude  the launch date, so the shell fills like a clock face as the
             animation runs

The one thing a viewer might wrongly infer — that a marker is where a satellite
is — is disclaimed on the figure itself.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
import plotly.graph_objects as go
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


def _classify(row: pd.Series) -> tuple[str, float, float, float]:
    key = row.get("orbit_abbrev")
    if key in ORBITS:
        return ORBITS[key]
    return ESCAPE


def _positions(df: pd.DataFrame) -> pd.DataFrame:
    """Place each launch on its shell. Deterministic, so the view is stable."""
    d = df.copy()
    meta = d.apply(_classify, axis=1, result_type="expand")
    meta.columns = ["shell", "altitude_km", "radius", "inclination"]
    d = pd.concat([d, meta], axis=1)

    span_lo, span_hi = d["launched_at"].min(), d["launched_at"].max()
    span = (span_hi - span_lo).total_seconds() or 1
    frac = (d["launched_at"] - span_lo).dt.total_seconds() / span

    # Longitude encodes date; two and a bit turns so consecutive launches do not
    # stack on top of each other once cadence climbs.
    lon = 2 * np.pi * frac * 2.4
    # Latitude sits inside the class's inclination band. The offset is derived
    # from the launch_id hash rather than a random draw, so a redraw does not
    # move the points around.
    seed = d["launch_id"].map(lambda s: (hash(s) % 1000) / 1000.0)
    lat = np.radians(d["inclination"]) * (2 * seed - 1)

    d["x"] = d["radius"] * np.cos(lat) * np.cos(lon)
    d["y"] = d["radius"] * np.cos(lat) * np.sin(lon)
    d["z"] = d["radius"] * np.sin(lat)
    d["year"] = d["launched_at"].dt.year
    return d


def _earth() -> list[go.Surface]:
    t = T.tokens()
    u, v = np.mgrid[0 : 2 * np.pi : 60j, 0 : np.pi : 30j]
    return [
        go.Surface(
            x=np.cos(u) * np.sin(v),
            y=np.sin(u) * np.sin(v),
            z=np.cos(v),
            colorscale=[[0, t["map_land"]], [1, t["raised"]]],
            showscale=False,
            opacity=0.96,
            hoverinfo="skip",
            lighting={"ambient": 0.85},
            contours={
                "x": {"highlight": False},
                "y": {"highlight": False},
                "z": {"highlight": False},
            },
        )
    ]


def _sites() -> go.Scatter3d | None:
    sites = Q.launch_sites()
    if sites.empty:
        return None
    lat, lon = np.radians(sites["lat"]), np.radians(sites["lon"])
    t = T.tokens()
    return go.Scatter3d(
        x=1.01 * np.cos(lat) * np.cos(lon),
        y=1.01 * np.cos(lat) * np.sin(lon),
        z=1.01 * np.sin(lat),
        mode="markers+text",
        name="Launch site",
        text=sites["pad_name"]
        .str.replace("Space Launch Complex", "SLC")
        .str.replace("Launch Complex", "LC"),
        textposition="top center",
        textfont={"size": 9, "color": t["ink_secondary"]},
        marker={"size": 4, "color": t["ink_secondary"], "symbol": "diamond"},
        hovertemplate="%{text}<br>real coordinates<extra></extra>",
        showlegend=False,
    )


def _hover(d: pd.DataFrame) -> list[str]:
    out = []
    for _, r in d.iterrows():
        cost = (
            f"${r['launch_cost_usd'] / 1e6:,.0f}M list price<br>"
            if pd.notna(r["launch_cost_usd"])
            else ""
        )
        desc = (r["mission_description"] or "")[:150]
        desc = desc + "…" if len(r["mission_description"] or "") > 150 else desc
        out.append(
            f"<b>{r['launch_name']}</b><br>"
            f"<span style='font-size:11px'>{r['launched_at']:%d %b %Y}</span><br><br>"
            f"{r['shell']} &nbsp;·&nbsp; {r['mission_type']}<br>"
            f"{r['customer']}<br>{cost}"
            f"<br><span style='font-size:11px'>{desc}</span><extra></extra>"
        )
    return out


def _figure(d: pd.DataFrame, colour_by: str) -> go.Figure:
    t = T.tokens()
    groups = list(d[colour_by].value_counts().index)
    palette = {g: (t["categorical"][i % len(t["categorical"])]) for i, g in enumerate(groups)}
    if colour_by == "customer":
        palette = {
            "Starlink (internal)": t["categorical"][1],
            "External customer": t["categorical"][0],
        }

    years = sorted(d["year"].unique())
    fig = go.Figure()
    for trace in _earth():
        fig.add_trace(trace)
    site_trace = _sites()
    if site_trace is not None:
        fig.add_trace(site_trace)
    base_traces = len(fig.data)

    # Frame 1 seeds the trace list; the animation swaps the data underneath.
    first = d[d["year"] <= years[0]]
    for g in groups:
        sub = first[first[colour_by] == g]
        fig.add_trace(
            go.Scatter3d(
                x=sub["x"],
                y=sub["y"],
                z=sub["z"],
                mode="markers",
                name=g,
                marker={"size": 3.4, "color": palette[g], "opacity": 0.88},
                hovertemplate=_hover(sub),
                hoverlabel={
                    "bgcolor": t["raised"],
                    "bordercolor": t["border"],
                    "align": "left",
                    "font": {"family": T.FONT_STACK, "size": 12, "color": t["ink"]},
                },
            )
        )

    frames = []
    for yr in years:
        upto = d[d["year"] <= yr]
        frames.append(
            go.Frame(
                name=str(yr),
                traces=list(range(base_traces, base_traces + len(groups))),
                data=[
                    go.Scatter3d(
                        x=upto.loc[upto[colour_by] == g, "x"],
                        y=upto.loc[upto[colour_by] == g, "y"],
                        z=upto.loc[upto[colour_by] == g, "z"],
                        hovertemplate=_hover(upto[upto[colour_by] == g]),
                    )
                    for g in groups
                ],
            )
        )
    fig.frames = frames

    axis = {
        "showbackground": False,
        "showgrid": False,
        "zeroline": False,
        "showticklabels": False,
        "title": "",
        "showspikes": False,
    }
    fig.update_layout(
        height=620,
        margin={"l": 0, "r": 0, "t": 8, "b": 0},
        paper_bgcolor="rgba(0,0,0,0)",
        scene={
            "xaxis": axis,
            "yaxis": axis,
            "zaxis": axis,
            "aspectmode": "cube",
            "camera": {"eye": {"x": 1.55, "y": 1.55, "z": 0.75}},
            "bgcolor": "rgba(0,0,0,0)",
        },
        font={"family": T.FONT_STACK, "color": t["ink_secondary"], "size": 12},
        legend={
            "orientation": "h",
            "yanchor": "bottom",
            "y": 0.98,
            "xanchor": "left",
            "x": 0,
            "font": {"size": 11},
            "title": {"text": ""},
        },
        updatemenus=[
            {
                "type": "buttons",
                "showactive": False,
                "x": 0.02,
                "y": 0.06,
                "xanchor": "left",
                "yanchor": "bottom",
                "bgcolor": t["raised"],
                "bordercolor": t["border"],
                "font": {"size": 12},
                "buttons": [
                    {
                        "label": "▶  Play",
                        "method": "animate",
                        "args": [
                            None,
                            {
                                "frame": {"duration": 420, "redraw": True},
                                "fromcurrent": True,
                                "transition": {"duration": 0},
                            },
                        ],
                    },
                    {
                        "label": "❚❚  Pause",
                        "method": "animate",
                        "args": [
                            [None],
                            {"frame": {"duration": 0, "redraw": False}, "mode": "immediate"},
                        ],
                    },
                ],
            }
        ],
        sliders=[
            {
                "active": 0,
                "x": 0.16,
                "len": 0.8,
                "y": 0.02,
                "pad": {"b": 8},
                "currentvalue": {"prefix": "through ", "font": {"size": 13}},
                "font": {"size": 11},
                "steps": [
                    {
                        "label": str(yr),
                        "method": "animate",
                        "args": [
                            [str(yr)],
                            {"frame": {"duration": 0, "redraw": True}, "mode": "immediate"},
                        ],
                    }
                    for yr in years
                ],
            }
        ],
    )
    return fig


def render_section() -> None:
    df = Q.missions()
    if df.empty:
        st.info("No mission data yet. Run `make transform`.")
        return

    T.section(
        "Almost everything Falcon lifts now goes to one shell, for one customer",
        eyebrow="Destinations",
        body="Every completed Falcon launch, placed on the orbit class it flew to. Press play "
        "to watch two decades accumulate — the low-Earth shell thickens from 2019 as Starlink "
        "begins, and never stops.",
    )

    c1, c2 = st.columns([2, 3], vertical_alignment="bottom")
    with c1:
        colour_by = (
            st.segmented_control(
                "Colour by",
                ["customer", "mission_type", "shell"],
                default="customer",
                key="orbit_colour",
                label_visibility="collapsed",
                width="content",
                format_func=lambda s: {
                    "customer": "By customer",
                    "mission_type": "By mission type",
                    "shell": "By orbit",
                }[s],
            )
            or "customer"
        )

    d = _positions(df)
    if colour_by == "mission_type":
        # A long tail of one-off mission types would exhaust the palette; the
        # rule is to fold rather than generate new hues.
        top = d["mission_type"].value_counts().head(7).index
        d["mission_type"] = d["mission_type"].where(d["mission_type"].isin(top), "Other")

    st.plotly_chart(
        _figure(d, colour_by),
        width="stretch",
        theme=None,
        key=f"orbit3d_{colour_by}",
        config={"displayModeBar": False},
    )

    T.note(
        "<strong>What this is not.</strong> Launch Library 2 records an orbit <em>class</em>, "
        "not orbital elements — there are no perigees or inclinations per mission anywhere in "
        "the data. So no marker is a real satellite position. Radius is the published nominal "
        "altitude for the class on a compressed scale (low-Earth to lunar spans 700×), latitude "
        "sits in the inclination band that class is genuinely flown at, and longitude encodes "
        "the launch date. Launch sites are at their real coordinates.",
        caveat=True,
    )

    shells = (
        d.groupby("shell")
        .agg(launches=("launch_id", "size"), altitude_km=("altitude_km", "first"))
        .sort_values("launches", ascending=False)
        .reset_index()
    )
    with st.expander("Show the numbers"):
        st.dataframe(
            shells,
            hide_index=True,
            width="stretch",
            column_config={
                "shell": st.column_config.TextColumn("Orbit class", width="medium"),
                "launches": st.column_config.NumberColumn("Launches", format="%d"),
                "altitude_km": st.column_config.NumberColumn(
                    "Nominal altitude (km)",
                    format="%.0f",
                    help="Published characteristic of the class, not a measurement.",
                ),
            },
        )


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
