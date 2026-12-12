"""Stage 2 read-API tests.

Tests are data-driven: expectations are computed from the fixture files at
runtime, never hard-coded to specific record IDs, so a dataset swap (DATA_DIR)
keeps the suite meaningful.
"""
import json
from collections import Counter
from pathlib import Path

from fastapi.testclient import TestClient

from app.main import app

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"
POLICIES = json.loads((FIXTURES / "policies.json").read_text(encoding="utf-8"))
CLAIMS = json.loads((FIXTURES / "seed_claims.json").read_text(encoding="utf-8"))


def client() -> TestClient:
    return TestClient(app)


# --- policy verification -----------------------------------------------------

def test_verify_policy_success(seeded):
    row = POLICIES[0]
    response = client().post(
        "/api/policies/verify",
        json={"policy_number": row["policy_number"], "vehicle_registration": row["vehicle_registration"]},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["policy_number"] == row["policy_number"]
    assert body["vehicle_registration"] == row["vehicle_registration"]
    assert body["idv_inr"] == row["idv_inr"]
    assert body["zero_dep_addon"] == row["zero_dep_addon"]
    assert body["start_date"] == row["start_date"]


def test_verify_policy_unknown_number(seeded):
    response = client().post(
        "/api/policies/verify",
        json={"policy_number": "MP-9999", "vehicle_registration": "PB10AB1234"},
    )
    assert response.status_code == 404
    assert "detail" in response.json()


def test_verify_policy_registration_mismatch_is_indistinguishable(seeded):
    row = POLICIES[0]
    response = client().post(
        "/api/policies/verify",
        json={"policy_number": row["policy_number"], "vehicle_registration": "PB99ZZ9999"},
    )
    assert response.status_code == 404
    unknown = client().post(
        "/api/policies/verify", json={"policy_number": "MP-9999", "vehicle_registration": "X"}
    )
    assert response.json()["detail"] == unknown.json()["detail"]


def test_verify_policy_missing_field_is_422(seeded):
    assert (
        client().post("/api/policies/verify", json={"policy_number": "MP-1001"}).status_code
        == 422
    )
    assert (
        client().post("/api/policies/verify", json={"policy_number": "", "vehicle_registration": "PB10AB1234"}).status_code
        == 422
    )


def test_verify_policy_accepts_lowercase_registration(seeded):
    row = POLICIES[0]
    response = client().post(
        "/api/policies/verify",
        json={
            "policy_number": row["policy_number"],
            "vehicle_registration": row["vehicle_registration"].lower(),
        },
    )
    assert response.status_code == 200


# --- garages ------------------------------------------------------------------

def test_garages_list_matches_seed(seeded):
    garages = json.loads((FIXTURES / "garages.json").read_text(encoding="utf-8"))
    response = client().get("/api/garages")
    assert response.status_code == 200
    body = response.json()
    assert len(body) == len(garages)
    for item in body:
        assert set(item) == {"id", "name", "city", "network"}
        assert isinstance(item["network"], bool)


def test_garages_network_filter(seeded):
    body = client().get("/api/garages", params={"network": "true"}).json()
    assert body and all(g["network"] for g in body)
    body = client().get("/api/garages", params={"network": "false"}).json()
    assert body and not any(g["network"] for g in body)


# --- claims list ---------------------------------------------------------------

def test_claims_list_matches_seed_and_hides_internal_fields(seeded):
    response = client().get("/api/claims")
    assert response.status_code == 200
    body = response.json()
    assert len(body) == len(CLAIMS)
    item = body[0]
    assert {"policy_id", "garage_id", "id", "description"}.isdisjoint(item.keys())
    assert item["policy"]["policy_number"]
    assert item["garage"]["network"] in (True, False)


def test_claims_list_status_filter_computed_from_seed(seeded):
    expected = Counter(row["status"] for row in CLAIMS)
    for status, count in expected.items():
        body = client().get("/api/claims", params={"status": status}).json()
        assert len(body) == count, status
        assert all(c["status"] == status for c in body)


def test_claims_list_claim_type_filter(seeded):
    expected = Counter(row["claim_type"] for row in CLAIMS)
    for claim_type, count in expected.items():
        body = client().get("/api/claims", params={"claim_type": claim_type}).json()
        assert len(body) == count, claim_type
    response = client().get("/api/claims", params={"claim_type": "fire"})
    assert response.status_code == 422  # not a type the rules define (M-1/B1)


def test_claims_list_q_search(seeded):
    row = CLAIMS[0]
    body = client().get("/api/claims", params={"q": row["policy_number"]}).json()
    assert row["claim_id"] in {c["claim_id"] for c in body}
    body = client().get("/api/claims", params={"q": "NO-SUCH-RECORD"}).json()
    assert body == []


def test_claims_list_sort_and_pagination(seeded):
    body = client().get("/api/claims", params={"sort": "created_at", "order": "desc"}).json()
    created = [c["created_at"] for c in body]
    assert created == sorted(created, reverse=True)
    body = client().get("/api/claims", params={"sort": "claim_id", "order": "asc"}).json()
    ids = [c["claim_id"] for c in body]
    assert ids == sorted(ids)
    body = client().get("/api/claims", params={"limit": 5, "offset": 2}).json()
    assert len(body) == 5
    response = client().get("/api/claims", params={"limit": 0})
    assert response.status_code == 422


def test_claims_list_policy_number_filter(seeded):
    row = CLAIMS[0]
    body = client().get("/api/claims", params={"policy_number": row["policy_number"]}).json()
    assert body and all(c["policy"]["policy_number"] == row["policy_number"] for c in body)


# --- claim detail ----------------------------------------------------------------

def _fetch_detail(claim_id: str):
    return client().get(f"/api/claims/{claim_id}")


def test_claim_detail_full_shape(seeded):
    row = CLAIMS[0]
    response = _fetch_detail(row["claim_id"])
    assert response.status_code == 200
    body = response.json()
    assert body["description"] == row["description"]
    assert len(body["documents"]) == len(row["documents"])
    assert len(body["estimate_lines"]) == len(row["estimate_lines"])
    assert len(body["events"]) == len(row["events"])
    assert body["policy"]["idv_inr"] and body["policy"]["zero_dep_addon"] in (True, False)
    assert body["notifications"] == []  # outbox exists, empty until Level 2
    assert {"id", "policy_id", "garage_id"}.isdisjoint(body.keys())
    for doc in body["documents"]:
        assert set(doc) == {"doc_type", "provided"}


def test_claim_detail_unknown_id(seeded):
    response = _fetch_detail("CL-DOES-NOT-EXIST")
    assert response.status_code == 404
    assert "not found" in response.json()["detail"]
