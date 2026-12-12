"""B4/B5 tests: outbox triggers, recipients, dedup; SLA boundaries, repeated
runs, auto-close, rejection safeguards, reset compatibility.

The seed data contains claims that already satisfy SLA conditions (their
status_updated_at is in early December), so run-sla responses include seed
actions too — every assertion therefore filters to the claim under test,
while dedup is proven globally: running the job a second time with the SAME
now must return no actions at all (every rule consumed its trigger once).
"""
import json
from datetime import datetime, timedelta
from pathlib import Path

from fastapi.testclient import TestClient

from app.main import app

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"
POLICIES = json.loads((FIXTURES / "policies.json").read_text(encoding="utf-8"))

RECENT = "2026-12-10"  # inside every relevant policy window; reported same day


def client() -> TestClient:
    return TestClient(app)


def _find_policy(**conds) -> dict:
    for p in POLICIES:
        if all(p[k] == v for k, v in conds.items()):
            return p
    raise AssertionError(f"fixtures changed: no policy with {conds}")


def _network_garage_id() -> int:
    return next(g["id"] for g in client().get("/api/garages").json() if g["network"])


def _payload(policy: dict, **overrides) -> dict:
    payload = {
        "policy_number": policy["policy_number"],
        "vehicle_registration": policy["vehicle_registration"],
        "claim_type": "accident",
        "incident_date": RECENT,
        "description": "Rear bumper cracked in the market parking.",
        "garage_id": _network_garage_id(),
        "documents": ["RC", "DRIVING_LICENCE", "REPAIR_ESTIMATE", "PHOTOS"],
        "estimate_lines": [{"part": "Bumper", "part_type": "plastic", "amount_inr": 8_000}],
    }
    payload.update(overrides)
    return payload


def _file(policy: dict, **overrides) -> dict:
    response = client().post("/api/claims", json=_payload(policy, **overrides))
    assert response.status_code == 201, response.text
    return response.json()


def _outbox(claim_id: str) -> list[dict]:
    """The claim's outbox from the detail API, payloads decoded."""
    detail = client().get(f"/api/claims/{claim_id}").json()
    return [
        {**n, "payload": json.loads(n["payload"]) if n["payload"] else None}
        for n in detail["notifications"]
    ]


def _templates(claim_id: str) -> list[str]:
    return [n["template"] for n in _outbox(claim_id)]


def _run_sla(now: str) -> list[dict]:
    response = client().post("/api/admin/run-sla", json={"now": now})
    assert response.status_code == 200, response.text
    actions = response.json()["actions"]
    for item in actions:
        assert set(item) == {"claim_id", "action"}  # exact Part C item shape
        assert item["action"] in {"REMINDER_SENT", "AUTO_CLOSED", "SLA_BREACH"}
    claim_ids = [item["claim_id"] for item in actions]
    assert claim_ids == sorted(claim_ids)  # deterministic claim_id order
    return actions


def _shift(iso: str, **kwargs) -> str:
    return (datetime.fromisoformat(iso) + timedelta(**kwargs)).isoformat(timespec="seconds")


# --- B4: filing triggers ---------------------------------------------------------


def test_filing_emits_ack_and_fast_track_approval_with_amount(seeded):
    policy = _find_policy(zero_dep_addon=True, ncb_percent=0)
    body = _file(
        policy,
        claim_type="glass",
        documents=["RC", "PHOTOS", "REPAIR_ESTIMATE"],
        estimate_lines=[{"part": "Windshield", "part_type": "glass", "amount_inr": 8_000}],
    )
    assert body["status"] == "FAST_TRACK_APPROVED"
    # Part C "notifications": the outbox rows written for this claim
    assert [n["template"] for n in body["notifications"]] == ["ACK", "APPROVED"]
    assert all(n["recipient"] == "CUSTOMER" for n in body["notifications"])
    approved = next(n for n in body["notifications"] if n["template"] == "APPROVED")
    assert json.loads(approved["payload"])["amount_inr"] == 7_000  # zero-dep payout


