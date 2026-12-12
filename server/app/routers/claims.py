"""Claims read endpoints (queue + detail). Write endpoints arrive in Stage 3."""
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlmodel import Session

from app.db.session import get_session
from app.schemas import (
    ClaimSortField,
    ClaimSortOrder,
    ClaimTypeFilter,
)
from app.services import claims as claim_service

router = APIRouter(prefix="/api/claims", tags=["claims"])


@router.get("")
def list_claims(
    status: str | None = Query(default=None, max_length=64),
    claim_type: ClaimTypeFilter | None = None,
    policy_number: str | None = Query(default=None, max_length=64),
    q: str | None = Query(default=None, max_length=100),
    sort: ClaimSortField = "created_at",
    order: ClaimSortOrder = "desc",
    limit: int = Query(default=100, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    session: Session = Depends(get_session),
):
    """Claims queue with the filters and sorting an ops person needs (§3.2)."""
    return claim_service.list_claims(
        session,
        status=status,
        claim_type=claim_type,
        policy_number=policy_number,
        q=q,
        sort=sort,
        order=order,
        limit=limit,
        offset=offset,
    )


@router.get("/{claim_id}")
def get_claim(claim_id: str, session: Session = Depends(get_session)):
    """Full claim detail: policy, vehicle, documents, estimate, history (§3.2)."""
    claim = claim_service.get_claim(session, claim_id)
    if claim is None:
        raise HTTPException(status_code=404, detail=f"Claim '{claim_id}' not found.")
    return claim_service.claim_detail(session, claim)
