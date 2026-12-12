"""Claims listing, detail and write operations (problem statement §3.1–3.2)."""
import re
from datetime import datetime

from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, or_, select

from app.db.models import Claim, ClaimDocument, ClaimEvent, EstimateLine, Garage, Policy
from app.domain import APPROVED_STATUSES, TERMINAL_STATUSES
from app.schemas import (
    ClaimCreateRequest,
    ClaimDetail,
    ClaimSummary,
    ClaimTriageResponse,
    EstimateUpdateRequest,
    NcbDecisionRequest,
    NoteCreateRequest,
    NotificationOut,
    PolicyFull,
    StatusUpdateRequest,
)
from app.services import notifications as notification_service
from app.services import sla as sla_engine
from app.services import triage as triage_engine
from app.services.payout import LineItem, PolicyTerms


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
        has_estimate=bool(claim.estimate_lines),
    )


def claim_detail(session: Session, claim: Claim) -> ClaimDetail:
    summary = claim_summary(session, claim).model_dump()
    summary["policy"] = PolicyFull.model_validate(claim.policy)
    breach_rows = [
        n for n in claim.notifications if n.template == "SLA_BREACH"
    ]
    return ClaimDetail(
        **summary,
        description=claim.description,
        documents=claim.documents,
        estimate_lines=claim.estimate_lines,
        events=claim.events,
        notifications=claim.notifications,
        sla=sla_engine.sla_deadlines(claim, breach_rows),
        damaged_parts=list(claim.damaged_parts or []),
        estimate_source=claim.estimate_source,
        estimate_updated_at=claim.estimate_updated_at,
        estimate_revisions=list(claim.estimate_revisions or []),
    )


def update_estimate(session: Session, claim_id: str, request: EstimateUpdateRequest) -> ClaimDetail:
    """Ops repair assessment (Level 3 sprint): replace the itemised estimate
    and re-run the SAME deterministic engine that triaged the claim at
    filing. Status, flags and payout are always fresh engine output persisted
    in one transaction — never recomputed here (DECISION_LOG #27 discipline).

    The facts are the claim's own (original reported_at, documents held,
    policy, garage); only the lines change. The claim is excluded from its
    own sibling list so the duplicate check compares it against OTHERS.
    """
    try:
        claim = _get_or_404(session, claim_id)
    except KeyError:
        raise LookupError(f"claim '{claim_id}' not found")

    # Finalised claims are closed history: an estimate change would silently
    # rewrite what was already paid or refused. A deliberate reopen goes
    # through the status change first (audited), never through this path.
    if claim.status in TERMINAL_STATUSES:
        raise ValueError("claim_finalised")

    policy = session.get(Policy, claim.policy_id)
    garage = session.get(Garage, claim.garage_id)
    if policy is None or garage is None:
        raise LookupError("claim references a missing policy or garage")

    provided = [doc.doc_type for doc in claim.documents if doc.provided]
    siblings = [
        row
        for row in _sibling_claims(session, policy)
        if row[0] != claim.claim_id  # never compare a claim with itself
    ]
    approved_prior = _approved_prior_count(session, policy)
    if claim.status in APPROVED_STATUSES:
        approved_prior -= 1  # the claim itself must not count as its own prior

    result = triage_engine.evaluate(
        triage_engine.ClaimFacts(
            claim_type=claim.claim_type,
            incident_date=claim.incident_date,
            reported_at=claim.reported_at,
            provided_documents=provided,
            estimate_lines=[
                LineItem(part=line.part, part_type=line.part_type, amount_inr=line.amount_inr)
                for line in request.lines
            ],
            garage_network=garage.network,
            policy=PolicyTerms(
                first_registration_date=policy.first_registration_date,
                idv_inr=policy.idv_inr,
                start_date=policy.start_date,
                end_date=policy.end_date,
                zero_dep_addon=policy.zero_dep_addon,
                ncb_percent=policy.ncb_percent,
                base_od_premium_inr=policy.base_od_premium_inr,
            ),
            approved_prior=approved_prior,
            sibling_claims=tuple(siblings),
        )
    )

    previous = claim.status
    now = _now()
    gross = sum(line.amount_inr for line in request.lines)
    # Revision log: every save appends a snapshot, so what the garage quoted
    # and what the engine decided at each point survives (assessment source,
    # timestamp, money) even after the lines themselves are replaced.
    revisions = list(claim.estimate_revisions or [])
    revisions.append(
        {
            "at": now,
            "source": request.source,
            "lines": len(request.lines),
            "gross_inr": gross,
            "payable_inr": result.payout_inr,
            "matched_rule": result.matched_rule,
            "note": (request.note or "").strip() or None,
        }
    )
    claim.estimate_revisions = revisions
    claim.estimate_source = request.source
    claim.estimate_updated_at = now
    for line in list(claim.estimate_lines):
        session.delete(line)
    for line in request.lines:
        session.add(EstimateLine(claim_id=claim.id, part=line.part, part_type=line.part_type, amount_inr=line.amount_inr))
    claim.status = result.status
    claim.flags = result.decision
    claim.estimated_payable_inr = result.payout_inr
    claim.status_updated_at = now
    session.add(
        ClaimEvent(
            claim_id=claim.id,
            actor="OPS",
            kind="ESTIMATE_UPDATED",
            from_status=previous,
            to_status=result.status,
            note=(request.note or "").strip()
            or f"Garage estimate recorded ({request.source}): {len(request.lines)} line(s), gross {gross} INR, engine re-run {result.matched_rule} -> payable {result.payout_inr} INR.",
            created_at=now,
        )
    )
    if result.status != previous:
        # entering a notified status informs the customer exactly like a
        # manual status change would (B4, same dedup)
        notification_service.notify_status_entry(session, claim, now=now)
    session.commit()
    # expire (not refresh): the lines collection must reload from the table,
    # or the caller would see the replaced rows' ghosts
    session.expire(claim)
    return claim_detail(session, claim)


