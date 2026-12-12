"""Claims endpoints: queue + detail reads (Stage 2), writes (Stage 3)."""
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlmodel import Session

from app.db.session import get_session
from app.schemas import (
    ClaimCreateRequest,
    ClaimSortField,
    ClaimSortOrder,
    ClaimTypeFilter,
    EstimateUpdateRequest,
    NcbDecisionRequest,
    NoteCreateRequest,
    StatusUpdateRequest,
)
from app.services import claims as claim_service

router = APIRouter(prefix="/api/claims", tags=["claims"])


@router.get("")
def list_claims(
    status: str | None = Query(default=None, max_length=64),
    claim_type: ClaimTypeFilter | None = None,
    policy_number: str | None = Query(default=None, max_length=64),
    q: str | None = Query(default=None, max_length=100),
    needs_estimate: bool | None = Query(default=None),
    sort: ClaimSortField = "created_at",
    order: ClaimSortOrder = "desc",
    limit: int = Query(default=100, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    session: Session = Depends(get_session),
):
    """Claims queue with the filters and sorting an ops person needs (§3.2).
    needs_estimate=true is the garage-assessment worklist."""
    return claim_service.list_claims(
        session,
        status=status,
        claim_type=claim_type,
        policy_number=policy_number,
        q=q,
        needs_estimate=needs_estimate,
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


@router.post("", status_code=201)
def create_claim(body: ClaimCreateRequest, session: Session = Depends(get_session)):
    """File a claim (§3.1). Policy number + registration must verify; the
    garage must exist; estimate lines may be empty (garage adds them later).
    Everything — claim, document slots, estimate lines, opening FILED event —
    is written in one transaction; invalid input persists nothing."""
    try:
        return claim_service.create_claim(session, body)
    except LookupError as exc:
        if str(exc) == "policy":
            raise HTTPException(
                status_code=404,
                detail="No policy found for that policy number and vehicle registration combination.",
            )
        raise HTTPException(status_code=404, detail="Garage not found.")


@router.patch("/{claim_id}/status")
def change_status(
    claim_id: str, body: StatusUpdateRequest, session: Session = Depends(get_session)
):
    """Ops status change (§3.2), recorded in the audit trail. 409 if the
    claim already carries the requested status."""
    try:
        return claim_service.change_status(session, claim_id, body)
    except LookupError:
        raise HTTPException(status_code=404, detail=f"Claim '{claim_id}' not found.")


@router.post("/{claim_id}/notes")
def add_note(claim_id: str, body: NoteCreateRequest, session: Session = Depends(get_session)):
    """Ops note (§3.2), appended to the same audit trail without touching
    the status or the SLA clock."""
    try:
        return claim_service.add_note(session, claim_id, body)
    except LookupError:
        raise HTTPException(status_code=404, detail=f"Claim '{claim_id}' not found.")


@router.patch("/{claim_id}/estimate")
def update_estimate(claim_id: str, body: EstimateUpdateRequest, session: Session = Depends(get_session)):
    """Ops repair assessment (Level 3): replace the itemised estimate; the
    deterministic engine re-triages the claim and the new payout/status are
    persisted and audited. Customer portal sees the update on next read."""
    try:
        return claim_service.update_estimate(session, claim_id, body)
    except LookupError:
        raise HTTPException(status_code=404, detail=f"Claim '{claim_id}' not found.")
    except ValueError as exc:
        if str(exc) == "claim_finalised":
            raise HTTPException(
                status_code=409,
                detail="This claim is finalised (settled, rejected or auto-closed). Reopen it via a status change first.",
            ) from exc
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.post("/{claim_id}/ncb-decision")
def record_ncb_decision(
    claim_id: str, body: NcbDecisionRequest, session: Session = Depends(get_session)
):
    """The customer's answer to the R6 NCB advisory. PROCEED continues the
    claim on its normal path; WITHDRAW closes it with the NCB preserved.
    409 when the claim is not awaiting the customer's confirmation."""
    try:
        return claim_service.record_ncb_decision(session, claim_id, body)
    except LookupError:
        raise HTTPException(status_code=404, detail=f"Claim '{claim_id}' not found.")
    except ValueError:
        raise HTTPException(
            status_code=409,
            detail="This claim is not waiting for a customer decision.",
        )
