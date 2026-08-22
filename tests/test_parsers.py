"""Parser unit tests — no warehouse required."""

from __future__ import annotations

from src.ingest.parsers import parse_booster


def test_parse_handles_missing_launcher_stage(sample_payload_no_stage):
    # Early launches and some providers have no launcher_stage — must not KeyError.
    assert parse_booster(sample_payload_no_stage) is None


def test_parse_extracts_booster_fields(sample_payload_with_stage):
    b = parse_booster(sample_payload_with_stage)
    assert b is not None
    assert b["booster_serial"] == "B1061"
    assert b["booster_flight_seq"] == 12  # from launcher_flight_number
    assert b["reused"] is True
    assert b["landing_attempted"] is True
    assert b["landing_success"] is True
    assert b["landing_type"] == "RTLS"


def test_parse_tolerates_null_landing():
    launch = {
        "rocket": {
            "launcher_stage": [
                {"launcher_flight_number": 1, "launcher": {"serial_number": "B1000"}}
            ]
        }
    }
    b = parse_booster(launch)
    assert b["landing_attempted"] is None
    assert b["landing_type"] is None
