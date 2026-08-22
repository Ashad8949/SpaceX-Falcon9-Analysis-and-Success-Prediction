"""Falcon 9 Analytics — dashboard entry point.

Run from the repo root:  streamlit run app/streamlit_app.py

Structure: this module owns page config, the masthead and navigation only.
Each page is its own module with a `render()`; the design system lives in
`theme.py` and every SQL read in `queries.py`.
"""

from __future__ import annotations

import contextlib
import sys
from pathlib import Path

import streamlit as st

ROOT = Path(__file__).resolve().parents[1]
for p in (str(ROOT), str(ROOT / "app")):
    if p not in sys.path:
        sys.path.insert(0, p)

st.set_page_config(
    page_title="Falcon 9 Analytics",
    page_icon="🛰️",
    layout="wide",
    initial_sidebar_state="collapsed",
)

import page_economics  # noqa: E402
import page_missions  # noqa: E402
import page_model  # noqa: E402
import page_overview  # noqa: E402
import page_reusability  # noqa: E402
import page_upcoming  # noqa: E402
import queries as Q  # noqa: E402
import theme as T  # noqa: E402
from sqlalchemy.engine import make_url  # noqa: E402
from sqlalchemy.exc import SQLAlchemyError  # noqa: E402


def _status() -> tuple[str, list[tuple[str, str]]]:
    """Masthead subtitle plus status pills, driven by real warehouse state."""
    subtitle = "Booster reusability economics, refreshed weekly"
    try:
        fresh = Q.freshness()
    except Exception:  # noqa: BLE001 — a dead warehouse should not blank the app
        return subtitle, [("warehouse unreachable", "est")]

    import pandas as pd

    pills: list[tuple[str, str]] = []
    ingested, last = fresh.get("last_ingest"), fresh.get("last_launch")
    if pd.notna(ingested):
        age = (pd.Timestamp.now(tz="UTC") - pd.Timestamp(ingested)).days
        # The pipeline runs weekly; anything older than ~9 days means a miss.
        pills.append((f"refreshed {age}d ago", "live" if age <= 9 else "est"))
    if pd.notna(last):
        pills.append((f"launches through {pd.Timestamp(last).date()}", ""))
    pills.append(("source: Launch Library 2", ""))
    return subtitle, pills


def _warehouse_down(exc: Exception) -> None:
    """Explain an unreachable warehouse instead of dumping a stack trace.

    This app is public. A visitor who cannot reach the database should get a
    sentence telling them what is wrong, not sixty frames of SQLAlchemy — and
    the most common cause by far is a deployment with no DATABASE_URL set,
    which falls back to the localhost default and dials a port that is not
    there.
    """
    host = "localhost"
    # Never raise inside the failure handler.
    with contextlib.suppress(Exception):
        host = make_url(Q.engine.url.render_as_string(hide_password=True)).host or host

    T.section(
        "The dashboard cannot reach its warehouse",
        eyebrow="Connection failed",
        body=f"Every page reads from Postgres, so nothing can render until the connection "
        f"works. The app is currently pointed at <code>{host}</code>.",
    )
    if host in ("localhost", "127.0.0.1"):
        T.note(
            "<strong>DATABASE_URL is not set.</strong> That is the default in "
            "<code>src/config.py</code>, so the app is dialling its own container. Set "
            "<code>DATABASE_URL</code> in the host's environment to the warehouse connection "
            "string and redeploy.",
            caveat=True,
        )
    else:
        T.note(
            "The connection string is set but the server refused it. Check that the database "
            "is awake — free managed Postgres suspends when idle — and that the host allows "
            "connections from this service.",
            caveat=True,
        )
    with st.expander("Technical detail"):
        st.code(f"{type(exc).__name__}: {exc}", language="text")


# Navigation is declared to Streamlit for routing and deep links, but drawn by
# hand below: the built-in top nav collapses every item into a "N more" menu
# when its overflow measurement misfires, which is not a thing to ship.
PAGES = [
    st.Page(page_overview.render, title="Overview", icon=":material/rocket_launch:", default=True),
    st.Page(
        page_reusability.render,
        title="Reusability",
        icon=":material/autorenew:",
        url_path="reusability",
    ),
    st.Page(
        page_economics.render, title="Economics", icon=":material/payments:", url_path="economics"
    ),
    st.Page(
        page_missions.render,
        title="Missions",
        icon=":material/satellite_alt:",
        url_path="missions",
    ),
    st.Page(page_model.render, title="Model", icon=":material/model_training:", url_path="model"),
    st.Page(
        page_upcoming.render,
        title="Upcoming",
        icon=":material/event_upcoming:",
        url_path="upcoming",
    ),
]

current = st.navigation(PAGES, position="hidden")

T.apply_page_chrome()
subtitle, pills = _status()
T.masthead(subtitle, pills)

choice = st.segmented_control(
    "Section",
    [p.title for p in PAGES],
    default=current.title,
    key="f9_nav",
    label_visibility="collapsed",
    width="content",
)
if choice and choice != current.title:
    st.switch_page(next(p for p in PAGES if p.title == choice))

try:
    current.run()
except SQLAlchemyError as exc:
    # Only database failures are handled here. A genuine bug in a page should
    # still surface as an exception rather than be disguised as an outage.
    _warehouse_down(exc)
