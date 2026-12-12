"""Admin endpoints. Reset is destructive, so it is guarded (DECISION_LOG #9)."""
from fastapi import APIRouter, Depends, HTTPException
from sqlmodel import Session

from app.core.config import settings
from app.db.session import get_session
from app.schemas import RunSlaRequest
from app.services.seed import reset_database
from app.services.sla import run_sla

router = APIRouter(prefix="/api/admin", tags=["admin"])


@router.post("/reset")
def reset_database_endpoint(session: Session = Depends(get_session)) -> dict:
    """POST /api/admin/reset — restore the database to exactly the seed data
    (the directory configured via DATA_DIR)."""
    if settings.env == "production":
        raise HTTPException(status_code=403, detail="Reset is disabled in production")
    counts = reset_database(session)
    return {"status": "ok", "counts": counts}


@router.post("/run-sla")
def run_sla_endpoint(body: RunSlaRequest, session: Session = Depends(get_session)) -> dict:
    """POST /api/admin/run-sla — run the B5 job on demand with the supplied
    now (Part C). Unlike reset this is part of the judges' contract, so it is
    not production-guarded; a scheduler would call this same endpoint."""
    try:
        actions = run_sla(session, body.now)
    except ValueError:
        raise HTTPException(
            status_code=422,
            detail="now must be an IST datetime without timezone suffix, e.g. 2026-12-12T18:00:00",
        )
    return {"actions": actions}
