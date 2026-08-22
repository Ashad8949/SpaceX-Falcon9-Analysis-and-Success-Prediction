"""The WebGL destination scene: data preparation and embedding.

The rendering lives in `assets/orbit3d.html` and runs on Three.js. This module
builds the payload it needs and hands it over; nothing here draws.

Honesty carries over from the flat version and is, if anything, more important
here — a beautiful render invites more trust than a scatter plot does. LL2
records an orbit **class**, never orbital elements. So:

* Shell radii are published nominal altitudes for the class, on a compressed
  scale, because low-Earth to lunar spans roughly 700x.
* Inclinations are the real characteristic inclination of each class —
  sun-synchronous genuinely is near-polar, geostationary transfer genuinely is
  near-equatorial.
* A payload's position **along** its ring comes from its launch date, and it
  then travels at a Kepler-scaled rate, so inner shells move faster. The motion
  is physically shaped but it is not that satellite's real position.
* Launch sites are at their true coordinates, and booster outcomes — recovered,
  lost, expended — are the real recorded outcome for that flight.

The scene states this on screen rather than leaving it in this docstring.
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd
import queries as Q
import streamlit as st
import streamlit.components.v1 as components

ASSETS = Path(__file__).resolve().parent / "assets"

# key -> (label, nominal altitude km, plot radius, characteristic inclination)
SHELLS: dict[str, tuple[str, float | None, float, float]] = {
    "LEO": ("Low Earth", 550, 1.30, 45),
    "SSO": ("Sun-synchronous", 700, 1.46, 98),
    "PO": ("Polar", 800, 1.60, 90),
    "MEO": ("Medium Earth", 20_200, 1.90, 55),
    "Elliptical": ("Elliptical", 20_000, 2.06, 28),
    "GTO": ("Geo transfer", 35_786, 2.24, 27),
    "HEO": ("High Earth", 35_000, 2.42, 40),
    "Direct-GEO": ("Geostationary", 35_786, 2.58, 0),
    "Super-GTO": ("Supersync transfer", 60_000, 2.74, 27),
    "LO": ("Lunar", 384_400, 2.92, 20),
    "Sub": ("Suborbital", 100, 1.14, 30),
    "ESC": ("Escape trajectory", None, 3.08, 12),
}

# Slot 1 blue for external customers, slot 2 orange for Starlink: the pair
# validates all-pairs for colour-vision deficiency and contrast in both themes.
COL_EXTERNAL = "#4ea3ff"
COL_INTERNAL = "#ff8a4a"

OUTCOME = {"Success (ASDS)": 1, "Success (RTLS)": 1, "Failure": 2}


@st.cache_data(show_spinner=False)
def _land() -> list:
    path = ASSETS / "land_110m.json"
    return json.loads(path.read_text(encoding="utf-8"))["rings"] if path.exists() else []


@st.cache_data(show_spinner=False)
def _template() -> str:
    return (ASSETS / "orbit3d.html").read_text(encoding="utf-8")


def _payload() -> dict:
    df = Q.missions()
    sites = Q.launch_sites()
    if df.empty or sites.empty:
        return {}

    pads = {name: i for i, name in enumerate(sites["pad_name"])}

    # Which pad each launch flew from, so a rocket leaves the right place.
    site_lookup = Q._read(
        """
        select f.launch_id, s.pad_name
        from analytics_marts.fct_launch f
        join analytics_staging.stg_ll2__launches s using (launch_id)
        where f.is_completed
        """
    )
    df = df.merge(site_lookup, on="launch_id", how="left")

    span_lo, span_hi = df["launched_at"].min(), df["launched_at"].max()
    span = (span_hi - span_lo).total_seconds() or 1.0
    frac = (df["launched_at"] - span_lo).dt.total_seconds() / span

    rows, counts = [], {}
    for (_, r), f in zip(df.iterrows(), frac, strict=True):
        key = r["orbit_abbrev"] if r["orbit_abbrev"] in SHELLS else "ESC"
        counts[key] = counts.get(key, 0) + 1
        internal = r["customer"] == "Starlink (internal)"
        cost = r["launch_cost_usd"]
        rows.append(
            {
                "t": int(r["launched_at"].timestamp() * 1000),
                "n": r["launch_name"],
                "d": (r["mission_description"] or "")[:230],
                "mt": r["mission_type"],
                "cu": "Starlink" if internal else "External customer",
                "k": key,
                "kl": SHELLS[key][0],
                # Two and a bit turns across the programme so consecutive launches
                # spread around the ring instead of stacking.
                "th": float(2 * np.pi * f * 2.4),
                "c": COL_INTERNAL if internal else COL_EXTERNAL,
                "o": OUTCOME.get(r["landing_outcome"], 0),
                "s": pads.get(r["pad_name"], 0),
                "$": None if pd.isna(cost) else int(round(float(cost) / 1e6)),
            }
        )

    shells = []
    for key, (label, alt, radius, inc) in SHELLS.items():
        shells.append(
            {
                "key": key,
                "label": label,
                "altitude_km": alt,
                "radius": radius,
                "inclination": inc,
                # Kepler: angular rate falls off as r^-1.5. Purely for motion.
                "rate": float(radius**-1.5),
                "color": "#7cc0ff" if key in ("LEO", "SSO", "PO") else "#9d8cff",
                "n": counts.get(key, 0),
            }
        )

    return {
        "launches": rows,
        "shells": shells,
        "sites": [
            {"lat": float(a), "lon": float(b), "name": c}
            for a, b, c in zip(sites["lat"], sites["lon"], sites["pad_name"], strict=True)
        ],
        "land": _land(),
        "note": "Orbit CLASS, not orbital elements — LL2 records no perigees or "
        "inclinations per mission. Radii are nominal per class on a compressed "
        "scale; a marker is not a real satellite position. Launch sites, dates "
        "and booster outcomes are real.",
    }


def render(height: int = 660) -> None:
    data = _payload()
    if not data:
        st.info("No mission data yet. Run `make all`.")
        return
    html = _template().replace("/*__DATA__*/", json.dumps(data, separators=(",", ":")))
    components.html(html, height=height, scrolling=False)
    _shell_table(data)


def _shell_table(data: dict) -> None:
    """The scene's numbers, and its fallback.

    The scene needs WebGL and one module from a CDN. When either is missing it
    says so, and this table is what still carries the finding.
    """
    rows = pd.DataFrame(
        [
            {
                "Orbit class": s["label"],
                "Launches": s["n"],
                "Nominal altitude (km)": s["altitude_km"],
                "Characteristic inclination": s["inclination"],
            }
            for s in data["shells"]
            if s["n"]
        ]
    ).sort_values("Launches", ascending=False)

    with st.expander("Show the numbers"):
        st.dataframe(
            rows,
            hide_index=True,
            width="stretch",
            column_config={
                "Launches": st.column_config.NumberColumn(format="%d"),
                "Nominal altitude (km)": st.column_config.NumberColumn(
                    format="%.0f",
                    help="Published characteristic of the class, not a per-mission "
                    "measurement. Blank for escape trajectories, which leave Earth orbit.",
                ),
                "Characteristic inclination": st.column_config.NumberColumn(
                    format="%.0f°",
                    help="The inclination the class is typically flown at.",
                ),
            },
        )
