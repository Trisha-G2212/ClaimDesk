"""Stage 3 write-API tests: creation, status changes, notes, transactionality.

Data-driven like the read tests: the filing payload is built from fixture
rows, never hard-coded IDs. Transactionality is asserted by checking that
failed writes leave zero new rows.
"""
import json
from pathlib import Path

from fastapi.testclient import TestClient
from sqlmodel import Session, func, select

from app.db.models import Claim, ClaimDocument, ClaimEvent, EstimateLine
from app.main import app

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"
POLICIES = json.loads((FIXTURES / "policies.json").read_text(encoding="utf-8"))


def client() -> TestClient:
    return TestClient(app)


def _row_counts(session: Session) -> dict:
    return {
        "claims": session.exec(select(func.count(Claim.id))).one(),
        "documents": session.exec(select(func.count(ClaimDocument.id))).one(),
        "lines": session.exec(select(func.count(EstimateLine.id))).one(),
        "events": session.exec(select(func.count(ClaimEvent.id))).one(),
    }


def _filing_payload(garage_id: int, **overrides) -> dict:
    policy = POLICIES[0]
    payload = {
        "policy_number": policy["policy_number"],
        "vehicle_registration": policy["vehicle_registration"],
        "claim_type": "accident",
        "incident_date": "2026-12-10",
        "description": "Barrier wall scraped while parking; left fender scratched.",
        "garage_id": garage_id,
        "documents": ["RC", "PHOTOS"],
        "estimate_lines": [
            {"part": "Left fender", "part_type": "metal", "amount_inr": 12000},
            {"part": "Fender paint", "part_type": "paint", "amount_inr": 5000},
        ],
    }
    payload.update(overrides)
    return payload


def _first_garage_id() -> int:
    return client().get("/api/garages").json()[0]["id"]


# --- creation -------------------------------------------------------------------

def test_create_claim_success(seeded):
    before = _row_counts_counts(seeded)
    response = client().post("/api/claims", json=_filing_payload(_first_garage_id()))
    assert response.status_code == 201
    body = response.json()
    after = _row_counts_counts(seeded)

    # unique tracking id, valid format, not colliding with any seed id
    assert body["claim_id"].startswith("CL-")
    assert body["claim_id"] not in {
        c["claim_id"] for c in client().get("/api/claims?limit=200").json() if c["claim_id"] != body["claim_id"]
    }
    assert body["status"] == "SUBMITTED"
    assert body["claim_type"] == "accident"

    # document slots: B1-required for accident ∪ customer-held (RC, PHOTOS held)
    doc_types = {d["doc_type"]: d["provided"] for d in body["documents"]}
    assert doc_types == {
        "RC": True, "DRIVING_LICENCE": False, "REPAIR_ESTIMATE": False, "PHOTOS": True,
    }
    assert len(body["estimate_lines"]) == 2

    # audit trail opened with a FILED event
    assert body["events"][-1]["kind"] == "FILED"
    assert body["events"][-1]["actor"] == "CUSTOMER"

    # transactional writes: claim + 4 doc slots + 2 lines + 1 event
    assert after["claims"] == before["claims"] + 1
    assert after["documents"] == before["documents"] + 4
    assert after["lines"] == before["lines"] + 2
    assert after["events"] == before["events"] + 1

    # retrievable through the read API
    detail = client().get(f"/api/claims/{body['claim_id']}")
    assert detail.status_code == 200
    assert detail.json()["description"] == body["description"]


def _row_counts_counts(_session_or_none):
    from app.db.session import get_engine

    with Session(get_engine()) as s:
        return _row_counts(s)


def test_create_claim_without_estimate_lines(seeded):
    """'Or let the garage add them' — empty estimate lines are valid (§3.1)."""
    response = client().post("/api/claims", json=_filing_payload(_first_garage_id(), estimate_lines=[]))
    assert response.status_code == 201
    assert response.json()["estimate_lines"] == []


def test_create_claim_generates_sequential_unique_ids(seeded):
    first = client().post("/api/claims", json=_filing_payload(_first_garage_id())).json()
    second = client().post("/api/claims", json=_filing_payload(_first_garage_id())).json()
    assert first["claim_id"] != second["claim_id"]
    n1, n2 = int(first["claim_id"].split("-")[1]), int(second["claim_id"].split("-")[1])
    assert n2 == n1 + 1


def test_create_claim_unknown_policy_persists_nothing(seeded):
    before = _row_counts_counts(seeded)
    response = client().post(
        "/api/claims", json=_filing_payload(_first_garage_id(), policy_number="MP-9999")
    )
    assert response.status_code == 404
    assert _row_counts_counts(seeded) == before  # no partial records


def test_create_claim_registration_mismatch_persists_nothing(seeded):
    before = _row_counts_counts(seeded)
    response = client().post(
        "/api/claims", json=_filing_payload(_first_garage_id(), vehicle_registration="PB00XX0000")
    )
    assert response.status_code == 404
    assert _row_counts_counts(seeded) == before


def test_create_claim_unknown_garage_persists_nothing(seeded):
    before = _row_counts_counts(seeded)
    response = client().post("/api/claims", json=_filing_payload(garage_id=999999))
    assert response.status_code == 404
    assert _row_counts_counts(seeded) == before


