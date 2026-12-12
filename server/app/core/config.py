"""Environment-driven settings. No secrets in code: see .env.example at repo root.

Values are read from the environment on every access (no import-time caching),
so tests and deployments can re-point DATABASE_URL / DATA_DIR without reloads.
"""
import os
from pathlib import Path


class Settings:
    """Runtime settings with safe defaults."""

    @property
    def env(self) -> str:
        return os.getenv("CLAIMDESK_ENV", "dev")

    @property
    def port(self) -> int:
        return int(os.getenv("BACKEND_PORT", "8000"))

    @property
    def cors_origins(self) -> list[str]:
        raw = os.getenv("CORS_ORIGINS", "http://localhost:3000,http://localhost:3001")
        return [origin.strip() for origin in raw.split(",") if origin.strip()]

    @property
    def database_url(self) -> str:
        # Level 1 runs on SQLite; the URL exists so Level 2+ can swap engines
        # without touching application code.
        return os.getenv("DATABASE_URL", "sqlite:///./claimdesk.db")

    @property
    def data_dir(self) -> Path:
        """Where seed files live. Defaults to the labelled synthetic fixtures;
        point DATA_DIR at the official kit directory to swap datasets."""
        override = os.getenv("DATA_DIR")
        if override:
            return Path(override)
        return Path(__file__).resolve().parents[2] / "fixtures"

    @property
    def llm_api_key(self) -> str:
        # Reserved for Level 3. Must come from the environment: repo is public.
        return os.getenv("ACKO_LLM_API_KEY", "")


settings = Settings()
