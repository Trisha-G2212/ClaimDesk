"""Garage endpoints."""
from fastapi import APIRouter, Depends, Query
from sqlmodel import Session

from app.db.session import get_session
from app.services import garages as garage_service

router = APIRouter(prefix="/api/garages", tags=["garages"])


@router.get("")
def list_garages(
    network: bool | None = Query(default=None, description="Filter by network membership"),
    session: Session = Depends(get_session),
):
    """Garage list with network membership (cashless eligibility, M-8)."""
    return garage_service.list_garages(session, network=network)
