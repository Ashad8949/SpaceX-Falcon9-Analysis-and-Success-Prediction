"""Feature contract shared by train / predict.

Reads the leakage-safe feature mart produced by dbt. dbt writes marts to the
`analytics_marts` schema (profile schema `analytics` + `+schema: marts`).
"""

from __future__ import annotations

import pandas as pd

# The feature set. Every column must be knowable BEFORE liftoff.
FEATURES = [
    "booster_flight_seq",       # reuse count AS OF this flight
    "days_since_prev_flight",
    "payload_mass_kg",
    "orbit_abbrev",
    "pad_name",
    "landing_type",             # ASDS vs RTLS — materially different difficulty
    "booster_block",
    "days_since_program_start", # proxy for accumulated org experience
    "launches_last_90d",        # cadence pressure
]

CATEGORICAL = ["orbit_abbrev", "pad_name", "landing_type", "booster_block"]
NUMERIC = [f for f in FEATURES if f not in CATEGORICAL]

TARGET = "landing_success"

MART = "analytics_marts.mart_launch_features"


def load_training_frame() -> pd.DataFrame:
    """Completed launches that attempted a landing — the supervised set."""
    from src.ingest.db import engine

    return pd.read_sql(
        f"""
        select *
        from {MART}
        where is_completed and landing_attempted
        order by launched_at
        """,
        engine,
        parse_dates=["launched_at"],
    )


def load_scoring_frame() -> pd.DataFrame:
    """Upcoming launches that intend a landing but have not completed yet."""
    from src.ingest.db import engine

    return pd.read_sql(
        f"""
        select *
        from {MART}
        where not is_completed and landing_attempted
        order by launched_at
        """,
        engine,
        parse_dates=["launched_at"],
    )