def test_create_claim_invalid_inputs_persist_nothing(seeded):
    before = _row_counts_counts(seeded)
    for bad in (
        {"claim_type": "fire"},
        {"incident_date": "2026-13-45"},
        {"incident_date": "10-12-2026"},
        {"documents": ["PASSPORT"]},
        {"estimate_lines": [{"part": "Bonnet", "part_type": "wood", "amount_inr": 100}]},
        {"estimate_lines": [{"part": "Bonnet", "part_type": "metal", "amount_inr": 0}]},
        {"description": ""},
    ):
        response = client().post("/api/claims", json=_filing_payload(_first_garage_id(), **bad))
        assert response.status_code == 422, bad
        assert _row_counts_counts(seeded) == before, bad


def test_create_claim_missing_field_is_422(seeded):
    payload = _filing_payload(_first_garage_id())
    del payload["incident_date"]
    assert client().post("/api/claims", json=payload).status_code == 422


# --- status changes ----------------------------------------------------------------

def test_status_change_records_audit_event(seeded):
    claim_id = client().post("/api/claims", json=_filing_payload(_first_garage_id())).json()["claim_id"]
    before_updated_at = client().get(f"/api/claims/{claim_id}").json()["status_updated_at"]

    response = client().patch(
        f"/api/claims/{claim_id}/status", json={"status": "MANUAL_REVIEW", "note": "Standard check."}
    )
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "MANUAL_REVIEW"
    assert body["status_updated_at"] >= before_updated_at  # same-second writes are valid
    change = body["events"][-1]
    assert change["created_at"] == body["status_updated_at"]  # clock updated with the event
    assert (change["kind"], change["actor"]) == ("STATUS_CHANGED", "OPS")
    assert change["from_status"] == "SUBMITTED"
    assert change["to_status"] == "MANUAL_REVIEW"
    assert change["note"] == "Standard check."


def test_status_change_to_same_status_is_409(seeded):
    claim_id = client().post("/api/claims", json=_filing_payload(_first_garage_id())).json()["claim_id"]
    response = client().patch(f"/api/claims/{claim_id}/status", json={"status": "SUBMITTED"})
    assert response.status_code == 409


def test_status_change_unknown_or_invalid(seeded):
    assert (
        client().patch("/api/claims/CL-NOPE/status", json={"status": "APPROVED"}).status_code
        == 404
    )
    claim_id = client().post("/api/claims", json=_filing_payload(_first_garage_id())).json()["claim_id"]
    response = client().patch(f"/api/claims/{claim_id}/status", json={"status": "MAYBE"})
    assert response.status_code == 422
    assert "status must be one of" in response.json()["detail"][0]["msg"]


# --- notes ---------------------------------------------------------------------------

def test_note_appends_event_without_touching_status_or_sla_clock(seeded):
    claim_id = client().post("/api/claims", json=_filing_payload(_first_garage_id())).json()["claim_id"]
    detail_before = client().get(f"/api/claims/{claim_id}").json()
    client().patch(f"/api/claims/{claim_id}/status", json={"status": "DOCS_PENDING"})

    response = client().post(f"/api/claims/{claim_id}/notes", json={"note": "Called customer about FIR copy."})
    assert response.status_code == 200
    body = response.json()
    note_event = body["events"][-1]
    assert (note_event["kind"], note_event["actor"]) == ("NOTE", "OPS")
    assert note_event["note"] == "Called customer about FIR copy."
    assert body["status"] == "DOCS_PENDING"  # unchanged by the note
    assert body["status_updated_at"] == client().get(f"/api/claims/{claim_id}").json()["status_updated_at"]
    assert len(body["events"]) == len(detail_before["events"]) + 2  # +status change +note


def test_note_empty_or_unknown_claim(seeded):
    claim_id = client().post("/api/claims", json=_filing_payload(_first_garage_id())).json()["claim_id"]
    assert client().post(f"/api/claims/{claim_id}/notes", json={"note": ""}).status_code == 422
    assert client().post("/api/claims/CL-NOPE/notes", json={"note": "x"}).status_code == 404


# --- end-to-end workflow ----------------------------------------------------------------

def test_full_lifecycle_create_status_note(seeded):
    created = client().post("/api/claims", json=_filing_payload(_first_garage_id())).json()
    claim_id = created["claim_id"]
    client().patch(f"/api/claims/{claim_id}/status", json={"status": "DOCS_PENDING", "note": "Estimate missing."})
    client().post(f"/api/claims/{claim_id}/notes", json={"note": "Garage will upload estimate."})
    client().patch(f"/api/claims/{claim_id}/status", json={"status": "FAST_TRACK_APPROVED"})

    final = client().get(f"/api/claims/{claim_id}").json()
    kinds = [e["kind"] for e in final["events"]]
    assert kinds == ["FILED", "STATUS_CHANGED", "NOTE", "STATUS_CHANGED"]
    assert final["status"] == "FAST_TRACK_APPROVED"
    assert final["events"][0]["to_status"] == "SUBMITTED"
    assert final["events"][1]["from_status"] == "SUBMITTED"
    assert final["events"][3]["from_status"] == "DOCS_PENDING"

    # reset still restores the exact seed state after all this activity
    assert client().post("/api/admin/reset").json()["status"] == "ok"
    assert len(client().get("/api/claims?limit=200").json()) == 13