def record_ncb_decision(session: Session, claim_id: str, request: NcbDecisionRequest) -> ClaimDetail:
    """The customer's answer to the R6 NCB advisory (customer decision
    workflow, Level 2). The decision is a HUMAN choice recorded as a
    CUSTOMER audit event — the engine never makes it:

    - PROCEED: the claim continues on its normal path (MANUAL_REVIEW);
    - WITHDRAW: the claim is closed (REJECTED) with the NCB preserved — the
      customer's own decision, not an automatic rejection.

    Only valid while the claim actually waits for the customer (409
    otherwise), so an advisory answered once stays answered.
    """
    try:
        claim = _get_or_404(session, claim_id)
    except KeyError:
        raise LookupError(f"claim '{claim_id}' not found")

    if claim.status != "CUSTOMER_CONFIRMATION_PENDING":
        raise ValueError("not_awaiting_confirmation")

    previous = claim.status
    now = _now()
    if request.decision == "PROCEED":
        claim.status = "MANUAL_REVIEW"
        note = "Customer reviewed the NCB advisory and chose to continue the claim."
    else:
        claim.status = "REJECTED"
        note = (
            "Customer withdrew the claim after the NCB advisory — "
            "their no-claim bonus is preserved."
        )
    claim.status_updated_at = now
    session.add(
        ClaimEvent(
            claim_id=claim.id,
            actor="CUSTOMER",
            kind="STATUS_CHANGED",
            from_status=previous,
            to_status=claim.status,
            note=note,
            created_at=now,
        )
    )
    # No B4 template exists for either outcome — nothing is sent; the change
    # itself is visible on the customer's tracking timeline.
    session.commit()
    session.refresh(claim)
    return claim_detail(session, claim)


def list_claims(
    session: Session,
    *,
    status: str | None = None,
    claim_type: str | None = None,
    policy_number: str | None = None,
    q: str | None = None,
    needs_estimate: bool | None = None,
    sort: str = "created_at",
    order: str = "desc",
    limit: int = 100,
    offset: int = 0,
) -> list[ClaimSummary]:
    """Queue query. Filters combine with AND; q searches claim id, policy
    number and vehicle registration (what an ops person actually has at hand).
    needs_estimate=True selects the garage-assessment worklist: claims with
    no estimate lines yet (repair costs deferred to the garage)."""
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
    if needs_estimate is not None:
        from sqlmodel import func

        line_count = (
            select(func.count(EstimateLine.id))
            .where(EstimateLine.claim_id == Claim.id)
            .correlate(Claim)
            .scalar_subquery()
        )
        if needs_estimate:
            statement = statement.where(line_count == 0)
        else:
            statement = statement.where(line_count > 0)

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


