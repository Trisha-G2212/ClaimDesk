"""Liveness endpoint used by both frontends and (from Level 2) the judges' setup."""
from fastapi import APIRouter
from fastapi.responses import RedirectResponse

from app.core.config import settings

router = APIRouter(tags=["health"])


@router.get("/api/health")
def health() -> dict:
    """Report that the backend is up and which environment it is running in."""
    return {"status": "ok", "service": "claimdesk-backend", "env": settings.env}


@router.get("/health", include_in_schema=False)
def health_alias() -> dict:
    """Un-prefixed alias kept for external monitors that poll /health."""
    return health()


@router.get("/", include_in_schema=False)
def root() -> RedirectResponse:
    """Land browsers on the interactive API docs instead of a 404."""
    return RedirectResponse(url="/docs")

