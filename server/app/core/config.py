"""Environment-driven settings. No secrets in code: see .env.example at repo root."""
import os


class Settings:
    """Runtime settings read from environment variables with safe defaults."""

    def __init__(self) -> None:
        self.env: str = os.getenv("CLAIMDESK_ENV", "dev")
        self.port: int = int(os.getenv("BACKEND_PORT", "8000"))
        # The two frontends are the only browser origins that need us (Level 1).
        self.cors_origins: list[str] = [
            origin.strip()
            for origin in os.getenv(
                "CORS_ORIGINS",
                "http://localhost:3000,http://localhost:3001",
            ).split(",")
            if origin.strip()
        ]
        # Level 1 runs on SQLite; DATABASE_URL exists so Level 2+ can swap engines
        # without touching application code.
        self.database_url: str = os.getenv("DATABASE_URL", "sqlite:///./claimdesk.db")
        # Reserved for Level 3 (LLM agent). Must come from the environment: this
        # repo is public. Never logged, never returned by any endpoint.
        self.llm_api_key: str = os.getenv("ACKO_LLM_API_KEY", "")


settings = Settings()
