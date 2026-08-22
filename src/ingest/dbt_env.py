"""Parse DATABASE_URL into discrete DB_* variables for dbt's profiles.yml.

Prints `KEY=VALUE` lines so CI can append them to $GITHUB_ENV:

    python -m src.ingest.dbt_env >> "$GITHUB_ENV"
"""

from __future__ import annotations

from urllib.parse import unquote, urlparse

from src.config import settings


def as_env_lines(database_url: str) -> list[str]:
    u = urlparse(database_url)
    sslmode = "require"
    if u.query:
        for part in u.query.split("&"):
            if part.startswith("sslmode="):
                sslmode = part.split("=", 1)[1]
    return [
        f"DB_HOST={u.hostname or ''}",
        f"DB_PORT={u.port or 5432}",
        f"DB_USER={unquote(u.username or '')}",
        f"DB_PASSWORD={unquote(u.password or '')}",
        f"DB_NAME={(u.path or '').lstrip('/')}",
        f"DB_SSLMODE={sslmode}",
    ]


if __name__ == "__main__":
    import sys

    # Write raw LF endings. On Windows, print() goes through text mode and would
    # emit CRLF; a trailing CR gets captured into env values (e.g. DB_HOST) by
    # `xargs`, and libpq then fails to resolve "host\r". Bypass text mode.
    sys.stdout.buffer.write(("\n".join(as_env_lines(settings.database_url)) + "\n").encode())
