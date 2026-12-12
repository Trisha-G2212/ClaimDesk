"""Engine and session management.

The engine is created lazily from the environment so tests can point
DATABASE_URL at an isolated SQLite file and reset the cache; nothing is
cached at import time.
"""
from sqlalchemy.engine import Engine
from sqlmodel import Session, SQLModel, create_engine

_engine: Engine | None = None


def get_engine() -> Engine:
    """Return the process-wide engine, creating (and migrating to) it once."""
    global _engine
    if _engine is None:
        _engine = create_engine(
            _database_url(),
            connect_args={"check_same_thread": False},  # SQLite: FastAPI threadpool
        )
        SQLModel.metadata.create_all(_engine)
    return _engine


def reset_engine_cache() -> None:
    """Dispose the current engine (used by tests and before real restarts)."""
    global _engine
    if _engine is not None:
        _engine.dispose()
    _engine = None


def _database_url() -> str:
    from app.core.config import settings

    return settings.database_url


def get_session():
    """FastAPI dependency: one session per request."""
    with Session(get_engine()) as session:
        yield session