def _approved_prior_count(session: Session, policy: Policy) -> int:
    """M-5/B2: approved claims on this policy whose incident falls inside this
    policy year's window. The claim being triaged is never approved yet, and
    it is not inserted when this runs, so it cannot count itself."""
    rows = session.exec(
        select(Claim).where(
            Claim.policy_id == policy.id,
            Claim.status.in_(APPROVED_STATUSES),
            Claim.incident_date >= policy.start_date,
            Claim.incident_date <= policy.end_date,
        )
    ).all()
    return len(rows)


def _sibling_claims(session: Session, policy: Policy) -> list[tuple[str, str, str]]:
    """(claim_id, status, incident_date) of every other claim on this policy —
    the DUPLICATE_SUSPECTED evidence (B2); the claim_id makes the engine's
    reasoning cite exactly which claim it was compared against."""
    return [
        (claim_id, status, incident_date)
        for claim_id, status, incident_date in session.exec(
            select(Claim.claim_id, Claim.status, Claim.incident_date).where(
                Claim.policy_id == policy.id
            )
        ).all()
    ]


def create_claim(session: Session, request: ClaimCreateRequest) -> ClaimTriageResponse:
    """File a claim: policy must verify, garage must exist, then one
    transactional insert. B2 flags and B3 triage run inside the same
    transaction (Part C), so a claim never rests in SUBMITTED: it lands
    directly in its triaged status with the decision persisted and audited."""
    from app.services.policies import find_policy

    policy = find_policy(session, request.policy_number, request.vehicle_registration)
    if policy is None:
        raise LookupError("policy")
    garage = session.get(Garage, request.garage_id)
    if garage is None:
        raise LookupError("garage")

    now = _now()  # one clock read: the triage input and the persisted row must agree
    result = triage_engine.evaluate(
        triage_engine.ClaimFacts(
            claim_type=request.claim_type,
            incident_date=request.incident_date,
            reported_at=now,  # reported_at IS the filing moment (IST, no suffix)
            provided_documents=request.documents,
            estimate_lines=[
                LineItem(part=line.part, part_type=line.part_type, amount_inr=line.amount_inr)
                for line in request.estimate_lines
            ],
            garage_network=garage.network,
            policy=PolicyTerms(
                first_registration_date=policy.first_registration_date,
                idv_inr=policy.idv_inr,
                start_date=policy.start_date,
                end_date=policy.end_date,
                zero_dep_addon=policy.zero_dep_addon,
                ncb_percent=policy.ncb_percent,
                base_od_premium_inr=policy.base_od_premium_inr,
            ),
            approved_prior=_approved_prior_count(session, policy),
            sibling_claims=tuple(_sibling_claims(session, policy)),
        )
    )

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
            status=result.status,
            flags=result.decision,  # flags, matched rule, reasoning, payout breakdown
            estimated_payable_inr=result.payout_inr,
            damaged_parts=list(request.damaged_parts) if request.damaged_parts else None,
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
                to_status="SUBMITTED",  # the moment of entry; the engine moves it on
                note=None,
                created_at=now,
            )
        )
        session.add(
            ClaimEvent(
                claim_id=claim.id,
                actor="SYSTEM",
                kind="STATUS_CHANGED",
                from_status="SUBMITTED",
                to_status=result.status,
                note=result.decision["rule_outcome"],  # what the engine decided and why
                created_at=now,
            )
        )
        # B4 outbox rows ride the same transaction: ACK for any new claim,
        # plus the template for the triaged status (none for rejections).
        notification_service.notify_filing(session, claim, now=now)
        try:
            session.commit()
        except IntegrityError:
            session.rollback()  # concurrent claim id race: retry with a new id
            continue
        session.refresh(claim)
        return ClaimTriageResponse(
            claim_id=claim.claim_id,
            status=result.status,
            flags=result.flags,
            estimated_payable_inr=result.payout_inr,
            missing_documents=result.missing_documents,
            notifications=[
                NotificationOut.model_validate(n) for n in claim.notifications
            ],
        )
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
    # B4: entering a status with a defined template notifies the customer,
    # deduped per claim; REJECT_RECOMMENDED/REJECTED notify no one.
    notification_service.notify_status_entry(session, claim, now=now)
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
