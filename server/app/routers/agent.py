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
from app.services import ops_agent

router = APIRouter(prefix="/api/agent", tags=["agent"])


class Attachment(BaseModel):
    """A document the customer attached for the model to read (Gemini only).
    Bytes ride base64 through memory only — never persisted, never logged."""

    name: str = Field(min_length=1, max_length=120)
    mime: str = Field(min_length=3, max_length=64)
    data_b64: str = Field(min_length=1, max_length=7_000_000)  # ~5 MB binary


class DraftRequest(BaseModel):
    """What the customer said, plus whatever the app already collected."""

    description: str = Field(min_length=1, max_length=4000)
    policy_number: str | None = Field(default=None, max_length=64)
    vehicle_registration: str | None = Field(default=None, max_length=32)
    attachments: list[Attachment] = Field(default_factory=list, max_length=3)


class ConfirmRequest(BaseModel):
    session_id: str = Field(min_length=8, max_length=64)


class SubmitRequest(BaseModel):
    session_id: str = Field(min_length=8, max_length=64)


class FollowUpRequest(BaseModel):
    session_id: str = Field(min_length=8, max_length=64)
    message: str = Field(min_length=1, max_length=4000)
    attachments: list[Attachment] = Field(default_factory=list, max_length=3)


class DraftUpdateRequest(BaseModel):
    """Customer edits in the review card. Every field optional; the server
    re-validates exactly like the model path does."""

    description: str | None = Field(default=None, max_length=4000)
    claim_type: str | None = Field(default=None, max_length=16)
    incident_date: str | None = Field(default=None, max_length=10)
    garage_query: str | None = Field(default=None, max_length=120)
    documents: list[str] | None = None
    damaged_parts: list[str] | None = None


class OpsAskRequest(BaseModel):
    question: str = Field(min_length=1, max_length=4000)
    session_id: str | None = Field(default=None, max_length=64)
    claim_id: str | None = Field(default=None, max_length=16)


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
            attachments=[att.model_dump() for att in request.attachments],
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


@router.post("/draft/{session_id}/message")
def follow_up_draft(session_id: str, request: FollowUpRequest, session: Session = Depends(get_session)):
    """The customer answers the assistant's question; the same session and
    draft continue (the conversation's memory lives server-side)."""
    _guard_enabled()
    if request.session_id != session_id:
        raise HTTPException(status_code=400, detail="Session ID mismatch.")
    try:
        return agent_service.follow_up(
            session,
            session_id,
            request.message,
            attachments=[att.model_dump() for att in request.attachments],
        )
    except agent_service.AgentError as exc:
        code = {"SESSION_NOT_FOUND": 404, "ALREADY_SUBMITTED": 409, "EMPTY_MESSAGE": 422}.get(exc.code, 400)
        raise HTTPException(status_code=code, detail=exc.message) from exc


@router.patch("/draft/{session_id}")
def update_draft(session_id: str, request: DraftUpdateRequest, session: Session = Depends(get_session)):
    """The customer edits the draft before confirming — a human action, so
    no model is involved and nothing can silently become a fact."""
    patch = {k: v for k, v in request.model_dump().items() if v is not None}
    try:
        return agent_service.update_draft(session, session_id, patch)
    except agent_service.AgentError as exc:
        code = {"SESSION_NOT_FOUND": 404, "ALREADY_SUBMITTED": 409}.get(exc.code, 400)
        raise HTTPException(status_code=code, detail=exc.message) from exc


@router.post("/ops/ask")
def ops_ask(request: OpsAskRequest, session: Session = Depends(get_session)):
    """Ask ClaimDesk AI (ops): grounded, read-only answers with the tool log
    attached. No write tool exists; the assistant cannot change a claim."""
    _guard_enabled()
    try:
        return ops_agent.ask(session, request.question, request.session_id, claim_id=request.claim_id)
    except agent_service.AgentError as exc:
        code = {"SESSION_NOT_FOUND": 404, "EMPTY_MESSAGE": 422}.get(exc.code, 400)
        raise HTTPException(status_code=code, detail=exc.message) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=502,
            detail="The AI assistant hit an unexpected problem. Please try again in a moment.",
        ) from exc
