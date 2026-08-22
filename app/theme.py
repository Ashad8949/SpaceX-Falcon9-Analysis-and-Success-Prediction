"""Design system for the Falcon 9 Analytics dashboard.

One place defines colour, type, mark geometry and chart chrome, so every page
looks like it came from the same product. Streamlit chrome is themed in
`.streamlit/config.toml`; this module mirrors the same tokens into the Plotly
layer and adds the components the pages compose from.

Palette provenance
------------------
Colours are the reference data-viz palette, checked with the palette validator
against the two surfaces this app actually renders on (light ``#fcfcfb``, dark
``#0d0d0d``) rather than assumed:

* 8-slot categorical, light and dark  -> all checks PASS
  (worst adjacent CVD dE 9.1 light / 8.4 dark; normal-vision 19.6 / 19.3)
* landing-outcome trio blue/yellow/red, ``--pairs all`` -> PASS in both modes
  (worst CVD dE 19.8 light / 10.2 dark)

Light mode reports a sub-3:1 contrast WARN on the yellow and aqua slots. The
documented relief for that is visible labels or a table view, which is why
``chart()`` always ships a "Show the numbers" table beneath the figure.
"""

from __future__ import annotations

from typing import Any

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

FONT_STACK = "Inter, system-ui, -apple-system, 'Segoe UI', sans-serif"

# --------------------------------------------------------------------------- #
# Tokens
# --------------------------------------------------------------------------- #

_LIGHT = {
    "surface": "#fcfcfb",
    "raised": "#f2f1ed",
    "ink": "#0b0b0b",
    "ink_secondary": "#52514e",
    "ink_muted": "#898781",
    "grid": "#e1e0d9",
    "axis": "#c3c2b7",
    "border": "rgba(11,11,11,0.10)",
    "categorical": [
        "#2a78d6",
        "#eb6834",
        "#1baf7a",
        "#eda100",
        "#e87ba4",
        "#008300",
        "#4a3aa7",
        "#e34948",
    ],
    "sequential": [
        "#cde2fb",
        "#9ec5f4",
        "#6da7ec",
        "#3987e5",
        "#256abf",
        "#104281",
    ],
    "accent": "#2a78d6",
    "accent_soft": "rgba(42,120,214,0.12)",
    # Landmass fill for the geo map. Distinct from `raised` so land separates
    # from ocean; `raised` is only ~1 step off `surface` and reads as flat.
    "map_land": "#eceae3",
    "good": "#0ca30c",
    "warning": "#fab219",
    "critical": "#d03b3b",
    # Landing outcome: blue / yellow / red validated all-pairs; grey is the
    # "nothing was attempted" non-value and is deliberately chroma-free.
    "outcome": {
        "Success (ASDS)": "#2a78d6",
        "Success (RTLS)": "#eda100",
        "Failure": "#d03b3b",
        "No attempt": "#c3c2b7",
    },
}

_DARK = {
    "surface": "#0d0d0d",
    "raised": "#1a1a19",
    "ink": "#ffffff",
    "ink_secondary": "#c3c2b7",
    "ink_muted": "#898781",
    "grid": "#2c2c2a",
    "axis": "#383835",
    "border": "rgba(255,255,255,0.10)",
    "categorical": [
        "#3987e5",
        "#d95926",
        "#199e70",
        "#c98500",
        "#d55181",
        "#008300",
        "#9085e9",
        "#e66767",
    ],
    "sequential": [
        "#104281",
        "#1c5cab",
        "#2a78d6",
        "#3987e5",
        "#5598e7",
        "#86b6ef",
    ],
    "accent": "#3987e5",
    "accent_soft": "rgba(57,135,229,0.16)",
    "map_land": "#262623",
    "good": "#0ca30c",
    "warning": "#fab219",
    "critical": "#d03b3b",
    "outcome": {
        "Success (ASDS)": "#3987e5",
        "Success (RTLS)": "#c98500",
        "Failure": "#d03b3b",
        "No attempt": "#52514e",
    },
}

# Stack/legend order for landing outcome — best outcome first, "no attempt"
# last, so the reader's eye tracks the failure band along the bottom.
OUTCOME_ORDER = ["Success (ASDS)", "Success (RTLS)", "Failure", "No attempt"]


def tokens() -> dict[str, Any]:
    """Design tokens for whichever theme the viewer is actually seeing."""
    theme = getattr(st.context, "theme", None)
    return _DARK if getattr(theme, "type", "dark") != "light" else _LIGHT


