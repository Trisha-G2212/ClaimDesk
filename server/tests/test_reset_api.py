"""API-level tests for POST /api/admin/reset (runs on the isolated test DB)."""
from fastapi.testclient import TestClient
from sqlmodel import Session, select

from app.db.models import Claim
from app.main import app


def test_reset_endpoint_restores_seed_state(engine, seeded):
    with Session(engine) as s:
        baseline = sorted(c.status for c in s.exec(select(Claim)).all())
        claim = s.exec(select(Claim)).first()
        claim.status = "APPROVED"
        s.commit()

    with TestClient(app) as client:  # lifespan runs; seeding is a no-op here
        response = client.post("/api/admin/reset")

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["counts"]["claims"] == 13
    with Session(engine) as s2:
        assert sorted(c.status for c in s2.exec(select(Claim)).all()) == baseline


def test_reset_is_disabled_in_production(engine, monkeypatch):
    monkeypatch.setenv("CLAIMDESK_ENV", "production")
    with TestClient(app) as client:
        response = client.post("/api/admin/reset")
    assert response.status_code == 403
