"""Warehouse-backed ingestion tests. Skip unless TEST_DATABASE_URL is set.

Idempotency is the property that makes the weekly scheduler safe: loading the
same window twice must not change the row count.
"""

from __future__ import annotations

import json

import pytest
from sqlalchemy import create_engine, text


@pytest.fixture
def engine(pg_test_db):
    eng = create_engine(pg_test_db, pool_pre_ping=True)
    with eng.begin() as conn:
        conn.execute(text("CREATE SCHEMA IF NOT EXISTS raw"))
        conn.execute(
            text(
                """
                CREATE TABLE IF NOT EXISTS raw.launches (
                    launch_id text PRIMARY KEY, net timestamptz, status_id int,
                    rocket_config text, payload jsonb NOT NULL,
                    ingested_at timestamptz NOT NULL DEFAULT now())
                """
            )
        )
        conn.execute(text("DELETE FROM raw.launches WHERE launch_id LIKE 'test-%'"))
    return eng


def _count(engine) -> int:
    with engine.begin() as conn:
        return conn.execute(
            text("SELECT count(*) FROM raw.launches WHERE launch_id LIKE 'test-%'")
        ).scalar()


def test_upsert_is_idempotent(engine):
    from src.ingest.db import UPSERT_LAUNCH

    row = {
        "launch_id": "test-idem-1",
        "net": "2024-01-01T00:00:00Z",
        "status_id": 3,
        "rocket_config": "Falcon 9 Block 5",
        "payload": json.dumps({"id": "test-idem-1"}),
    }
    with engine.begin() as conn:
        conn.execute(UPSERT_LAUNCH, row)
    first = _count(engine)
    with engine.begin() as conn:
        conn.execute(UPSERT_LAUNCH, row)  # same key again
    assert _count(engine) == first == 1


# --------------------------------------------------------------------------- #
# Connection-URL normalisation
# --------------------------------------------------------------------------- #


@pytest.mark.parametrize(
    ("given", "expected"),
    [
        # What Neon/Supabase actually hand out.
        (
            "postgresql://u:p@host/db?sslmode=require",
            "postgresql+psycopg://u:p@host/db?sslmode=require",
        ),
        # Heroku-style, still emitted by some providers.
        ("postgres://u:p@host/db", "postgresql+psycopg://u:p@host/db"),
        # An explicit driver is the author's choice and is left alone.
        ("postgresql+psycopg://u:p@host/db", "postgresql+psycopg://u:p@host/db"),
        ("postgresql+psycopg2://u:p@host/db", "postgresql+psycopg2://u:p@host/db"),
    ],
)
def test_sqlalchemy_url_pins_psycopg3(given, expected):
    """A bare postgresql:// URL must not resolve to psycopg2.

    SQLAlchemy maps `postgresql://` to psycopg2, which is not a dependency of
    this project. On a machine that happens to have psycopg2 installed the bug
    is invisible; on a clean deploy it is a hard ModuleNotFoundError at import.
    """
    from src.config import Settings

    assert Settings(database_url=given).sqlalchemy_url == expected