def test_docs_pending_notification_lists_missing_documents(seeded):
    body = _file(_find_policy(zero_dep_addon=True, ncb_percent=0), documents=["RC", "PHOTOS"])
    assert body["status"] == "DOCS_PENDING"
    assert [n["template"] for n in body["notifications"]] == ["ACK", "DOCS_MISSING"]
    docs = json.loads(body["notifications"][1]["payload"])["missing_documents"]
    assert docs == ["DRIVING_LICENCE", "REPAIR_ESTIMATE"]  # exact B1-order list


def test_ncb_advisory_carries_payout_and_ncb_at_stake(seeded):
    body = _file(
        _find_policy(ncb_percent=20, zero_dep_addon=True),
        claim_type="glass",
        documents=["RC", "PHOTOS", "REPAIR_ESTIMATE"],
        estimate_lines=[{"part": "Windshield", "part_type": "glass", "amount_inr": 2_000}],
    )
    assert body["status"] == "CUSTOMER_CONFIRMATION_PENDING"
    advisory = next(n for n in body["notifications"] if n["template"] == "NCB_ADVISORY")
    payload = json.loads(advisory["payload"])
    assert payload["payout_inr"] == 1_000
    assert payload["ncb_at_stake_inr"] == 3_700  # 20% x Rs 18,500


def test_reject_recommended_never_notifies_anyone(seeded):
    """B4 safeguard: the only rejection row says 'No automatic message' — the
    outbox holds just the ACK, and no template exists for REJECTED either."""
    expired = [p for p in POLICIES if p["end_date"] < RECENT]
    assert expired, "fixtures changed: no policy whose window has ended"
    body = _file(expired[0], incident_date="2026-12-11")
    assert body["status"] == "REJECT_RECOMMENDED"
    assert [n["template"] for n in body["notifications"]] == ["ACK"]
    confirmed = client().patch(
        f"/api/claims/{body['claim_id']}/status", json={"status": "REJECTED"}
    )
    assert confirmed.status_code == 200
    assert _templates(body["claim_id"]) == ["ACK"]  # still nothing automatic


def test_ops_status_entry_notifies_once_even_on_reentry(seeded):
    body = _file(_find_policy(zero_dep_addon=True, ncb_percent=0), documents=["RC", "PHOTOS"])
    claim_id = body["claim_id"]
    client().patch(f"/api/claims/{claim_id}/status", json={"status": "MANUAL_REVIEW"})
    client().patch(f"/api/claims/{claim_id}/status", json={"status": "DOCS_PENDING"})
    client().patch(f"/api/claims/{claim_id}/status", json={"status": "FAST_TRACK_APPROVED"})
    # DOCS_MISSING was emitted at filing (engine triage) and must NOT repeat
    # on re-entry; APPROVED rides the ops approval with the amount.
    assert _templates(claim_id) == ["ACK", "DOCS_MISSING", "APPROVED"]


# --- B5: S1 reminders -------------------------------------------------------------


def _docs_pending_claim() -> dict:
    return _file(_find_policy(zero_dep_addon=True, ncb_percent=0), documents=["RC", "PHOTOS"])


def _actions_for(actions: list[dict], claim_id: str) -> list[str]:
    return [a["action"] for a in actions if a["claim_id"] == claim_id]


