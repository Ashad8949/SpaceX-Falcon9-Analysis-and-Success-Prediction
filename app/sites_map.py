"""The launch-site map.

Design notes, because two of them are forced by the data rather than taste:

* **Scattergeo, not Mapbox.** Plotly's geo traces draw from built-in geometry,
  so the map needs no tile server, no API token and no outbound request. A
  Mapbox basemap would render locally and then silently fail behind a strict
  CSP or on a cold host.
* **A region selector, not clever label offsets.** SLC-40 and LC-39A sit 5.5 km
  apart; at world scale they are one dot and no amount of annotation nudging
  makes them two. Zooming is the honest fix, so the world view labels the pair
  as a cluster and the Florida view separates them.
* **Marker area encodes launches** (radius by square root, so 344 does not
  produce a mark 69x the area of 5). Colour stays constant — with four sites,
  identity comes from direct labels, and hue is left free to mean something.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import queries as Q
import streamlit as st
import theme as T

# name -> (lat range, lon range, coastline resolution)
REGIONS: dict[str, tuple[list[float], list[float], int]] = {
    "World": ([-58, 78], [-170, 190], 110),
    "Florida": ([28.2, 29.0], [-81.2, -80.1], 50),
    "California": ([34.0, 35.3], [-121.4, -119.8], 50),
    "Kwajalein": ([7.5, 10.5], [166.3, 169.3], 50),
}

# Short labels for the map face; the full pad name lives in the hover and table.
SHORT = {
    "Space Launch Complex 40": "SLC-40",
    "Launch Complex 39A": "LC-39A",
    "Space Launch Complex 4E": "SLC-4E",
    "Omelek Island": "Omelek",
}


def _marker_sizes(launches: pd.Series, lo: float = 14, hi: float = 46) -> np.ndarray:
    """Radius by sqrt of count, so visual area tracks the number of launches."""
    r = np.sqrt(launches.astype(float))
    span = r.max() - r.min()
    if span == 0:
        return np.full(len(r), (lo + hi) / 2)
    return lo + (hi - lo) * (r - r.min()) / span


def _hover(row: pd.Series, upcoming: int) -> str:
    rate = "—" if pd.isna(row["recovery_rate_pct"]) else f"{row['recovery_rate_pct']:.0f}%"
    nxt = f"<br>{upcoming} scheduled ahead" if upcoming else ""
    return (
        f"<b>{row['pad_name']}</b><br>"
        f"<span style='font-size:11px'>{row['pad_location']}</span><br><br>"
        f"{row['launches']:,} launches &nbsp;·&nbsp; {row['status']}<br>"
        f"{row['first_launch']:%b %Y} – {row['last_launch']:%b %Y}<br>"
        f"{row['recoveries']:,} of {row['attempts']:,} recovered ({rate})<br>"
        f"{row['boosters']} boosters &nbsp;·&nbsp; {row['vehicles']} vehicle types"
        f"{nxt}<extra></extra>"
    )


def _figure(
    sites: pd.DataFrame, region: str, upcoming: dict[str, int], selected: str | None
) -> go.Figure:
    t = T.tokens()
    lat_rng, lon_rng, res = REGIONS[region]
    world = region == "World"

    d = sites.copy()
    d["short"] = d["pad_name"].map(SHORT).fillna(d["pad_name"])
    d["size"] = _marker_sizes(d["launches"])

    # In the world view the two Florida pads collapse into one dot, so label
    # them once as a cluster instead of stacking two labels on one point.
    if world:
        fl = d["pad_location"].str.contains("FL, USA", na=False)
        if fl.sum() > 1:
            d.loc[fl, "short"] = ""
            d.loc[fl.idxmax(), "short"] = f"Florida ({int(d.loc[fl, 'launches'].sum()):,})"

    ring = t["surface"]
    colors, widths = [], []
    for name in d["pad_name"]:
        hit = selected == name
        colors.append(t["categorical"][3] if hit else t["categorical"][0])
        widths.append(3 if hit else 2)

    fig = go.Figure(
        go.Scattergeo(
            lat=d["lat"],
            lon=d["lon"],
            mode="markers+text",
            text=d["short"],
            textposition="middle right",
            textfont={"size": 12, "color": t["ink"], "family": T.FONT_STACK},
            marker={
                "size": d["size"],
                "color": colors,
                "opacity": 0.9,
                "line": {"width": widths, "color": ring},
            },
            customdata=d[["pad_name"]].to_numpy(),
            hovertemplate=[_hover(r, upcoming.get(r["pad_name"], 0)) for _, r in d.iterrows()],
            hoverlabel={
                "bgcolor": t["raised"],
                "bordercolor": t["border"],
                "align": "left",
                "font": {"family": T.FONT_STACK, "size": 12, "color": t["ink"]},
            },
        )
    )
    fig.update_geos(
        resolution=res,
        projection_type="natural earth" if world else "mercator",
        lataxis_range=lat_rng,
        lonaxis_range=lon_rng,
        showland=True,
        landcolor=t["map_land"],
        showocean=True,
        oceancolor=t["surface"],
        showcountries=True,
        countrycolor=t["grid"],
        countrywidth=0.6,
        showcoastlines=True,
        coastlinecolor=t["axis"],
        coastlinewidth=0.8,
        showlakes=world,
        lakecolor=t["surface"],
        subunitcolor=t["grid"],
        showframe=False,
        bgcolor="rgba(0,0,0,0)",
    )
    fig.update_layout(
        height=470 if world else 420,
        margin={"l": 0, "r": 0, "t": 0, "b": 0},
        paper_bgcolor="rgba(0,0,0,0)",
        font={"family": T.FONT_STACK, "color": t["ink_secondary"]},
        showlegend=False,
    )
    return fig


def _detail(row: pd.Series, upcoming: int) -> None:
    """The popup, rendered as a panel: a tooltip cannot hold this much."""
    t = T.tokens()
    st.markdown(
        f'<div class="f9-section" style="margin-top:1.2rem">'
        f'<div class="f9-eyebrow">{row["status"]} site</div>'
        f"<h2>{row['pad_name']}</h2><p>{row['pad_location']}</p></div>",
        unsafe_allow_html=True,
    )
    rate = "—" if pd.isna(row["recovery_rate_pct"]) else f"{row['recovery_rate_pct']:.0f}%"
    c = st.columns(5, gap="small")
    c[0].metric("Launches", f"{int(row['launches']):,}")
    c[1].metric(
        "Recovery rate",
        rate,
        help=f"{int(row['recoveries']):,} recovered from {int(row['attempts']):,} attempts.",
    )
    c[2].metric("Boosters flown", f"{int(row['boosters']):,}")
    c[3].metric("Reflights", f"{int(row['reflights']):,}")
    c[4].metric("Scheduled ahead", f"{upcoming:,}" if upcoming else "—")

    hist = Q.pads()
    hist = hist[hist["pad_name"] == row["pad_name"]]
    if not hist.empty:
        g = hist.groupby("year", as_index=False)["launches"].sum()
        fig = go.Figure(
            go.Bar(
                x=g["year"],
                y=g["launches"],
                marker_color=t["categorical"][0],
                hovertemplate="%{y} launches in %{x|%Y}<extra></extra>",
            )
        )
        T.style(fig, height=210, y_title="Launches per year", legend=False)
        st.plotly_chart(
            fig,
            width="stretch",
            config={"displayModeBar": False},
            key=f"site_hist_{row['pad_name']}",
        )
    st.caption(
        f"Active {row['first_launch']:%B %Y} – {row['last_launch']:%B %Y} · "
        f"{int(row['vehicles'])} vehicle configuration(s) flown from this pad."
    )


def render_section() -> None:
    sites = Q.launch_sites()
    if sites.empty:
        return

    T.section(
        "Three pads carry the manifest — and a Pacific atoll started it",
        eyebrow="Launch sites",
        body="Every Falcon launch has flown from one of four sites. Marker area is the "
        "number of launches; hover any marker for its record. Switch region to "
        "separate the two Florida pads, which sit 5.5 km apart and overlap at world scale.",
    )

    up = Q.site_upcoming()
    upcoming = dict(zip(up["pad_name"], up["upcoming"], strict=False)) if not up.empty else {}
    names = sites["pad_name"].tolist()

    region = (
        st.segmented_control(
            "Region",
            list(REGIONS),
            default="World",
            key="sites_region",
            label_visibility="collapsed",
            width="content",
        )
        or "World"
    )

    selected = st.session_state.get("sites_selected") or names[0]
    st.plotly_chart(
        _figure(sites, region, upcoming, selected),
        width="stretch",
        key=f"sites_map_{region}",
        theme=None,
        config={"displayModeBar": False, "scrollZoom": False},
    )

    st.caption(
        "Omelek Island is where Falcon 1 flew from 2006–2009: five launches, no successful "
        "recovery, and the site was abandoned once the programme moved to the US mainland."
    )

    # Selection is an explicit control rather than a click handler on the map.
    # Plotly's geo traces do not reliably emit point-selection events, and a
    # marker small enough to be honest about scale is a poor click target
    # anyway; with four sites a set of pills is both surer and faster.
    picked = st.pills(
        "Site detail",
        names,
        default=selected,
        key="sites_pick",
        format_func=lambda n: SHORT.get(n, n),
    )
    if picked and picked != st.session_state.get("sites_selected"):
        st.session_state["sites_selected"] = picked
        st.rerun()

    row = sites[sites["pad_name"] == (picked or selected)].iloc[0]
    _detail(row, upcoming.get(row["pad_name"], 0))

    with st.expander("Compare all sites"):
        table = sites[
            [
                "pad_name",
                "pad_location",
                "status",
                "launches",
                "attempts",
                "recoveries",
                "recovery_rate_pct",
                "boosters",
                "first_launch",
                "last_launch",
            ]
        ]
        st.dataframe(
            table,
            hide_index=True,
            width="stretch",
            column_config={
                "pad_name": st.column_config.TextColumn("Pad", width="medium"),
                "pad_location": st.column_config.TextColumn("Location", width="large"),
                "status": st.column_config.TextColumn("Status", width="small"),
                "launches": st.column_config.NumberColumn("Launches", format="%d"),
                "attempts": st.column_config.NumberColumn("Attempts", format="%d"),
                "recoveries": st.column_config.NumberColumn("Recovered", format="%d"),
                "recovery_rate_pct": st.column_config.NumberColumn("Recovery %", format="%.1f%%"),
                "boosters": st.column_config.NumberColumn("Boosters", format="%d"),
                "first_launch": st.column_config.DateColumn("First", format="YYYY-MM-DD"),
                "last_launch": st.column_config.DateColumn("Last", format="YYYY-MM-DD"),
            },
        )
