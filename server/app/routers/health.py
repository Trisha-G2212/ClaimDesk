"""Liveness endpoint used by both frontends and (from Level 2) the judges' setup."""
from fastapi import APIRouter

from app.core.config import settings

router = APIRouter(tags=["health"])


@router.get("/api/health")
def health() -> dict:
    """Report that the backend is up and which environment it is running in."""
    return {"status": "ok", "service": "claimdesk-backend", "env": settings.env}