# --------------------------------------------------------------------------- #
# Page chrome
# --------------------------------------------------------------------------- #

_CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&family=JetBrains+Mono:wght@400;500&display=swap');

/* Tighter top gutter — the default wastes a third of the first screen. */
.block-container {{ padding-top: 2.4rem; padding-bottom: 4rem; max-width: 1500px; }}

/* Masthead ---------------------------------------------------------------- */
.f9-masthead {{
  display: flex; align-items: baseline; gap: .75rem; flex-wrap: wrap;
  padding-bottom: .9rem; margin-bottom: 1.4rem;
  border-bottom: 1px solid {border};
}}
.f9-masthead h1 {{
  font-size: 1.45rem; font-weight: 600; letter-spacing: -.02em;
  margin: 0; padding: 0; color: {ink};
}}
.f9-masthead .f9-sub {{ color: {ink_muted}; font-size: .85rem; }}
.f9-masthead .f9-spacer {{ flex: 1 1 auto; }}
.f9-pill {{
  font-size: .72rem; font-weight: 500; letter-spacing: .04em; text-transform: uppercase;
  padding: .22rem .55rem; border-radius: 999px;
  border: 1px solid {border}; color: {ink_secondary}; white-space: nowrap;
}}
.f9-pill.f9-live {{ color: {good}; border-color: {good}; }}
.f9-pill.f9-est  {{ color: {warning}; border-color: {warning}; }}

/* Section headers --------------------------------------------------------- */
.f9-section {{ margin: 2.1rem 0 .35rem; }}
.f9-section .f9-eyebrow {{
  font-size: .7rem; font-weight: 600; letter-spacing: .09em; text-transform: uppercase;
  color: {ink_muted};
}}
.f9-section h2 {{
  font-size: 1.05rem; font-weight: 600; letter-spacing: -.01em;
  margin: .15rem 0 0; padding: 0; color: {ink};
}}
.f9-section p {{ font-size: .85rem; color: {ink_secondary}; margin: .3rem 0 0; max-width: 78ch; }}

/* Findings & caveats ------------------------------------------------------ */
.f9-note {{
  border-left: 3px solid {accent}; background: {accent_soft};
  padding: .7rem .9rem; border-radius: 0 .4rem .4rem 0;
  font-size: .85rem; color: {ink_secondary}; margin: .5rem 0 1rem;
}}
.f9-note.f9-caveat {{ border-left-color: {warning}; background: rgba(250,178,25,.10); }}
.f9-note strong {{ color: {ink}; font-weight: 600; }}

/* Metric cards ------------------------------------------------------------ */
div[data-testid="stMetric"] {{
  background: {raised}; border: 1px solid {border};
  border-radius: .6rem; padding: .85rem 1rem;
}}
div[data-testid="stMetricLabel"] p {{
  font-size: .72rem !important; font-weight: 600; letter-spacing: .05em;
  text-transform: uppercase; color: {ink_muted};
}}
div[data-testid="stMetricValue"] {{ font-size: 1.6rem; font-weight: 600; letter-spacing: -.02em; }}

/* Top navigation ---------------------------------------------------------- */
/* Scoped to the nav's widget key so ordinary segmented controls are untouched. */
.st-key-f9_nav {{ margin: -.6rem 0 1.5rem; }}
.st-key-f9_nav [role="radiogroup"] {{ gap: .15rem; }}
.st-key-f9_nav button {{
  border: none !important; background: transparent !important;
  color: {ink_muted} !important; font-weight: 500; letter-spacing: -.01em;
  padding: .4rem .85rem !important; border-radius: .45rem !important;
}}
.st-key-f9_nav button:hover {{ color: {ink} !important; background: {raised} !important; }}
.st-key-f9_nav button[aria-checked="true"], .st-key-f9_nav button[kind="segmented_controlActive"] {{
  color: {ink} !important; background: {raised} !important;
  box-shadow: inset 0 0 0 1px {border};
}}

