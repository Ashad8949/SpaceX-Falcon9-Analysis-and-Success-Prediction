"""Backfill payload mass from Wikipedia where LL2 mass is null (mostly pre-2015).

Scrapes the sortable launch tables from the Wikipedia "List of Falcon 9 and
Falcon Heavy launches" articles and upserts into raw.wikipedia_payload_mass.
Rows carry a source_url so downstream models can flag backfilled values.
"""

from __future__ import annotations

import logging
import re
from datetime import datetime

import requests
from bs4 import BeautifulSoup

from src.ingest.db import UPSERT_WIKI_MASS, engine

log = logging.getLogger(__name__)

WIKI_URLS = [
    "https://en.wikipedia.org/wiki/List_of_Falcon_9_and_Falcon_Heavy_launches",
    "https://en.wikipedia.org/wiki/List_of_Falcon_9_and_Falcon_Heavy_launches_(2010%E2%80%932019)",
]

_MASS_RE = re.compile(r"([\d,]+(?:\.\d+)?)\s*kg", re.IGNORECASE)


def _parse_mass_kg(cell_text: str) -> float | None:
    m = _MASS_RE.search(cell_text.replace("\xa0", " "))
    if not m:
        return None
    try:
        return float(m.group(1).replace(",", ""))
    except ValueError:
        return None


def _parse_date(cell_text: str) -> str | None:
    for fmt in ("%d %B %Y", "%B %d, %Y", "%Y-%m-%d"):
        try:
            return datetime.strptime(cell_text.strip()[:20], fmt).date().isoformat()
        except ValueError:
            continue
    return None


def _fetch(url: str) -> str:
    r = requests.get(url, headers={"User-Agent": "spacex-analytics/0.1"}, timeout=45)
    r.raise_for_status()
    return r.text


def run() -> int:
    """Scrape and upsert. Tolerant of Wikipedia's shifting table layout."""
    rows: list[dict] = []
    for url in WIKI_URLS:
        try:
            html = _fetch(url)
        except requests.RequestException as exc:
            log.warning("Skipping %s: %s", url, exc)
            continue
        soup = BeautifulSoup(html, "lxml")
        for table in soup.select("table.wikitable"):
            for tr in table.select("tr"):
                cells = [td.get_text(" ", strip=True) for td in tr.find_all(["td", "th"])]
                if len(cells) < 5:
                    continue
                mass = next((_parse_mass_kg(c) for c in cells if _parse_mass_kg(c)), None)
                if mass is None:
                    continue
                date = next((_parse_date(c) for c in cells if _parse_date(c)), None)
                rows.append(
                    {
                        "flight_no": None,
                        "launch_date": date,
                        "payload_name": cells[2][:200] if len(cells) > 2 else "unknown",
                        "payload_mass_kg": mass,
                        "orbit": None,
                        "source_url": url,
                    }
                )

    # Deduplicate on the composite key we upsert on, filling a synthetic flight_no.
    seen: set[tuple] = set()
    n = 0
    with engine.begin() as conn:
        for i, row in enumerate(rows):
            row["flight_no"] = row["flight_no"] or i
            key = (row["flight_no"], row["payload_name"])
            if key in seen:
                continue
            seen.add(key)
            conn.execute(UPSERT_WIKI_MASS, row)
            n += 1
    log.info("Upserted %d Wikipedia payload-mass rows", n)
    return n


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    run()
