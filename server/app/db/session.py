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
        _migrate(_engine)
    return _engine


# Columns added after a database file already exists: create_all only makes
# missing TABLES, so late columns are added here idempotently.
_LATE_COLUMNS: dict[str, list[tuple[str, str]]] = {
    "claims": [
        ("damaged_parts", "JSON"),
        ("estimate_source", "TEXT"),
        ("estimate_updated_at", "TEXT"),
        ("estimate_revisions", "JSON"),
    ],
}


def _migrate(engine: Engine) -> None:
    """Add columns that pre-existing databases are missing (SQLite ALTER)."""
    from sqlalchemy import text

    with engine.connect() as conn:
        for table, columns in _LATE_COLUMNS.items():
            existing = {row[1] for row in conn.execute(text(f"PRAGMA table_info({table})"))}
            if not existing:
                continue  # table itself is new; create_all handled it
            for name, col_type in columns:
                if name not in existing:
                    conn.execute(text(f"ALTER TABLE {table} ADD COLUMN {name} {col_type}"))
        conn.commit()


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
