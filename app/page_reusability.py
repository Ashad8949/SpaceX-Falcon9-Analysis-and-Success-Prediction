"""Reusability — how hard each booster works, and how fast it comes back."""

from __future__ import annotations

import pandas as pd
import plotly.express as px
import queries as Q
import streamlit as st
import theme as T
from filters import empty_guard, launch_filters


def render() -> None:
    df = Q.launches()
    if df.empty:
        st.info("The warehouse is empty. Run `make all` to populate it.")
        return

    scoped, scope = launch_filters(df, key="re")
    if empty_guard(scoped):
        return

    _kpis(scoped)
    _turnaround(scoped, scope)
    _reflight_share(scoped, scope)
    _fleet(scope)


# --------------------------------------------------------------------------- #


def _kpis(df: pd.DataFrame) -> None:
    reflights = df[df["booster_flight_seq"] > 1]
    turn = reflights["calc_turnaround_days"].dropna()
    fleet = Q.boosters()
    unresolved = Q.unresolved_booster_flights()

    monthly_median = (
        reflights.set_index("launched_at")["calc_turnaround_days"].resample("MS").median().dropna()
    )

    c = st.columns(5, gap="small")
    c[0].metric(
        "Reflights",
        f"{len(reflights):,}",
        help="Launches flown on a first stage that had flown before.",
    )
    c[1].metric(
        "Median turnaround",
        f"{turn.median():.0f} d" if len(turn) else "—",
        chart_data=monthly_median.tail(36).tolist(),
        chart_type="line",
        help="Median days between a booster's consecutive flights.",
    )
    c[2].metric(
        "Fastest turnaround",
        f"{turn.min():.0f} d" if len(turn) else "—",
        help="Shortest gap between two flights of the same booster.",
    )
    c[3].metric(
        "Most flights, one booster",
        f"{int(fleet['total_flights'].max())}" if not fleet.empty else "—",
        help=f"Leader: {fleet['booster_serial'].iloc[0]}" if not fleet.empty else None,
    )
    c[4].metric(
        "Active boosters",
        f"{int((fleet['status'] == 'active').sum())}" if not fleet.empty else "—",
        help="Serials with a flight still ahead of them in the manifest.",
    )

    if unresolved:
        T.note(
            f"<strong>Known gap:</strong> {unresolved:,} flights arrive from the API with no "
            "resolvable booster serial. They count toward cadence but are excluded from every "
            "per-booster view below, so the fleet numbers are a floor, not a total.",
            caveat=True,
        )


def _turnaround(df: pd.DataFrame, scope: str) -> None:
    T.section(
        "Turnaround compressed from months to weeks",
        eyebrow="Refurbishment",
        body="Median days between a booster's consecutive flights, by month. The median "
        "rather than the mean, because a single long-stored booster drags an average "
        "around and says nothing about the process.",
    )
    t = T.tokens()
    reflights = df[(df["booster_flight_seq"] > 1) & df["calc_turnaround_days"].notna()]
    if reflights.empty:
        st.info("No reflights in this scope.")
        return

    m = (
        reflights.set_index("launched_at")["calc_turnaround_days"]
        .resample("MS")
        .median()
        .dropna()
        .rename("median_turnaround_days")
        .reset_index()
    )
    fig = px.line(m, x="launched_at", y="median_turnaround_days", markers=True)
    fig.update_traces(
        name="Median turnaround",
        showlegend=False,
        line={"color": t["categorical"][0], "width": 2},
        marker={"size": 6},
        hovertemplate="%{y:.0f} days<extra></extra>",
    )
    T.style(fig, height=320, y_title="Days between flights", legend=False)
    T.chart(fig, m.rename(columns={"launched_at": "month"}), key=f"re_turn_{scope}")


def _reflight_share(df: pd.DataFrame, scope: str) -> None:
    T.section(
        "New first stages became the exception",
        eyebrow="Fleet composition",
        body="Share of each quarter's launches flown on a previously-flown booster.",
    )
    t = T.tokens()
    q = (
        df.assign(quarter=df["launched_at"].dt.to_period("Q").dt.to_timestamp())
        .groupby("quarter")
        .agg(
            launches=("launch_id", "size"),
            reflights=("booster_flight_seq", lambda s: int((s > 1).sum())),
        )
        .reset_index()
    )
    q["reflight_share_pct"] = (100 * q["reflights"] / q["launches"]).round(1)

    fig = px.area(q, x="quarter", y="reflight_share_pct", line_shape="spline")
    fig.update_traces(
        line={"color": t["categorical"][0], "width": 2},
        fillcolor=t["accent_soft"],
        showlegend=False,
        hovertemplate="%{y:.0f}% reflown<extra></extra>",
    )
    fig.update_yaxes(range=[0, 100])
    T.style(fig, height=280, y_title="Reflight share", percent=True, legend=False)
    T.chart(fig, q, key=f"re_share_{scope}")


def _fleet(scope: str) -> None:
    fleet = Q.boosters()
    if fleet.empty:
        return
    T.section(
        "A handful of boosters do most of the flying",
        eyebrow="Fleet leaderboard",
        body="Flights per booster serial, top 20. Colour marks whether the serial is "
        "still in rotation.",
    )
    t = T.tokens()
    top = fleet.head(20).sort_values("total_flights")
    fig = px.bar(
        top,
        x="total_flights",
        y="booster_serial",
        orientation="h",
        color="status",
        color_discrete_map={"active": t["categorical"][0], "inactive": t["ink_muted"]},
        # Without an explicit category order, colouring by status splits the
        # bars into two blocks and the ranking stops being a ranking.
        category_orders={
            "status": ["active", "inactive"],
            "booster_serial": top["booster_serial"].tolist(),
        },
        text="total_flights",
    )
    fig.update_traces(
        textposition="outside",
        textfont={"size": 11, "color": t["ink_secondary"]},
        cliponaxis=False,
        hovertemplate="%{y}: %{x} flights<extra>%{fullData.name}</extra>",
    )
    T.style(fig, height=520, x_title="Flights", y_title="")
    fig.update_xaxes(showgrid=True, gridcolor=t["grid"])
    fig.update_yaxes(showgrid=False)
    T.chart(
        fig,
        fleet[
            ["booster_serial", "total_flights", "successful_landings", "block_version", "status"]
        ],
        key=f"re_fleet_{scope}",
        table_label="Show the full fleet roster",
    )
