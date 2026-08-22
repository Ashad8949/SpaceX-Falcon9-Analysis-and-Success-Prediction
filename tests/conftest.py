"""Shared fixtures. DB-backed tests skip unless TEST_DATABASE_URL is set."""

from __future__ import annotations

import os

import pytest


@pytest.fixture
def sample_payload_no_stage() -> dict:
    """A launch with no launcher_stage (early flight / non-recoverable provider)."""
    return {
        "id": "no-stage-0001",
        "net": "2010-06-04T18:45:00Z",
        "status": {"id": 3, "abbrev": "Success"},
        "rocket": {"configuration": {"full_name": "Falcon 9 v1.0"}, "launcher_stage": []},
    }


@pytest.fixture
def sample_payload_with_stage() -> dict:
    """A modern flight-proven booster with a successful RTLS landing."""
    return {
        "id": "with-stage-0001",
        "net": "2024-01-01T00:00:00Z",
        "status": {"id": 3, "abbrev": "Success"},
        "rocket": {
            "configuration": {"full_name": "Falcon 9 Block 5"},
            "launcher_stage": [
                {
                    "launcher_flight_number": 12,
                    "reused": True,
                    "turn_around_time_days": 21,
                    "launcher": {"serial_number": "B1061", "flight_proven": True},
                    "landing": {
                        "attempt": True,
                        "success": True,
                        "type": {"abbrev": "RTLS"},
                        "location": {"abbrev": "LZ-1"},
                    },
                }
            ],
        },
    }


@pytest.fixture
def pg_test_db():
    url = os.environ.get("TEST_DATABASE_URL")
    if not url:
        pytest.skip("TEST_DATABASE_URL not set; skipping warehouse-backed test")
    return url
