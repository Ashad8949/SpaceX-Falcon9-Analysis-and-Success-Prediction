"""Economics — a MODELED estimate, with the assumptions exposed as controls.

Nothing on this page is a SpaceX figure. The warehouse supplies only physical
quantities (launches, reflights); every dollar is computed here from
`assumptions.yml`, so the reader can see the arithmetic and move it.
"""

from __future__ import annotations

import pandas as pd
import plotly.express as px
import queries as Q
import streamlit as st
import theme as T


def render() -> None:
    econ = Q.economics()
    a = Q.assumptions()
    if econ.empty:
        st.info("No economics mart yet. Run `make transform`.")
        return

    T.note(
        "<strong>These are modeled estimates, not SpaceX numbers.</strong> SpaceX does not "
        "publish internal launch costs. The warehouse stores only physical quantities — "
        "launches and reflights. Every dollar below is derived on this page from the "
        "published list price and the analyst assumptions in <code>assumptions.yml</code>, "
        "which you can move with the controls to see how much the conclusion depends on them.",
        caveat=True,
    )

    p = _assumption_controls(a)
    _headline(econ, p)
    _cost_per_kg(econ, p)
    _who_pays()
    _cumulative(econ)


# --------------------------------------------------------------------------- #


def _assumption_controls(a: dict) -> dict:
    price = a.get("list_price_usd", {})
    cap = a.get("payload_capacity_kg", {})
    reuse = a.get("reuse_economics", {})

    with st.expander("Assumptions — move these to test the conclusion", expanded=False):
        c = st.columns(2)
        with c[0]:
            list_price = st.number_input(
                "Falcon 9 list price (USD)",
                min_value=10_000_000,
                max_value=200_000_000,
                value=int(price.get("falcon9_dedicated", 69_750_000)),
                step=250_000,
                help="Published dedicated-launch list price. A price, not a cost.",
            )
            stage_share = st.slider(
                "First stage as a share of vehicle cost (%)",
                30,
                90,
                int(reuse.get("first_stage_cost_share_pct", 60)),
                help="Analyst assumption. The single most load-bearing number on this page.",
            )
            refurb = st.slider(
                "Refurbishment cost, as a share of a new stage (%)",
                0,
                60,
                int(reuse.get("refurbishment_cost_pct", 10)),
                help="What it costs to fly a recovered stage again.",
            )
        with c[1]:
            discount = st.slider(
                "Flight-proven booster discount (%)",
                0,
                40,
                int(price.get("falcon9_reused_discount_pct", 10)),
                help="Public estimate of the price break on a reflown booster.",
            )
            cap_new = st.number_input(
                "LEO capacity, expendable (kg)",
                5_000,
                40_000,
                int(cap.get("leo_expendable", 22_800)),
                step=100,
            )
            cap_reused = st.number_input(
                "LEO capacity, booster recovered (kg)",
                5_000,
                40_000,
                int(cap.get("leo_reused", 17_400)),
                step=100,
                help="Lower — propellant is reserved for the landing burn.",
            )
        st.caption(
            "Defaults come from `assumptions.yml`, which is versioned in the repo. "
            "Changing them here affects this session only."
        )

    return {
        "list_price": list_price,
        "stage_share": stage_share,
        "refurb": refurb,
        "discount": discount,
        "cap_new": cap_new,
        "cap_reused": cap_reused,
    }


def _headline(econ: pd.DataFrame, p: dict) -> None:
    stage_cost = p["list_price"] * p["stage_share"] / 100
    saved_per_reflight = stage_cost * (1 - p["refurb"] / 100)
    cum_reflights = int(econ["cumulative_reflights"].iloc[-1])
    avoided = cum_reflights * saved_per_reflight

    c = st.columns(4, gap="small")
    c[0].metric(
        "Cumulative reflights",
        f"{cum_reflights:,}",
        help="A warehouse fact, not an estimate. Each one is a first stage that "
        "did not have to be built.",
    )
    c[1].metric(
        "Est. first-stage builds avoided",
        f"${avoided / 1e9:.1f} B",
        help="cumulative reflights x modeled first-stage cost, net of refurbishment.",
    )
    c[2].metric(
        "Est. saving per reflight",
        f"${saved_per_reflight / 1e6:.1f} M",
        help="Modeled first-stage cost less modeled refurbishment.",
    )
    c[3].metric(
        "Reflight share, latest quarter",
        f"{econ['reflight_share_pct'].iloc[-1]:.0f}%",
        help="Warehouse fact.",
    )


