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
* Each class is spread across several orbital **planes** at different right
  ascensions, because a real constellation is — Starlink alone flies dozens.
  Threading every payload of a class onto one identical circle, as the first
  version did, is what made the geometry read as a flat fan rather than a shell.
  The plane count scales with the class's launch count; which plane a payload
  lands on comes from its position in that class's launch order.
* A payload's position **along** its ring comes from its launch date, and it
  then travels at a Kepler-scaled rate, so inner shells move faster. The motion
  is physically shaped but it is not that satellite's real position.
* The sun sits at the real seasonal declination for the date on the clock, so
  the lit face tilts correctly through the year. Earth's spin rate is visual —
  the timeline runs at roughly ten days a second, and a truthful rotation would
  be a blur.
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

# Orbit class is ORDERED by altitude, so it gets a sequential ramp rather than
# categorical hues — a magnitude encoding for a magnitude variable. Categorical
# hues here would throw the ordering away.
ALTITUDE_RAMP = [
    "#bcd9ff",
    "#8fbdf7",
    "#6ba2ef",
    "#4e88e6",
    "#4470d8",
    "#5159c9",
    "#6247bc",
    "#7238ad",
    "#8130a0",
    "#8f2b93",
    "#9c2a86",
    "#a72d79",
]

# Genuinely categorical, so it folds to "Other" rather than cycling hues. Five
# named slots keeps the set discriminable as small glowing points on a dark
# ground; the legend is clickable to isolate one when that is not enough.
MISSION_COLOURS = ["#4ea3ff", "#ff8a4a", "#3ecf8e", "#e05fa8", "#f2c14e"]
COL_OTHER = "#8a93a6"

OUTCOME = {"Success (ASDS)": 1, "Success (RTLS)": 1, "Failure": 2}


def _plane_count(n: int) -> int:
    """How many orbital planes to spread a class over.

    Scales with the square root of the launch count so a busy shell looks like a
    constellation and a class with three flights does not pretend to be one.
    """
    if n <= 2:
        return 1
    return max(2, min(12, int(round(n**0.5))))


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
    df["key"] = df["orbit_abbrev"].where(df["orbit_abbrev"].isin(SHELLS), "ESC")

    counts = df["key"].value_counts().to_dict()
    planes = {k: _plane_count(n) for k, n in counts.items()}

    span_lo, span_hi = df["launched_at"].min(), df["launched_at"].max()
    span = (span_hi - span_lo).total_seconds() or 1.0

    # Mission types: five named, everything else folded.
    top_types = list(df["mission_type"].value_counts().head(5).index)
    mission_map = {t: MISSION_COLOURS[i] for i, t in enumerate(top_types)}

    ordered_keys = sorted([k for k in counts if k in SHELLS], key=lambda k: SHELLS[k][2])
    orbit_map = {
        k: ALTITUDE_RAMP[min(i, len(ALTITUDE_RAMP) - 1)] for i, k in enumerate(ordered_keys)
    }

    rows, seen = [], {}
    for _, r in df.iterrows():
        key = r["key"]
        ix = seen.get(key, 0)
        seen[key] = ix + 1
        f = (r["launched_at"] - span_lo).total_seconds() / span
        internal = r["customer"] == "Starlink (internal)"
        cost = r["launch_cost_usd"]
        mtype = r["mission_type"]
        rows.append(
            {
                "t": int(r["launched_at"].timestamp() * 1000),
                "n": r["launch_name"],
                "d": (r["mission_description"] or "")[:230],
                "mt": mtype,
                "mtg": mtype if mtype in mission_map else "Other",
                "cu": "Starlink" if internal else "External customer",
                "k": key,
                "kl": SHELLS[key][0],
                # Which of the class's planes this one flies in.
                "pl": ix % planes[key],
                # Two and a bit turns across the programme so consecutive launches
                # spread around the ring instead of stacking.
                "th": float(2 * np.pi * f * 2.4),
                "o": OUTCOME.get(r["landing_outcome"], 0),
                "s": pads.get(r["pad_name"], 0),
                "$": None if pd.isna(cost) else int(round(float(cost) / 1e6)),
            }
        )

    shells, rings = [], []
    for key, (label, alt, radius, inc) in SHELLS.items():
        n = counts.get(key, 0)
        npl = planes.get(key, 1)
        shells.append(
            {
                "key": key,
                "label": label,
                "altitude_km": alt,
                "radius": radius,
                "inclination": inc,
                "planes": npl,
                # Kepler: angular rate falls off as r^-1.5. Purely for motion.
                "rate": float(radius**-1.5),
                "n": n,
            }
        )
        if n:
            for j in range(npl):
                rings.append(
                    {
                        "radius": radius,
                        "inclination": inc,
                        "raan": 360.0 * j / npl,
                        "color": orbit_map.get(key, COL_OTHER),
                    }
                )

    modes = {
        "customer": {
            "label": "Customer",
            "field": "cu",
            "order": ["Starlink", "External customer"],
            "colors": {"Starlink": COL_INTERNAL, "External customer": COL_EXTERNAL},
        },
        "orbit": {
            "label": "Orbit",
            "field": "k",
            "order": ordered_keys,
            "colors": orbit_map,
            "names": {k: SHELLS[k][0] for k in ordered_keys},
            "sequential": True,
        },
        "mission": {
            "label": "Mission type",
            "field": "mtg",
            "order": [*top_types, "Other"],
            "colors": {**mission_map, "Other": COL_OTHER},
        },
    }

    return {
        "launches": rows,
        "shells": shells,
        "rings": rings,
        "modes": modes,
        "sites": [
            {"lat": float(a), "lon": float(b), "name": c}
            for a, b, c in zip(sites["lat"], sites["lon"], sites["pad_name"], strict=True)
        ],
        "land": _land(),
        "note": "Orbit CLASS, not orbital elements — LL2 records no perigees or "
        "inclinations per mission. Radii are nominal per class on a compressed "
        "scale, planes are spread to look like the constellation they are, and a "
        "marker is not a real satellite position. Launch sites, dates and booster "
        "outcomes are real.",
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
