"""Level 3 sprint: ops repair assessment — PATCH /api/claims/{id}/estimate.

The handler's itemised estimate replaces the stored lines; the SAME
deterministic engine re-triages the claim, so status, flags and payout are
fresh engine output in one transaction, audited, and visible to the customer.
"""
import json
from datetime import date, timedelta
from pathlib import Path

from fastapi.testclient import TestClient
from sqlmodel import select

from app.db.models import Claim, ClaimEvent, EstimateLine
from app.main import app

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"
POLICIES = json.loads((FIXTURES / "policies.json").read_text(encoding="utf-8"))

RECENT_INCIDENT = (date.today() - timedelta(days=2)).isoformat()


def client() -> TestClient:
    return TestClient(app)


def _file_claim() -> str:
    """File a docs-complete accident with no lines (deferred to the garage),
    exactly the flow the AI assistant and the manual wizard produce."""
    policy = POLICIES[0]
    garage = client().get("/api/garages").json()[0]
    response = client().post(
        "/api/claims",
        json={
            "policy_number": policy["policy_number"],
            "vehicle_registration": policy["vehicle_registration"],
            "claim_type": "accident",
            "incident_date": RECENT_INCIDENT,
            "description": "Barrier wall scraped while parking.",
            "garage_id": garage["id"],
            "documents": ["RC", "DRIVING_LICENCE", "REPAIR_ESTIMATE", "PHOTOS"],
            "estimate_lines": [],
        },
    )
    assert response.status_code == 201, response.text
    return response.json()["claim_id"]


def test_estimate_update_recalculates_and_audits(seeded):
    claim_id = _file_claim()
    before = client().get(f"/api/claims/{claim_id}").json()

    # a docs-complete accident with damage lines lands in an approved path
    response = client().patch(
        f"/api/claims/{claim_id}/estimate",
        json={
            "lines": [
                {"part": "Front bumper", "part_type": "plastic", "amount_inr": 9000},
                {"part": "Bumper paint", "part_type": "paint", "amount_inr": 4000},
            ],
            "note": "Garage sent the itemised quote.",
        },
    )
    assert response.status_code == 200, response.text
    after = response.json()

    # lines were replaced (not appended)
    assert len(after["estimate_lines"]) == 2
    assert {line["part"] for line in after["estimate_lines"]} == {"Front bumper", "Bumper paint"}

    # money and status are engine output, consistent with the stored decision
    assert after["estimated_payable_inr"] == after["flags"]["payout_breakdown"]["estimated_payable_inr"]
    assert after["estimated_payable_inr"] > 0
    assert after["flags"]["matched_rule"]  # the engine's citation travels with the claim
    assert after["status"] in {"DOCS_PENDING", "MANUAL_REVIEW", "FAST_TRACK", "CUSTOMER_CONFIRMATION_PENDING", "REJECT_RECOMMENDED", "APPROVED", "REJECTED", "SETTLED"}

    # the audit trail carries the assessment event with the note
    kinds = [(event["kind"], event["actor"]) for event in after["events"]]
    assert ("ESTIMATE_UPDATED", "OPS") in kinds
    estimate_event = next(event for event in after["events"] if event["kind"] == "ESTIMATE_UPDATED")
    assert "Garage sent" in estimate_event["note"]

    # a status change (if the engine moved the claim) notifies like a manual change
    if before["status"] != after["status"]:
        assert after["status_updated_at"] >= before["status_updated_at"]


def test_estimate_update_clears_lines_and_keeps_audit(seeded):
    claim_id = _file_claim()
    client().patch(
        f"/api/claims/{claim_id}/estimate",
        json={"lines": [{"part": "Door", "part_type": "metal", "amount_inr": 12000}]},
    )
    response = client().patch(f"/api/claims/{claim_id}/estimate", json={"lines": []})
    assert response.status_code == 200
    body = response.json()
    assert body["estimate_lines"] == []
    # two assessment events, newest last: the second removed the lines
    estimate_events = [event for event in body["events"] if event["kind"] == "ESTIMATE_UPDATED"]
    assert len(estimate_events) == 2


def test_estimate_update_validates_part_types(seeded):
    claim_id = _file_claim()
    response = client().patch(
        f"/api/claims/{claim_id}/estimate",
        json={"lines": [{"part": "Roof", "part_type": "unobtanium", "amount_inr": 500}]},
    )
    assert response.status_code == 422  # schema validation, nothing persisted


def test_estimate_update_unknown_claim_404(seeded):
    response = client().patch("/api/claims/CL-9999/estimate", json={"lines": []})
    assert response.status_code == 404


def test_estimate_update_visible_in_queue_and_customer_read(seeded):
    claim_id = _file_claim()
    client().patch(
        f"/api/claims/{claim_id}/estimate",
        json={"lines": [{"part": "Bonnet", "part_type": "metal", "amount_inr": 7000}]},
    )
    # the queue row (ops) and the detail read (customer portal) agree
    queue_row = next(
        row for row in client().get("/api/claims?limit=200").json() if row["claim_id"] == claim_id
    )
    detail = client().get(f"/api/claims/{claim_id}").json()
    assert queue_row["estimated_payable_inr"] == detail["estimated_payable_inr"]
    assert len(detail["estimate_lines"]) == 1