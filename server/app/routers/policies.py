"""Policy endpoints."""
from fastapi import APIRouter, Depends, HTTPException
from sqlmodel import Session

from app.db.session import get_session
from app.schemas import PolicyVerifyRequest, PolicyVerifyResponse
from app.services import policies as policy_service

router = APIRouter(prefix="/api/policies", tags=["policies"])


@router.post("/verify")
def verify_policy(body: PolicyVerifyRequest, session: Session = Depends(get_session)):
    """Verify a policy by number + vehicle registration (filing step 1).

    404 covers both "unknown policy" and "registration mismatch" — see
    DECISION_LOG #12.
    """
    policy = policy_service.verify_policy(
        session, body.policy_number, body.vehicle_registration
    )
    if policy is None:
        raise HTTPException(
            status_code=404,
            detail="No policy found for that policy number and vehicle registration combination.",
        )
    return policy
