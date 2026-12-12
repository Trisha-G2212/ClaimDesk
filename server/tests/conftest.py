"""Pytest fixtures: an isolated SQLite database per test, so running the suite
never touches the development database."""
import sys
from pathlib import Path

import pytest
from sqlmodel import Session

SERVER_DIR = Path(__file__).resolve().parents[1]
if str(SERVER_DIR) not in sys.path:
    sys.path.insert(0, str(SERVER_DIR))

from app.db import session as db_session  # noqa: E402


@pytest.fixture()
def engine(tmp_path, monkeypatch):
    """A fresh SQLite database in pytest's tmp dir, with tables created."""
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{(tmp_path / 'test.db').as_posix()}")
    db_session.reset_engine_cache()
    yield db_session.get_engine()
    db_session.reset_engine_cache()


@pytest.fixture()
def session(engine):
    with Session(engine) as s:
        yield s


@pytest.fixture()
def seeded(session):
    """The isolated database, seeded once from server/fixtures."""
    from app.services.seed import seed_if_empty

    return seed_if_empty(session)