def _cost_per_kg(econ: pd.DataFrame, p: dict) -> None:
    t = T.tokens()
    new_per_kg = p["list_price"] / p["cap_new"]
    reused_per_kg = p["list_price"] * (1 - p["discount"] / 100) / p["cap_reused"]
    cheaper = reused_per_kg < new_per_kg

    if cheaper:
        title = "Modeled price per kilogram falls as the mix shifts to reflown boosters"
        finding = (
            f"On these assumptions a reflown launch is the cheaper ride: "
            f"<strong>${reused_per_kg:,.0f}/kg</strong> against "
            f"<strong>${new_per_kg:,.0f}/kg</strong> new-build."
        )
    else:
        title = "Reuse did not cut the price per kilogram — it cut the build bill"
        finding = (
            f"<strong>The interesting result on this page.</strong> Recovering the booster "
            f"costs payload: the LEO capacity assumption drops "
            f"{100 * (1 - p['cap_reused'] / p['cap_new']):.0f}% when propellant is reserved "
            f"for the landing burn, while the published discount for a flight-proven booster "
            f"is only {p['discount']}%. Net of both, a reflown launch models at "
            f"<strong>${reused_per_kg:,.0f}/kg</strong> against "
            f"<strong>${new_per_kg:,.0f}/kg</strong> expendable — so on published prices the "
            "customer's $/kg goes slightly <em>up</em>, not down. The saving from reuse shows "
            "up in the metric above it: first stages SpaceX did not have to build. That is a "
            "margin story, not a price story."
        )

    T.section(
        title,
        eyebrow="Estimate",
        body="A blended $/kg to LEO for each quarter: the published price applied to new-build "
        "and flight-proven launches in the proportion actually flown that quarter.",
    )

    d = econ.copy()
    share = d["reflight_share_pct"].fillna(0) / 100
    d["modeled_usd_per_kg"] = (share * reused_per_kg + (1 - share) * new_per_kg).round(0)

    fig = px.line(d, x="quarter", y="modeled_usd_per_kg", markers=True)
    fig.update_traces(
        name="Blended modeled price",
        showlegend=False,
        line={"color": t["categorical"][0], "width": 2},
        marker={"size": 6},
        hovertemplate="$%{y:,.0f}/kg (modeled)<extra></extra>",
    )
    # The blend can only ever sit between the two pure cases; drawing them makes
    # the bounds of the model explicit instead of implied.
    for y, label in ((new_per_kg, "all new-build"), (reused_per_kg, "all reflown")):
        fig.add_hline(
            y=y,
            line={"color": t["ink_muted"], "width": 1, "dash": "dot"},
            annotation_text=f"${y:,.0f}/kg — {label}",
            annotation_position="top left",
            annotation_font={"size": 10, "color": t["ink_muted"]},
        )
    T.style(fig, height=340, y_title="Modeled USD per kg to LEO", legend=False)
    fig.update_yaxes(tickprefix="$")
    T.chart(
        fig,
        d[["quarter", "launches", "reflights", "reflight_share_pct", "modeled_usd_per_kg"]],
        key="ec_cpk",
    )

    T.note(finding, caveat=not cheaper)


def _cumulative(econ: pd.DataFrame) -> None:
    T.section(
        "The physical quantity underneath every dollar on this page",
        eyebrow="Warehouse fact",
        body="Cumulative reflights. This one is measured, not modeled — it is what the "
        "cost estimate is multiplied against.",
    )
    t = T.tokens()
    fig = px.area(econ, x="quarter", y="cumulative_reflights", line_shape="spline")
    fig.update_traces(
        showlegend=False,
        line={"color": t["categorical"][2], "width": 2},
        fillcolor=t["accent_soft"],
        hovertemplate="%{y:,} cumulative reflights<extra></extra>",
    )
    T.style(fig, height=280, y_title="Cumulative reflights", legend=False)
    T.chart(fig, econ, key="ec_cum")


def _who_pays() -> None:
    """The finding that reframes everything above it."""
    mix = Q.customer_mix()
    if mix.empty:
        return

    t = T.tokens()
    latest = mix.iloc[-1]
    first_internal = mix[mix["internal"] > 0]["year"].min()

    T.section(
        "The customer the price applies to is mostly SpaceX",
        eyebrow="Who pays",
        body="Falcon launches per year, split by whether the payload belonged to a paying "
        "customer or to SpaceX itself. Derived from the mission record, not assumed.",
    )

    fig = px.bar(
        # Subset before melting: `launches` already exists as a column and
        # melt refuses to reuse the name.
        mix[["year", "external", "internal"]].melt(
            id_vars="year", var_name="customer", value_name="launches"
        ),
        x="year",
        y="launches",
        color="customer",
        color_discrete_map={"external": t["categorical"][0], "internal": t["categorical"][3]},
        category_orders={"customer": ["external", "internal"]},
    )
    fig.for_each_trace(
        lambda tr: tr.update(
            name={"external": "External customer", "internal": "Starlink (SpaceX's own)"}[tr.name]
        )
    )
    fig.update_traces(hovertemplate="%{y} launches<extra>%{fullData.name}</extra>")
    T.style(fig, height=330, y_title="Launches per year")
    T.chart(
        fig, mix[["year", "launches", "external", "internal", "internal_pct"]], key="ec_customer"
    )

    T.note(
        f"<strong>This changes what the page above is measuring.</strong> Starlink went from "
        f"nothing before {int(first_internal.year)} to <strong>{latest['internal_pct']:.0f}%</strong> "
        "of the manifest. When three-quarters of your flights carry your own satellites, the "
        "price a customer pays per kilogram stops being the number that matters — SpaceX is "
        "largely paying itself. Reuse is not really a pricing lever; it is the thing that makes "
        "flying your own constellation affordable at all. That is why the cost-per-kg curve "
        "above can rise while reuse is still obviously working."
    )
