"""Upcoming — the forward manifest, with predictions logged before the fact."""

from __future__ import annotations

import plotly.express as px
import queries as Q
import streamlit as st
import theme as T


def render() -> None:
    _manifest()
    _slip()


# --------------------------------------------------------------------------- #


def _manifest() -> None:
    df = Q.upcoming()
    T.section(
        "Next up",
        eyebrow="Forward manifest",
        body="Scheduled launches with a landing intended. Each probability was written to "
        "<code>ml.prediction_log</code> before liftoff and is graded automatically "
        "afterwards, so the track record on the Model page cannot be quietly re-fitted.",
    )

    if df.empty:
        st.info("No pending predictions. Run `make predict`.")
        return

    view = df.assign(
        p=df["p_landing_success"].astype(float),
        booster=df["booster_serial"].fillna("TBD"),
    )[
        [
            "scheduled_net",
            "launch_name",
            "pad_name",
            "booster",
            "booster_flight_seq",
            "landing_type",
            "p",
        ]
    ]

    st.dataframe(
        view,
        hide_index=True,
        use_container_width=True,
        column_config={
            "scheduled_net": st.column_config.DatetimeColumn(
                "Scheduled (NET)", format="YYYY-MM-DD HH:mm", width="medium"
            ),
            "launch_name": st.column_config.TextColumn("Launch", width="large"),
            "pad_name": st.column_config.TextColumn("Pad", width="medium"),
            "booster": st.column_config.TextColumn("Booster", width="small"),
            "booster_flight_seq": st.column_config.NumberColumn(
                "Flight #",
                format="%d",
                width="small",
                help="Which flight this is for that first stage.",
            ),
            "landing_type": st.column_config.TextColumn("Recovery", width="small"),
            "p": st.column_config.ProgressColumn(
                "P(landing succeeds)",
                min_value=0.0,
                max_value=1.0,
                format="%.3f",
                help="Calibrated probability from the current model version.",
            ),
        },
    )

    spread = view["p"].max() - view["p"].min()
    if spread < 0.1:
        T.note(
            f"<strong>The predictions barely differ.</strong> Every launch on this list scores "
            f"between {view['p'].min():.3f} and {view['p'].max():.3f}. That is the honest "
            "consequence of a ~2% failure base rate: a calibrated model on this data should "
            "say &ldquo;almost certainly fine&rdquo; every time, and it does. Treat the column "
            "as a well-calibrated constant, not as a ranking.",
            caveat=True,
        )

    st.caption(
        f"Model {df['model_version'].iloc[0]} · NET dates move often; see the slip analysis below."
    )


def _slip() -> None:
    df = Q.schedule_slip()
    T.section(
        "Schedule slip",
        eyebrow="Operational",
        body="How far a launch moves between its first announced NET and the date it actually "
        "flew. Built from weekly snapshots of the manifest, so it can only measure "
        "movement that happened after this pipeline started watching.",
    )

    if df.empty or len(df) < 5:
        st.info(
            f"Only {len(df)} launch(es) have shown NET movement so far. This metric needs "
            "several weeks of scheduled snapshots before it says anything; the weekly "
            "GitHub Actions run accumulates them."
        )
        if not df.empty:
            st.dataframe(df, hide_index=True, use_container_width=True)
        return

    t = T.tokens()
    c = st.columns(3, gap="small")
    c[0].metric("Median slip", f"{df['slip_days'].median():+.0f} d")
    c[1].metric("Launches with movement", f"{len(df):,}")
    c[2].metric("Largest slip", f"{df['slip_days'].abs().max():.0f} d")

    fig = px.histogram(df, x="slip_days", nbins=40)
    fig.update_traces(
        marker_color=t["categorical"][0],
        showlegend=False,
        hovertemplate="%{y} launches slipped %{x} days<extra></extra>",
    )
    T.style(
        fig, height=300, x_title="Slip (days; positive = later)", y_title="Launches", legend=False
    )
    T.chart(fig, df, key="up_slip")
