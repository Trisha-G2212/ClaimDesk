"""Claims listing and detail (problem statement §3.1 tracking, §3.2 ops desk)."""
from sqlmodel import Session, or_, select

from app.db.models import Claim, Policy
from app.schemas import ClaimDetail, ClaimSummary, PolicyFull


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
