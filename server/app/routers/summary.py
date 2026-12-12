"""Read-only aggregates for the ops command centre (Stage 11)."""
from fastapi import APIRouter, Depends
from sqlmodel import Session

from app.db.session import get_session
from app.services import stats as stats_service

router = APIRouter(prefix="/api/summary", tags=["summary"])


@router.get("")
def ops_summary(session: Session = Depends(get_session)):
    """Dashboard counts and chart data, computed live from the claims tables.

    Deliberately server-side: the ops UI renders these numbers as-is, keeping
    every bit of business arithmetic on the server (DECISION_LOG #27)."""
    return stats_service.ops_summary(session)
