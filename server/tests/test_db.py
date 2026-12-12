"""Stage 1 database tests: schema, fixtures, idempotency, persistence, reset."""
import pytest
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, select

from app.db import session as db_session
from app.db.models import Claim, ClaimDocument, ClaimEvent, EstimateLine, Garage, Policy
from app.services.seed import reset_database, seed_if_empty

EXPECTED = {"policies": 12, "garages": 8, "claims": 13}


def _counts(session: Session) -> dict:
    return {
        "policies": len(session.exec(select(Policy)).all()),
        "garages": len(session.exec(select(Garage)).all()),
        "claims": len(session.exec(select(Claim)).all()),
        "estimate_lines": len(session.exec(select(EstimateLine)).all()),
        "documents": len(session.exec(select(ClaimDocument)).all()),
        "events": len(session.exec(select(ClaimEvent)).all()),
    }


def _statuses(session: Session) -> list[str]:
    return sorted(c.status for c in session.exec(select(Claim)).all())


def test_seed_loads_fixture_counts(session, seeded):
    assert seeded["seeded"] is True
    counts = _counts(session)
    for key, expected in EXPECTED.items():
        assert counts[key] == expected, counts
    assert counts["events"] >= EXPECTED["claims"]  # every claim has history
    assert counts["documents"] > 0
    assert seeded["events"] == counts["events"]


def test_seed_is_idempotent(session, seeded):
    before = _counts(session)
    again = seed_if_empty(session)
    assert again["seeded"] is False
    assert _counts(session) == before


def test_relationships_resolve(session, seeded):
    for claim in session.exec(select(Claim)).all():
        assert claim.policy.policy_number.startswith("MP-")
        assert claim.garage.city
        assert len(claim.events) >= 1
        for line in claim.estimate_lines:
            assert line.amount_inr > 0
        for doc in claim.documents:
            assert doc.doc_type
    policy = session.exec(select(Policy)).first()
    assert policy.claims  # back reference works
    garage = session.exec(select(Garage)).first()
    assert garage.claims


def test_unique_identifiers_are_enforced(session, seeded):
    session.add(
        Policy(
            policy_number="MP-1001",  # duplicate number, distinct registration
            vehicle_registration="PB99ZZ0001",
            make="X",
            model="Y",
            first_registration_date="2020-01-01",
            idv_inr=100000,
            start_date="2026-01-01",
            end_date="2026-12-31",
            zero_dep_addon=False,
            ncb_percent=0,
            base_od_premium_inr=5000,
        )
    )
    with pytest.raises(IntegrityError):
        session.commit()
    session.rollback()

    policy = session.exec(select(Policy)).first()
    garage = session.exec(select(Garage)).first()
    existing = session.exec(select(Claim)).first()
    session.add(
        Claim(
            claim_id=existing.claim_id,  # duplicate claim id
            policy_id=policy.id,
            garage_id=garage.id,
            claim_type="accident",
            incident_date="2026-12-01",
            reported_at="2026-12-01T10:00:00",
            description="duplicate id check",
            status="DOCS_PENDING",
            created_at="2026-12-01T10:00:00",
            status_updated_at="2026-12-01T10:00:00",
        )
    )
    with pytest.raises(IntegrityError):
        session.commit()
    session.rollback()


def test_changes_persist_across_restart(engine, seeded):
    with Session(engine) as s:
        claim = s.exec(select(Claim)).first()
        claim_id, original = claim.id, claim.status
        events_before = len(s.exec(select(ClaimEvent).where(ClaimEvent.claim_id == claim_id)).all())
        claim.status = "APPROVED"
        s.add(
            ClaimEvent(
                claim_id=claim_id,
                actor="OPS",
                kind="STATUS_CHANGED",
                from_status=original,
                to_status="APPROVED",
                note="persistence check",
                created_at="2026-12-12T10:00:00",
            )
        )
        s.commit()

    db_session.reset_engine_cache()  # simulate a backend restart

    with Session(db_session.get_engine()) as s2:
        reloaded = s2.get(Claim, claim_id)
        assert reloaded.status == "APPROVED"
        assert (
            len(s2.exec(select(ClaimEvent).where(ClaimEvent.claim_id == claim_id)).all())
            == events_before + 1
        )


def test_reset_restores_exact_seed_state(engine, seeded):
    with Session(engine) as s:
        baseline_counts, baseline_statuses = _counts(s), _statuses(s)
        claim = s.exec(select(Claim)).first()
        claim.status = "APPROVED"
        s.add(
            ClaimEvent(
                claim_id=claim.id, actor="OPS", kind="NOTE", note="drift",
                created_at="2026-12-12T10:00:00",
            )
        )
        s.commit()
        assert _counts(s)["events"] == baseline_counts["events"] + 1

        reset_database(s)

        assert _counts(s) == baseline_counts
        assert _statuses(s) == baseline_statuses


def test_engine_fields_stay_null_before_level_2(session, seeded):
    """Only human-decided claims (APPROVED/SETTLED) may carry a payable amount."""
    for claim in session.exec(select(Claim)).all():
        if claim.status in ("APPROVED", "SETTLED"):
            continue
        assert claim.estimated_payable_inr is None, claim.claim_id
        assert claim.flags is None, claim.claim_id