/* Dataframes: monospace figures line up down a column. */
div[data-testid="stDataFrame"] {{ font-variant-numeric: tabular-nums; }}
</style>
"""


def apply_page_chrome() -> None:
    """Inject the stylesheet. Safe to call on every rerun."""
    st.markdown(
        _CSS.format(**{k: v for k, v in tokens().items() if isinstance(v, str)}),
        unsafe_allow_html=True,
    )


def masthead(subtitle: str, pills: list[tuple[str, str]] | None = None) -> None:
    """Product title bar. `pills` are (label, kind) where kind is ''|'live'|'est'."""
    chips = "".join(
        f'<span class="f9-pill f9-{kind}">{label}</span>'
        if kind
        else f'<span class="f9-pill">{label}</span>'
        for label, kind in (pills or [])
    )
    st.markdown(
        f'<div class="f9-masthead"><h1>Falcon 9 Analytics</h1>'
        f'<span class="f9-sub">{subtitle}</span>'
        f'<span class="f9-spacer"></span>{chips}</div>',
        unsafe_allow_html=True,
    )


def section(title: str, eyebrow: str = "", body: str = "") -> None:
    """A titled block. The title states the finding; the body gives the how."""
    parts = ['<div class="f9-section">']
    if eyebrow:
        parts.append(f'<div class="f9-eyebrow">{eyebrow}</div>')
    parts.append(f"<h2>{title}</h2>")
    if body:
        parts.append(f"<p>{body}</p>")
    parts.append("</div>")
    st.markdown("".join(parts), unsafe_allow_html=True)


def note(text: str, caveat: bool = False) -> None:
    """A callout. Takes inline HTML; dollar signs are literal, not maths.

    Streamlit's markdown treats a matched pair of `$` as LaTeX and silently eats
    everything between them, which is a real hazard on a page full of prices.
    """
    st.markdown(
        f'<div class="f9-note{" f9-caveat" if caveat else ""}">{text.replace("$", "&#36;")}</div>',
        unsafe_allow_html=True,
    )


# --------------------------------------------------------------------------- #
# Chart layer
# --------------------------------------------------------------------------- #


def style(
    fig: go.Figure,
    *,
    height: int = 340,
    legend: bool = True,
    y_title: str = "",
    x_title: str = "",
    percent: bool = False,
) -> go.Figure:
    """Apply chart chrome: recessive grid, thin marks, readable hover.

    Marks follow the house spec — 2px lines, 8px markers, a 2px surface gap
    between adjacent fills, 4px rounded bar ends.
    """
    t = tokens()
    fig.update_layout(
        template=None,
        height=height,
        margin={"l": 8, "r": 8, "t": 8, "b": 8},
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        font={"family": FONT_STACK, "size": 12, "color": t["ink_secondary"]},
        colorway=t["categorical"],
        showlegend=legend,
        legend={
            "orientation": "h",
            "yanchor": "bottom",
            "y": 1.02,
            "xanchor": "left",
            "x": 0,
            "title": {"text": ""},
            "font": {"size": 11, "color": t["ink_secondary"]},
        },
        hoverlabel={
            "bgcolor": t["raised"],
            "bordercolor": t["border"],
            "font": {"family": FONT_STACK, "size": 12, "color": t["ink"]},
        },
        bargap=0.28,
        barcornerradius=4,
    )
    axis = {
        "showgrid": True,
        "gridcolor": t["grid"],
        "gridwidth": 1,
        "zeroline": False,
        "linecolor": t["axis"],
        "tickfont": {"size": 11, "color": t["ink_muted"]},
        "title": {"font": {"size": 11, "color": t["ink_muted"]}},
        "automargin": True,
    }
    fig.update_yaxes(**axis, title_text=y_title, ticksuffix="%" if percent else None)
    fig.update_xaxes(**{**axis, "showgrid": False, "showline": True}, title_text=x_title)

    for tr in fig.data:
        kind = tr.type
        if kind == "scatter":
            tr.update(line={"width": 2}, marker={"size": 8})
            if tr.mode and "lines" in tr.mode:
                tr.update(hovertemplate=None)
        elif kind == "bar":
            tr.update(marker_line={"width": 2, "color": t["surface"]})

    # Crosshair for continuous series, per-mark for discrete ones.
    if any(tr.type == "scatter" for tr in fig.data):
        fig.update_layout(
            hovermode="x unified",
            xaxis={
                "showspikes": True,
                "spikemode": "across",
                "spikethickness": 1,
                "spikedash": "dot",
                "spikecolor": t["axis"],
            },
        )
    return fig


def chart(
    fig: go.Figure,
    data: pd.DataFrame | None = None,
    key: str | None = None,
    table_label: str = "Show the numbers",
) -> None:
    """Render a figure plus its table view.

    The table is not decoration: it is the documented relief for the light
    theme's sub-3:1 chart colours, so it ships with every figure.
    """
    st.plotly_chart(fig, width="stretch", key=key, config={"displayModeBar": False})
    if data is not None and not data.empty:
        with st.expander(table_label):
            st.dataframe(data, width="stretch", hide_index=True)