def test_s1_reminder_boundary_exactly_72_hours(seeded):
    claim = _docs_pending_claim()
    t0 = client().get(f"/api/claims/{claim['claim_id']}").json()["status_updated_at"]

    assert _actions_for(_run_sla(_shift(t0, hours=71)), claim["claim_id"]) == []
    assert _actions_for(_run_sla(_shift(t0, hours=72)), claim["claim_id"]) == ["REMINDER_SENT"]

    outbox = [n for n in _outbox(claim["claim_id"]) if n["template"] == "REMINDER"]
    assert len(outbox) == 1
    assert outbox[0]["recipient"] == "CUSTOMER"
    assert outbox[0]["payload"]["reminder_number"] == 1
    detail = client().get(f"/api/claims/{claim['claim_id']}").json()
    reminder_events = [e for e in detail["events"] if e["kind"] == "REMINDER_SENT"]
    assert len(reminder_events) == 1 and reminder_events[0]["actor"] == "SYSTEM"


def test_s1_repeated_same_now_never_duplicates(seeded):
    claim = _docs_pending_claim()
    t0 = client().get(f"/api/claims/{claim['claim_id']}").json()["status_updated_at"]
    now = _shift(t0, hours=72)
    assert _actions_for(_run_sla(now), claim["claim_id"]) == ["REMINDER_SENT"]
    # globally empty: every rule — seed claims included — consumed its trigger
    assert _run_sla(now) == []
    assert len([n for n in _outbox(claim["claim_id"]) if n["template"] == "REMINDER"]) == 1


def test_s1_caps_at_three_reminders_then_s2_auto_closes_at_15_days(seeded):
    claim = _docs_pending_claim()
    claim_id = claim["claim_id"]
    t0 = client().get(f"/api/claims/{claim_id}").json()["status_updated_at"]

    for hours in (72, 144, 216):
        assert _actions_for(_run_sla(_shift(t0, hours=hours)), claim_id) == ["REMINDER_SENT"]
    assert len([n for n in _outbox(claim_id) if n["template"] == "REMINDER"]) == 3

    # fewer than 3 was the S1 gate; at 3 the fourth is refused, and the claim
    # is still DOCS_PENDING (reminders never move the SLA clock)
    assert _actions_for(_run_sla(_shift(t0, hours=288)), claim_id) == []
    assert client().get(f"/api/claims/{claim_id}").json()["status"] == "DOCS_PENDING"

    # S2 needs "at least 15 days since status_updated_at" — 14 days is short
    assert _actions_for(_run_sla(_shift(t0, days=14)), claim_id) == []
    assert _actions_for(_run_sla(_shift(t0, days=15)), claim_id) == ["AUTO_CLOSED"]

    detail = client().get(f"/api/claims/{claim_id}").json()
    assert detail["status"] == "AUTO_CLOSED"
    closed = [e for e in detail["events"] if e["to_status"] == "AUTO_CLOSED"]
    assert len(closed) == 1
    assert (closed[0]["actor"], closed[0]["kind"], closed[0]["from_status"]) == (
        "SYSTEM", "STATUS_CHANGED", "DOCS_PENDING",
    )
    assert _templates(claim_id)[-1] == "AUTO_CLOSED"  # after ACK, DOCS_MISSING, 3x REMINDER
    # a closed claim is inert: further runs do nothing to it
    assert _actions_for(_run_sla(_shift(t0, days=30)), claim_id) == []


# --- B5: S3 breaches ---------------------------------------------------------------


def _review_claim(status: str) -> dict:
    claim = _docs_pending_claim()
    moved = client().patch(f"/api/claims/{claim['claim_id']}/status", json={"status": status})
    assert moved.status_code == 200
    return moved.json()


