"""Overview — how the programme got from experimental to routine."""

from __future__ import annotations

import pandas as pd
import plotly.express as px
import queries as Q
import sites_map
import streamlit as st
import theme as T
from filters import empty_guard, launch_filters


def render() -> None:
    df = Q.launches()
    if df.empty:
        st.info("The warehouse is empty. Run `make all` to populate it.")
        return

    scoped, scope = launch_filters(df, key="ov")
    if empty_guard(scoped):
        return

    _kpis(scoped)
    _outcome_by_year(scoped, scope)
    _cadence(scoped, scope)
    # The map is unfiltered on purpose: a site's record is a property of the
    # site, not of whatever year range happens to be selected above.
    sites_map.render_section()
    _pads(scope)


# --------------------------------------------------------------------------- #


def _kpis(df: pd.DataFrame) -> None:
    monthly = df.set_index("launched_at").resample("MS").size().rename("launches").reset_index()
    attempts = df[df["landing_attempted"].fillna(False)]
    recent = df[df["launched_at"] >= df["launched_at"].max() - pd.Timedelta(days=365)]
    recent_attempts = recent[recent["landing_attempted"].fillna(False)]

    success_rate = (
        100 * attempts["landing_success"].fillna(False).mean() if len(attempts) else float("nan")
    )
    recent_rate = (
        100 * recent_attempts["landing_success"].fillna(False).mean()
        if len(recent_attempts)
        else float("nan")
    )
    turnaround = df.loc[df["booster_flight_seq"] > 1, "calc_turnaround_days"].dropna()
    recent_turn = recent.loc[recent["booster_flight_seq"] > 1, "calc_turnaround_days"].dropna()
    reflight_share = 100 * (df["booster_flight_seq"] > 1).mean()

    c = st.columns(5, gap="small")
    c[0].metric(
        "Launches",
        f"{len(df):,}",
        chart_data=monthly["launches"].tail(48).tolist(),
        chart_type="area",
        help="Completed launches in the selected scope.",
    )
    c[1].metric(
        "Landing success",
        f"{success_rate:.1f}%",
        delta=None if pd.isna(recent_rate) else f"{recent_rate - success_rate:+.1f} pts last 12mo",
        help=f"{int(attempts['landing_success'].fillna(False).sum()):,} recoveries "
        f"from {len(attempts):,} attempts.",
    )
    c[2].metric(
        "Landing failures",
        f"{int((~attempts['landing_success'].fillna(True)).sum()):,}",
        help="Attempts that did not recover the stage. This is the class the model has to "
        "predict, and it is rare — see the Model page.",
    )
    c[3].metric(
        "Median turnaround",
        f"{turnaround.median():.0f} d" if len(turnaround) else "—",
        delta=None
        if not len(recent_turn)
        else f"{recent_turn.median() - turnaround.median():+.0f} d last 12mo",
        delta_color="inverse",
        help="Days between a booster's consecutive flights. Lower is better.",
    )
    c[4].metric(
        "Flown on a used booster",
        f"{reflight_share:.0f}%",
        help="Share of launches in scope whose first stage had flown before.",
    )


def _outcome_by_year(df: pd.DataFrame, scope: str) -> None:
    T.section(
        "Recovering the booster stopped being the risky part",
        eyebrow="Landing outcomes",
        body="Every completed launch, stacked by what happened to the first stage. "
        "The failure band is what the prediction model exists to find — and it "
        "has all but vanished from the recent record.",
    )
    t = T.tokens()
    g = (
        df.assign(year=df["launched_at"].dt.year)
        .groupby(["year", "landing_outcome"], as_index=False)
        .size()
        .rename(columns={"size": "launches"})
    )
    fig = px.bar(
        g,
        x="year",
        y="launches",
        color="landing_outcome",
        color_discrete_map=t["outcome"],
        category_orders={"landing_outcome": T.OUTCOME_ORDER},
    )
    fig.update_traces(hovertemplate="%{y} launches<extra>%{fullData.name}</extra>")
    T.style(fig, height=360, y_title="Launches", x_title="")
    T.chart(
        fig,
        g.pivot(index="year", columns="landing_outcome", values="launches")
        .fillna(0)
        .astype(int)
        .reset_index(),
        key=f"ov_outcome_{scope}",
    )


def _cadence(df: pd.DataFrame, scope: str) -> None:
    T.section(
        "Cadence is the headline number, and it is still climbing",
        eyebrow="Launch rate",
        body="Monthly launches, with a 12-month rolling average so the seasonal "
        "noise does not read as a trend.",
    )
    t = T.tokens()
    m = df.set_index("launched_at").resample("MS").size().rename("launches").reset_index()
    m["rolling_12mo"] = m["launches"].rolling(12, min_periods=3).mean().round(1)

    fig = px.bar(m, x="launched_at", y="launches")
    fig.update_traces(
        name="Launches in month",
        showlegend=True,
        marker_color=t["categorical"][0],
        hovertemplate="%{y} launches<extra></extra>",
    )
    fig.add_scatter(
        x=m["launched_at"],
        y=m["rolling_12mo"],
        mode="lines",
        name="12-month average",
        line={"color": t["categorical"][1], "width": 2},
        hovertemplate="%{y:.1f}/mo<extra></extra>",
    )
    T.style(fig, height=320, y_title="Launches per month")
    T.chart(fig, m.rename(columns={"launched_at": "month"}), key=f"ov_cadence_{scope}")


def _pads(scope: str) -> None:
    pads = Q.pads()
    if pads.empty:
        return
    T.section(
        "Vandenberg was added when the Florida pads ran out of slots",
        eyebrow="Infrastructure",
        body="The same four sites over time. Pad throughput, not vehicle supply, is the "
        "binding constraint on cadence — each new step up in launch rate follows a pad "
        "coming online or returning to service.",
    )
    g = pads.groupby(["year", "pad_name"], as_index=False)["launches"].sum()
    fig = px.area(g, x="year", y="launches", color="pad_name", line_shape="spline")
    fig.update_traces(
        line={"width": 2}, hovertemplate="%{y} launches<extra>%{fullData.name}</extra>"
    )
    T.style(fig, height=300, y_title="Launches per year")
    T.chart(fig, g, key=f"ov_pads_{scope}")
