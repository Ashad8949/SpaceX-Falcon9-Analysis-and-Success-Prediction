"""Lightweight Python-side parsers.

The heavy JSON flattening happens in dbt (staging models read raw.launches
JSONB directly). These helpers exist for sanity checks and unit tests — notably
to guarantee we degrade gracefully on launches that have no launcher_stage
(early flights and non-SpaceX providers).
"""

from __future__ import annotations


def parse_booster(launch: dict) -> dict | None:
    """Return first-stage booster/landing fields, or None if absent.

    Early launches and some providers carry no ``rocket.launcher_stage``; this
    must return None rather than raising KeyError.
    """
    stages = ((launch.get("rocket") or {}).get("launcher_stage")) or []
    if not stages:
        return None
    stage = stages[0]
    launcher = stage.get("launcher") or {}
    landing = stage.get("landing") or {}
    return {
        "booster_serial": launcher.get("serial_number"),
        # LL2 has no `previous_flights`; the flight sequence is launcher_flight_number.
        "booster_flight_seq": stage.get("launcher_flight_number"),
        "reused": stage.get("reused"),
        "turn_around_time_days": stage.get("turn_around_time_days"),
        "landing_attempted": landing.get("attempt"),
        "landing_success": landing.get("success"),
        "landing_type": (landing.get("type") or {}).get("abbrev"),
        "landing_location": (landing.get("location") or {}).get("abbrev"),
    }
