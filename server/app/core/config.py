"""Environment-driven settings. No secrets in code: see .env.example at repo root.

Values are read from the environment on every access (no import-time caching),
so tests and deployments can re-point DATABASE_URL / DATA_DIR without reloads.

A root `.env` file (gitignored) is the local way to provide keys; it is read
once at import, and existing process env vars always win.
"""
import os
from pathlib import Path


def _load_dotenv() -> None:
    """Parse the repo-root .env, one KEY=VALUE per line, without overriding
    real environment variables. Stdlib only, comments and blanks ignored."""
    path = Path(__file__).resolve().parents[3] / ".env"
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except OSError:
        return
    for line in lines:
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        key, value = key.strip(), value.strip().strip("'\"")
        if key and key not in os.environ:
            os.environ[key] = value


_load_dotenv()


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

    @property
    def llm_base_url(self) -> str:
        """OpenAI-compatible gateway (buildathon-provided). Overridable so
        tests and offline runs never touch the network."""
        return os.getenv("ACKO_LLM_BASE_URL", "https://lpu-hack.ackodev.com/openai")

    @property
    def llm_model(self) -> str:
        # A model from the buildathon's allow-list, name exactly as published.
        return os.getenv("ACKO_LLM_MODEL", "vultr/glm-5.3-flash")

    @property
    def llm_timeout_seconds(self) -> float:
        return float(os.getenv("ACKO_LLM_TIMEOUT_SECONDS", "45"))

    @property
    def llm_enabled(self) -> bool:
        """The agent degrades honestly: without a key for the SELECTED
        provider the endpoints say so instead of pretending it exists."""
        if self.llm_provider == "gemini":
            return bool(self.gemini_api_key)
        return bool(self.llm_api_key)

    # --- Level 3 providers -------------------------------------------------
    # Two interchangeable providers behind one chat() call: the buildathon's
    # OpenAI-compatible gateway ("acko", the default) and Google Gemini
    # ("gemini"). The provider is an env choice; keys live only in the server
    # process environment — never in code, logs, or the frontend.

    @property
    def llm_provider(self) -> str:
        # ACKO_LLM_PROVIDER is the documented name; LLM_PROVIDER is accepted
        # as the short alias used in the local .env.
        return (os.getenv("ACKO_LLM_PROVIDER") or os.getenv("LLM_PROVIDER") or "acko").strip().lower()

    @property
    def gemini_api_key(self) -> str:
        return os.getenv("GEMINI_API_KEY", "")

    @property
    def gemini_model(self) -> str:
        # The alias tracks the current flash model, so defaults survive
        # Google's model retirements; pin an exact name via GEMINI_MODEL.
        return os.getenv("GEMINI_MODEL", "gemini-flash-latest")

    @property
    def gemini_base_url(self) -> str:
        return os.getenv("GEMINI_BASE_URL", "https://generativelanguage.googleapis.com")

    @property
    def sla_scheduler_enabled(self) -> bool:
        """B5 scheduled execution. Default OFF so tests (and the judges'
        deterministic on-demand runs) never race a background job; opt in
        via env for a live deployment."""
        return os.getenv("SLA_SCHEDULER_ENABLED", "").lower() in ("1", "true", "yes")

    @property
    def sla_scheduler_seconds(self) -> int:
        return int(os.getenv("SLA_SCHEDULER_SECONDS", "3600"))


settings = Settings()
