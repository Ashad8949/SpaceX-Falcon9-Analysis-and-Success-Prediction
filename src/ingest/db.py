"""Warehouse engine, DDL bootstrap, and the idempotent upsert statement.

Re-running a load must never duplicate rows — that property is what makes the
weekly scheduler safe.
"""

from __future__ import annotations

import logging
from pathlib import Path

from sqlalchemy import create_engine, text

from src.config import settings

log = logging.getLogger(__name__)

# connect_timeout bounds the TCP connect. Without it an unreachable host hangs
# indefinitely rather than raising, which in the dashboard means a blank page
# forever instead of an error the app can explain.
engine = create_engine(
    settings.sqlalchemy_url,
    pool_pre_ping=True,
    connect_args={"connect_timeout": 10},
)

# ON CONFLICT keyed on the LL2 uuid: an unchanged launch is a no-op update,
# a changed launch (e.g. a slip that moved `net`) refreshes in place.
UPSERT_LAUNCH = text(
    """
    INSERT INTO raw.launches (launch_id, net, status_id, rocket_config, payload, ingested_at)
    VALUES (:launch_id, :net, :status_id, :rocket_config, CAST(:payload AS jsonb), now())
    ON CONFLICT (launch_id) DO UPDATE SET
        net           = EXCLUDED.net,
        status_id     = EXCLUDED.status_id,
        rocket_config = EXCLUDED.rocket_config,
        payload       = EXCLUDED.payload,
        ingested_at   = now();
    """
)

# Append-or-touch a NET observation. A new (launch_id, net) pair records a slip;
# re-seeing the same NET just moves last_observed_at. first_observed_at is frozen.
UPSERT_NET_HISTORY = text(
    """
    INSERT INTO raw.launch_net_history (launch_id, net, status_id)
    VALUES (:launch_id, :net, :status_id)
    ON CONFLICT (launch_id, net) DO UPDATE SET
        last_observed_at = now(),
        status_id        = EXCLUDED.status_id;
    """
)

UPSERT_WIKI_MASS = text(
    """
    INSERT INTO raw.wikipedia_payload_mass
        (flight_no, launch_date, payload_name, payload_mass_kg, orbit, source_url, ingested_at)
    VALUES (:flight_no, :launch_date, :payload_name, :payload_mass_kg, :orbit, :source_url, now())
    ON CONFLICT (flight_no, payload_name) DO UPDATE SET
        launch_date     = EXCLUDED.launch_date,
        payload_mass_kg = EXCLUDED.payload_mass_kg,
        orbit           = EXCLUDED.orbit,
        source_url      = EXCLUDED.source_url,
        ingested_at     = now();
    """
)


def init_schemas() -> None:
    """Create schemas and raw/ml tables from sql/001_schemas.sql.

    Runs the whole script through the raw DBAPI cursor, which executes a
    multi-statement string natively (works on both psycopg3 and psycopg2, and
    correctly ignores semicolons inside SQL comments). Note it must be the
    cursor's execute, not the connection's.
    """
    ddl = (Path(__file__).resolve().parents[2] / "sql" / "001_schemas.sql").read_text()
    with engine.begin() as conn:
        cursor = conn.connection.cursor()
        try:
            cursor.execute(ddl)
        finally:
            cursor.close()
    log.info("Schemas and raw/ml tables ensured.")


def max_launch_net() -> str | None:
    """Latest NET already stored — used to build the incremental fetch window."""
    with engine.begin() as conn:
        row = conn.execute(text("SELECT max(net) FROM raw.launches")).scalar()
    return row.isoformat() if row else None


if __name__ == "__main__":
    import argparse

    logging.basicConfig(level=logging.INFO)
    parser = argparse.ArgumentParser(description="Warehouse DDL bootstrap")
    parser.add_argument("--init", action="store_true", help="create schemas and tables")
    args = parser.parse_args()
    if args.init:
        init_schemas()
