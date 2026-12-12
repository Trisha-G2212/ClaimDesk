"""Policy lookup for the filing flow (problem statement §3.1)."""
from sqlmodel import Session, func, select

from app.db.models import Policy
from app.schemas import PolicyVerifyResponse


def find_policy(
    session: Session, policy_number: str, vehicle_registration: str
) -> Policy | None:
    """Return the ORM policy only when BOTH identifiers match (filing
    requirement). Matching fails closed: an unknown number and a registration
    mismatch are indistinguishable to the caller, so a typo in one field never
    confirms the other (DECISION_LOG #12)."""
    statement = select(Policy).where(
        Policy.policy_number == policy_number.strip(),
        func.upper(Policy.vehicle_registration) == vehicle_registration.strip().upper(),
    )
    return session.exec(statement).first()


def verify_policy(
    session: Session, policy_number: str, vehicle_registration: str
) -> PolicyVerifyResponse | None:
    policy = find_policy(session, policy_number, vehicle_registration)
    return PolicyVerifyResponse.model_validate(policy) if policy else None
