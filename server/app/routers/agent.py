"""Stage 12 (Level 3) agent endpoints. The UI-free foundation: a future
customer chat drives these three calls. The human-in-control seam is
explicit — only `confirm` flips the flag `submit` (and the model's own
submit_claim tool) checks, and neither the model nor the HTTP client can
set it directly."""
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlmodel import Session

from app.core.config import settings
from app.db.session import get_session
from app.services import agent as agent_service

router = APIRouter(prefix="/api/agent", tags=["agent"])


class DraftRequest(BaseModel):
    """What the customer said, plus whatever the app already collected."""

    description: str = Field(min_length=1, max_length=4000)
    policy_number: str | None = Field(default=None, max_length=64)
    vehicle_registration: str | None = Field(default=None, max_length=32)


class ConfirmRequest(BaseModel):
    session_id: str = Field(min_length=8, max_length=64)


class SubmitRequest(BaseModel):
    session_id: str = Field(min_length=8, max_length=64)


def _guard_enabled() -> None:
    if not settings.llm_enabled:
        raise HTTPException(status_code=503, detail="The AI assistant is not configured on this server.")


@router.post("/draft")
def create_draft(request: DraftRequest, session: Session = Depends(get_session)):
    """Describe the incident in plain words; get a structured draft, what's
    missing, a rules-engine estimate and the full tool log."""
    _guard_enabled()
    try:
        return agent_service.run_draft(
            session,
            request.description,
            policy_number=request.policy_number or "",
            vehicle_registration=request.vehicle_registration or "",
        )
    except agent_service.AgentError as exc:
        raise HTTPException(status_code=503, detail=exc.message) from exc
    except Exception as exc:  # a model bug must read as a service hiccup, not a 500 trace
        raise HTTPException(
            status_code=502,
            detail="The AI assistant hit an unexpected problem. Please try again in a moment.",
        ) from exc


@router.post("/confirm")
def confirm_draft(request: ConfirmRequest):
    """The customer's explicit yes. Refuses while anything is still missing."""
    try:
        return agent_service.confirm(request.session_id)
    except agent_service.AgentError as exc:
        status = 404 if exc.code == "SESSION_NOT_FOUND" else 409
        raise HTTPException(status_code=status, detail=exc.message) from exc


@router.post("/submit")
def submit_draft(request: SubmitRequest, session: Session = Depends(get_session)):
    """File the confirmed draft through the same write path as the manual
    wizard. One-shot: the session is deleted on success."""
    try:
        return agent_service.submit_session(session, request.session_id)
    except agent_service.AgentError as exc:
        code = {"SESSION_NOT_FOUND": 404, "NOT_CONFIRMED": 409, "ALREADY_SUBMITTED": 409}.get(exc.code, 400)
        raise HTTPException(status_code=code, detail=exc.message) from exc
