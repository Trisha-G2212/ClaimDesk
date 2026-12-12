"""Admin endpoints. Reset is destructive, so it is guarded (DECISION_LOG #9)."""
from fastapi import APIRouter, Depends, HTTPException
from sqlmodel import Session

from app.core.config import settings
from app.db.session import get_session
from app.services.seed import reset_database

router = APIRouter(prefix="/api/admin", tags=["admin"])


@router.post("/reset")
def reset_database_endpoint(session: Session = Depends(get_session)) -> dict:
    """POST /api/admin/reset — restore the database to exactly the seed data
    (the directory configured via DATA_DIR)."""
    if settings.env == "production":
        raise HTTPException(status_code=403, detail="Reset is disabled in production")
    counts = reset_database(session)
    return {"status": "ok", "counts": counts}