def test_s3_breach_is_strictly_after_48_hours_and_sent_once_per_episode(seeded):
    detail = _review_claim("MANUAL_REVIEW")
    claim_id = detail["claim_id"]
    t1 = detail["status_updated_at"]

    assert _actions_for(_run_sla(_shift(t1, hours=48)), claim_id) == []  # "more than 48h"
    assert _actions_for(_run_sla(_shift(t1, hours=48, seconds=1)), claim_id) == ["SLA_BREACH"]

    breaches = [n for n in _outbox(claim_id) if n["template"] == "SLA_BREACH"]
    assert len(breaches) == 1
    assert breaches[0]["recipient"] == "OPS_LEAD"  # the only non-customer template
    assert breaches[0]["payload"]["status"] == "MANUAL_REVIEW"
    assert breaches[0]["payload"]["waiting_since"] == t1

    # same now again: no duplicate anywhere (seed review claims included)
    assert _run_sla(_shift(t1, hours=48, seconds=1)) == []
    assert len([n for n in _outbox(claim_id) if n["template"] == "SLA_BREACH"]) == 1

    # acting on the claim starts a new episode and re-arms the alert
    moved = client().patch(f"/api/claims/{claim_id}/status", json={"status": "SENIOR_REVIEW"})
    t2 = moved.json()["status_updated_at"]
    assert _actions_for(_run_sla(_shift(t2, hours=48, seconds=1)), claim_id) == ["SLA_BREACH"]
    assert len([n for n in _outbox(claim_id) if n["template"] == "SLA_BREACH"]) == 2


def test_s3_covers_senior_review_and_breach_events_are_audited(seeded):
    detail = _review_claim("SENIOR_REVIEW")
    claim_id = detail["claim_id"]
    assert _actions_for(_run_sla(_shift(detail["status_updated_at"], hours=49)), claim_id) == [
        "SLA_BREACH"
    ]
    events = client().get(f"/api/claims/{claim_id}").json()["events"]
    breach_events = [e for e in events if e["kind"] == "SLA_BREACH"]
    assert len(breach_events) == 1 and breach_events[0]["actor"] == "SYSTEM"


# --- contract and reset --------------------------------------------------------------


def test_run_sla_input_validation(seeded):
    assert client().post("/api/admin/run-sla", json={}).status_code == 422
    assert client().post("/api/admin/run-sla", json={"now": "not-a-date"}).status_code == 422
    # tz-aware values are rejected: the contract's clock is IST, no suffix
    assert (
        client().post("/api/admin/run-sla", json={"now": "2026-12-12T18:00:00+05:30"}).status_code
        == 422
    )


def test_reset_clears_the_outbox_and_counters(seeded):
    claim = _docs_pending_claim()
    t0 = client().get(f"/api/claims/{claim['claim_id']}").json()["status_updated_at"]
    _run_sla(_shift(t0, hours=72))
    assert _templates(claim["claim_id"]) == ["ACK", "DOCS_MISSING", "REMINDER"]

    assert client().post("/api/admin/reset").json()["status"] == "ok"
    # every seed claim is back with an empty outbox...
    assert _templates("CL-0101") == []
    # ...and the reminder clock is back at zero: a far-future now reminds the
    # seed DOCS_PENDING claims exactly once (not three times)
    actions = _run_sla("2026-12-20T18:00:00")
    reminders_for_0101 = [a for a in actions if a["claim_id"] == "CL-0101"]
    assert reminders_for_0101 == [{"claim_id": "CL-0101", "action": "REMINDER_SENT"}]


# --- S10: SLA deadlines on detail, customer NCB decision, scheduler config -------


def test_detail_exposes_sla_deadlines(seeded):
    """The ops desk renders server-computed deadlines — no SLA rules in the
    browser. DOCS_PENDING shows the S1 reminder clock; a review status shows
    the S3 breach clock; terminal/other statuses expose no SLA block."""
    pending = _docs_pending_claim()
    sla = client().get(f"/api/claims/{pending['claim_id']}").json()["sla"]
    assert sla["rule"] == "S1/S2"
    assert sla["reminders_sent"] == 0 and sla["reminder_limit"] == 3
    assert sla["auto_close_at"] is None

    moved = client().patch(
        f"/api/claims/{pending['claim_id']}/status", json={"status": "SENIOR_REVIEW"}
    ).json()
    review_sla = moved["sla"]
    assert review_sla["rule"] == "S3"
    assert review_sla["breach_at"] == _shift(moved["status_updated_at"], hours=48)
    assert review_sla["breach_alerted"] is False

    approved = _file(
        # a DIFFERENT policy: the pending claim above is also on MP-1001 with
        # the same incident date, so a second filing there would (correctly)
        # trip DUPLICATE_SUSPECTED -> MANUAL_REVIEW, which has an S3 block
        _find_policy(zero_dep_addon=False, ncb_percent=0),
        claim_type="glass",
        documents=["RC", "PHOTOS", "REPAIR_ESTIMATE"],
    )
    assert approved["status"] == "FAST_TRACK_APPROVED"
    assert client().get(f"/api/claims/{approved['claim_id']}").json()["sla"] is None


