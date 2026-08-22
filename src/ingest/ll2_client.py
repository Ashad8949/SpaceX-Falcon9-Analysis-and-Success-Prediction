"""Launch Library 2 API client: retry, rate-limit aware, paginating.

Field names were verified against a live `mode=detailed` response before the
parsers downstream were written. Notable: LL2 exposes `launcher_flight_number`
(this booster's flight sequence) rather than a `previous_flights` count.
"""

from __future__ import annotations

import logging
import time
from collections.abc import Iterator

import requests
from tenacity import (
    retry,
    retry_if_exception_type,
    stop_after_attempt,
    wait_exponential,
)

log = logging.getLogger(__name__)


class LL2Client:
    def __init__(self, base_url: str, page_size: int = 100, pause: float = 2.0):
        self.base_url = base_url.rstrip("/")
        self.page_size = page_size
        self.pause = pause
        self.session = requests.Session()
        # A descriptive User-Agent is required — the API returns 403 without one.
        self.session.headers["User-Agent"] = "spacex-analytics/0.1 (github.com/ashad8949)"

    @retry(
        stop=stop_after_attempt(5),
        wait=wait_exponential(multiplier=4, min=4, max=120),
        retry=retry_if_exception_type(requests.RequestException),
    )
    def _get(self, url: str, params: dict | None = None) -> dict:
        r = self.session.get(url, params=params, timeout=45)
        if r.status_code == 429:
            wait = int(r.headers.get("Retry-After", 3600))
            log.warning("Rate limited; sleeping %ss", wait)
            time.sleep(wait)
            r = self.session.get(url, params=params, timeout=45)
        r.raise_for_status()
        return r.json()

    def iter_launches(self, **filters) -> Iterator[dict]:
        """Yield launch objects, following pagination.

        ``mode=detailed`` is REQUIRED — the list serializer omits
        ``rocket.launcher_stage``, which is where landing and booster-reuse
        data lives.
        """
        params = {
            "limit": self.page_size,
            "mode": "detailed",
            "ordering": "net",
            **filters,
        }
        url = f"{self.base_url}/launch/"
        while url:
            payload = self._get(url, params=params)
            yield from payload["results"]
            # `next` carries its own querystring, so drop our params after page 1.
            url, params = payload.get("next"), None
            if url:
                time.sleep(self.pause)
