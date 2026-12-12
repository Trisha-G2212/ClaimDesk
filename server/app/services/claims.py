"""Claims listing, detail and write operations (problem statement §3.1–3.2)."""
import re
from datetime import datetime

from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, or_, select

from app.db.models import Claim, ClaimDocument, ClaimEvent, EstimateLine, Garage, Policy
from app.schemas import (
    ClaimCreateRequest,
    ClaimDetail,
    ClaimSummary,
    NoteCreateRequest,
    PolicyFull,
    StatusUpdateRequest,
)


def get_claim(session: Session, claim_id: str) -> Claim | None:
    """Fetch a claim by its public claim_id (not the surrogate key)."""
    return session.exec(select(Claim).where(Claim.claim_id == claim_id)).first()


def claim_summary(session: Session, claim: Claim) -> ClaimSummary:
    return ClaimSummary(
        **{
            f: getattr(claim, f)
            for f in (
                "claim_id", "claim_type", "incident_date", "reported_at", "status",
                "estimated_payable_inr", "flags", "created_at", "status_updated_at",
            )
        },
        policy=claim.policy,
        garage=claim.garage,
    )


def claim_detail(session: Session, claim: Claim) -> ClaimDetail:
    summary = claim_summary(session, claim).model_dump()
    summary["policy"] = PolicyFull.model_validate(claim.policy)
    return ClaimDetail(
        **summary,
        description=claim.description,
        documents=claim.documents,
        estimate_lines=claim.estimate_lines,
        events=claim.events,
        notifications=claim.notifications,
    )


def list_claims(
    session: Session,
    *,
    status: str | None = None,
    claim_type: str | None = None,
    policy_number: str | None = None,
    q: str | None = None,
    sort: str = "created_at",
    order: str = "desc",
    limit: int = 100,
    offset: int = 0,
) -> list[ClaimSummary]:
    """Queue query. Filters combine with AND; q searches claim id, policy
    number and vehicle registration (what an ops person actually has at hand)."""
    statement = select(Claim).join(Policy)
    if status:
        statement = statement.where(Claim.status == status)
    if claim_type:
        statement = statement.where(Claim.claim_type == claim_type)
    if policy_number:
        statement = statement.where(Policy.policy_number == policy_number)
    if q:
        needle = f"%{q.strip()}%"
        statement = statement.where(
            or_(
                Claim.claim_id.ilike(needle),
                Policy.policy_number.ilike(needle),
                Policy.vehicle_registration.ilike(needle),
            )
        )

    sort_column = {
        "created_at": Claim.created_at,
        "incident_date": Claim.incident_date,
        "status": Claim.status,
        "claim_id": Claim.claim_id,
    }[sort]
    statement = statement.order_by(
        sort_column.desc() if order == "desc" else sort_column.asc()
    )
    statement = statement.offset(offset).limit(limit)

    return [claim_summary(session, c) for c in session.exec(statement).all()]


# --- Stage 3: write operations ---------------------------------------------------
# Every mutation appends a ClaimEvent (audit trail = customer timeline) and
# commits exactly once, so invalid requests can never leave partial records.

_CLAIM_ID_PATTERN = re.compile(r"^CL-(\d+)$")


def _now() -> str:
    """Current local (IST) time, no timezone suffix — Part C convention."""
    return datetime.now().isoformat(timespec="seconds")


def _next_claim_id(session: Session) -> str:
    """Next free CL-number, computed from the database (never hard-coded).

    Zero-pads to at least 4 digits and retries if a concurrent insert wins
    the race."""
    existing = session.exec(select(Claim.claim_id)).all()
    highest = 0
    for claim_id in existing:
        match = _CLAIM_ID_PATTERN.match(claim_id)
        if match:
            highest = max(highest, int(match.group(1)))
    return f"CL-{highest + 1:04d}"


def _get_or_404(session: Session, claim_id: str) -> Claim:
    claim = get_claim(session, claim_id)
    if claim is None:
        raise KeyError(claim_id)
    return claim


def create_claim(session: Session, request: ClaimCreateRequest) -> ClaimDetail:
    """File a claim: policy must verify, garage must exist, then one
    transactional insert with the opening FILED event. Validation happens
    before any write; a bad reference aborts with nothing persisted."""
    from app.services.policies import find_policy

    policy = find_policy(session, request.policy_number, request.vehicle_registration)
    if policy is None:
        raise LookupError("policy")
    garage = session.get(Garage, request.garage_id)
    if garage is None:
        raise LookupError("garage")

    now = _now()
    for attempt in range(3):
        claim = Claim(
            claim_id=_next_claim_id(session),
            policy_id=policy.id,
            garage_id=garage.id,
            claim_type=request.claim_type,
            incident_date=request.incident_date,
            reported_at=now,
            description=request.description.strip(),
            status="SUBMITTED",  # provisional pre-triage state (DECISION_LOG #11)
            created_at=now,
            status_updated_at=now,
        )
        session.add(claim)
        session.flush()
        for slot in request.document_slots():
            session.add(ClaimDocument(claim_id=claim.id, **slot))
        for line in request.estimate_lines:
            session.add(
                EstimateLine(
                    claim_id=claim.id,
                    part=line.part.strip(),
                    part_type=line.part_type,
                    amount_inr=line.amount_inr,
                )
            )
        session.add(
            ClaimEvent(
                claim_id=claim.id,
                actor="CUSTOMER",
                kind="FILED",
                to_status="SUBMITTED",
                note=None,
                created_at=now,
            )
        )
        try:
            session.commit()
        except IntegrityError:
            session.rollback()  # concurrent claim id race: retry with a new id
            continue
        session.refresh(claim)
        return claim_detail(session, claim)
    raise RuntimeError("could not allocate a unique claim id")


def change_status(session: Session, claim_id: str, request: StatusUpdateRequest) -> ClaimDetail:
    """Ops status change (§3.2): any rule-named status, always audited.

    Transition restrictions are deliberately not enforced (DECISION_LOG #5,
    provisional). Notes attached to a change ride the STATUS_CHANGED event.
    """
    try:
        claim = _get_or_404(session, claim_id)
    except KeyError:
        raise LookupError(f"claim '{claim_id}' not found")

    previous = claim.status
    if request.status == previous:
        from fastapi import HTTPException

        raise HTTPException(status_code=409, detail=f"Claim is already in status {previous}.")
    now = _now()
    claim.status = request.status
    claim.status_updated_at = now
    session.add(
        ClaimEvent(
            claim_id=claim.id,
            actor="OPS",
            kind="STATUS_CHANGED",
            from_status=previous,
            to_status=request.status,
            note=request.note,
            created_at=now,
        )
    )
    session.commit()
    session.refresh(claim)
    return claim_detail(session, claim)


def add_note(session: Session, claim_id: str, request: NoteCreateRequest) -> ClaimDetail:
    """Ops note (§3.2): appended to the same audit trail; never changes the
    status and never resets status_updated_at (the Level 2 SLA clock, B5)."""
    try:
        claim = _get_or_404(session, claim_id)
    except KeyError:
        raise LookupError(f"claim '{claim_id}' not found")

    session.add(
        ClaimEvent(
            claim_id=claim.id,
            actor="OPS",
            kind="NOTE",
            note=request.note.strip(),
            created_at=_now(),
        )
    )
    session.commit()
    session.refresh(claim)
    return claim_detail(session, claim)