def test_customer_ncb_decision_proceed_and_withdraw(seeded):
    policy = _find_policy(ncb_percent=20, zero_dep_addon=True)
    body = _file(
        policy,
        claim_type="glass",
        documents=["RC", "PHOTOS", "REPAIR_ESTIMATE"],
        estimate_lines=[{"part": "Windshield", "part_type": "glass", "amount_inr": 2_000}],
    )
    assert body["status"] == "CUSTOMER_CONFIRMATION_PENDING"

    proceed = client().post(
        f"/api/claims/{body['claim_id']}/ncb-decision", json={"decision": "PROCEED"}
    )
    assert proceed.status_code == 200
    assert proceed.json()["status"] == "MANUAL_REVIEW"
    decision_event = proceed.json()["events"][-1]
    assert (decision_event["actor"], decision_event["from_status"]) == ("CUSTOMER", "CUSTOMER_CONFIRMATION_PENDING")

    # a second answer is refused: the advisory is answered once
    again = client().post(
        f"/api/claims/{body['claim_id']}/ncb-decision", json={"decision": "WITHDRAW"}
    )
    assert again.status_code == 409

    withdrawn = _file(
        policy,
        claim_type="glass",
        documents=["RC", "PHOTOS", "REPAIR_ESTIMATE"],
        # 4 days from the first filing's incident: outside the 3-day
        # duplicate window, inside the 7-day intimation limit
        incident_date="2026-12-06",
        estimate_lines=[{"part": "Windshield", "part_type": "glass", "amount_inr": 2_000}],
    )
    withdraw = client().post(
        f"/api/claims/{withdrawn['claim_id']}/ncb-decision", json={"decision": "WITHDRAW"}
    )
    assert withdraw.status_code == 200
    assert withdraw.json()["status"] == "REJECTED"
    assert "no-claim bonus is preserved" in withdraw.json()["events"][-1]["note"]


def test_customer_ncb_decision_guards(seeded):
    fast = _file(
        _find_policy(zero_dep_addon=True, ncb_percent=0),
        claim_type="glass",
        documents=["RC", "PHOTOS", "REPAIR_ESTIMATE"],
    )
    assert (
        client().post(f"/api/claims/{fast['claim_id']}/ncb-decision", json={"decision": "PROCEED"}).status_code
        == 409
    )
    assert (
        client().post("/api/claims/CL-NOPE/ncb-decision", json={"decision": "PROCEED"}).status_code
        == 404
    )
    body = _docs_pending_claim()
    assert (
        client().post(f"/api/claims/{body['claim_id']}/ncb-decision", json={"decision": "MAYBE"}).status_code
        == 422
    )


def test_sla_scheduler_is_config_gated(monkeypatch):
    from app.core.config import settings

    monkeypatch.delenv("SLA_SCHEDULER_ENABLED", raising=False)
    assert settings.sla_scheduler_enabled is False  # OFF by default: tests stay deterministic
    monkeypatch.setenv("SLA_SCHEDULER_ENABLED", "true")
    assert settings.sla_scheduler_enabled is True
    monkeypatch.setenv("SLA_SCHEDULER_SECONDS", "60")
    assert settings.sla_scheduler_seconds == 60
