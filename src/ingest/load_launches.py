"""Load Falcon launches from LL2 into raw.launches (idempotent upsert).

Full backfill:   python -m src.ingest.load_launches --full
Incremental:     python -m src.ingest.load_launches           (default; recent window)

Incremental mode fetches only launches whose NET is within the last
INCREMENTAL_WINDOW_DAYS relative to what we already have, so weekly runs stay
cheap on the rate-limited production endpoint while still catching slips.
"""

from __future__ import annotations

import argparse
import json
import logging
from datetime import datetime, timedelta, timezone
from pathlib import Path

from src.config import settings
from src.ingest.db import UPSERT_LAUNCH, UPSERT_NET_HISTORY, engine, max_launch_net
from src.ingest.ll2_client import LL2Client

log = logging.getLogger(__name__)


def _cache_payload(launch: dict) -> None:
    """Persist the raw JSON to disk so we can reparse without re-fetching."""
    cache_dir = Path(settings.raw_cache_dir)
    cache_dir.mkdir(parents=True, exist_ok=True)
    (cache_dir / f"{launch['id']}.json").write_text(json.dumps(launch), encoding="utf-8")


def _incremental_filters() -> dict:
    latest = max_launch_net()
    if not latest:
        log.info("Empty warehouse; falling back to full backfill.")
        return {}
    since = datetime.fromisoformat(latest) - timedelta(days=settings.incremental_window_days)
    return {"net__gte": since.astimezone(timezone.utc).isoformat()}


def run(full: bool = False) -> int:
    client = LL2Client(
        settings.ll2_base_url,
        page_size=settings.ll2_page_size,
        pause=settings.ll2_pause_seconds,
    )
    filters = {"search": "Falcon"}
    if not full:
        filters.update(_incremental_filters())

    n = 0
    with engine.begin() as conn:
        for launch in client.iter_launches(**filters):
            _cache_payload(launch)
            net = launch.get("net")
            status_id = (launch.get("status") or {}).get("id")
            conn.execute(
                UPSERT_LAUNCH,
                {
                    "launch_id": launch["id"],
                    "net": net,
                    "status_id": status_id,
                    "rocket_config": (
                        ((launch.get("rocket") or {}).get("configuration") or {}).get("full_name")
                    ),
                    "payload": json.dumps(launch),
                },
            )
            # Record the NET observation so we can measure schedule slip over time.
            if net:
                conn.execute(
                    UPSERT_NET_HISTORY,
                    {"launch_id": launch["id"], "net": net, "status_id": status_id},
                )
            n += 1
    log.info("Upserted %d launches (full=%s)", n, full)
    return n


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--full", action="store_true", help="full backfill (ignore window)")
    args = parser.parse_args()
    run(full=args.full)
