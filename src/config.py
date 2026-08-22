"""Central configuration, loaded from environment / .env via pydantic-settings."""

from __future__ import annotations

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Runtime settings.

    All values are read from environment variables (or a local .env file).
    Never hard-code a connection string here — see .env.example.
    """

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Warehouse
    database_url: str = "postgresql+psycopg://localhost:5432/spacex"

    # Launch Library 2. Develop against `lldev` (cached, effectively unlimited);
    # run production against `ll` (tight anonymous rate limits).
    ll2_base_url: str = "https://lldev.thespacedevs.com/2.2.0"

    # Ingestion tuning
    ll2_page_size: int = 100
    ll2_pause_seconds: float = 2.0

    # Only fetch launches whose NET is within this many days when running
    # incrementally. Full backfill ignores this.
    incremental_window_days: int = 30

    # Filesystem locations for cached payloads and model artifacts.
    raw_cache_dir: str = "data/raw_cache"
    model_dir: str = "models"

    # Model registry / versioning tag written into the prediction log.
    model_version: str = "v0.1.0"

    @property
    def sqlalchemy_url(self) -> str:
        """`database_url` with an explicit psycopg 3 driver.

        Managed Postgres providers (Neon, Supabase, Render) hand out a bare
        ``postgresql://`` URL, and some still emit Heroku-style ``postgres://``.
        SQLAlchemy maps both to **psycopg2**, which this project does not depend
        on — it ships psycopg 3 — so a clean environment dies at import with
        ``ModuleNotFoundError: No module named 'psycopg2'``. A machine that
        happens to have psycopg2 installed for unrelated reasons hides the bug
        entirely, which is how it reaches deployment.

        Normalising here means the provider's URL can be pasted in verbatim. An
        explicitly chosen driver is left alone.
        """
        url = self.database_url
        if "+" in url.split("://", 1)[0]:
            return url
        for prefix in ("postgresql://", "postgres://"):
            if url.startswith(prefix):
                return "postgresql+psycopg://" + url[len(prefix) :]
        return url


settings = Settings()
