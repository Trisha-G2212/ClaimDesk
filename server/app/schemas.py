"""Read-side request/response schemas.

Response shapes deliberately exclude internal surrogate keys (numeric ids,
foreign-key columns): claims are identified by claim_id, policies by
policy_number, garages by id+name/city in list contexts.
"""
from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.domain import DOC_TYPES, PART_TYPES, REQUIRED_DOCS_BY_TYPE


class PolicyVerifyRequest(BaseModel):
    """Level 1 filing requirement: policy number AND vehicle registration."""

    policy_number: str = Field(min_length=1)
    vehicle_registration: str = Field(min_length=1)


class PolicyVerifyResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    policy_number: str
    vehicle_registration: str
    make: str
    model: str
    first_registration_date: str
    idv_inr: int
    start_date: str
    end_date: str
    zero_dep_addon: bool
    ncb_percent: int
    base_od_premium_inr: int


class GarageOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    city: str
    network: bool


class PolicyBrief(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    policy_number: str
    vehicle_registration: str
    make: str
    model: str


class PolicyFull(BaseModel):
    """Policy context on claim detail (ops needs the coverage numbers)."""

    model_config = ConfigDict(from_attributes=True)

    policy_number: str
    vehicle_registration: str
    make: str
    model: str
    first_registration_date: str
    idv_inr: int
    start_date: str
    end_date: str
    zero_dep_addon: bool
    ncb_percent: int
    base_od_premium_inr: int


class GarageBrief(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    name: str
    city: str
    network: bool


class DocumentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    doc_type: str
    provided: bool


class EstimateLineOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    part: str
    part_type: str
    amount_inr: int


class ClaimEventOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    actor: str
    kind: str
    from_status: Optional[str] = None
    to_status: Optional[str] = None
    note: Optional[str] = None
    created_at: str


class NotificationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    template: str
    recipient: str
    payload: Optional[str] = None
    created_at: str
    sent_at: Optional[str] = None


class ClaimSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    claim_id: str
    claim_type: str
    incident_date: str
    reported_at: str
    status: str
    estimated_payable_inr: Optional[int] = None
    flags: Optional[dict] = None
    created_at: str
    status_updated_at: str
    policy: PolicyBrief
    garage: GarageBrief
    # Queue worklist aid: has any itemised estimate been recorded yet?
    has_estimate: bool = False


class ClaimDetail(ClaimSummary):
    description: str
    policy: PolicyFull  # widened policy block on detail
    documents: list[DocumentOut]
    estimate_lines: list[EstimateLineOut]
    events: list[ClaimEventOut]
    notifications: list[NotificationOut]
    sla: Optional[dict] = None  # B5 deadlines for the ops desk (computed server-side)
    damaged_parts: list[str] = []
    estimate_source: Optional[str] = None
    estimate_updated_at: Optional[str] = None
    estimate_revisions: list[dict] = []


ClaimTypeFilter = Literal["accident", "theft", "flood", "glass"]
ClaimSortField = Literal["created_at", "incident_date", "status", "claim_id"]
ClaimSortOrder = Literal["asc", "desc"]


# --- Stage 3: write-side schemas ------------------------------------------------

class EstimateLineIn(BaseModel):
    """One estimate line from the customer or the garage (M-4 part types)."""

    part: str = Field(min_length=1, max_length=120)
    part_type: str = Field(min_length=1, max_length=20)
    amount_inr: int = Field(gt=0, description="Whole rupees")

    @field_validator("part_type")
    @classmethod
    def _known_part_type(cls, value: str) -> str:
        value = value.strip().lower()
        if value not in PART_TYPES:
            raise ValueError(f"part_type must be one of: {', '.join(PART_TYPES)}")
        return value


class ClaimCreateRequest(BaseModel):
    """Filing payload (problem statement §3.1).

    estimate_lines may be empty — the garage can add them later (§3.1 'or let
    the garage add them', DECISION_LOG #4).
    """

    policy_number: str = Field(min_length=1, max_length=64)
    vehicle_registration: str = Field(min_length=1, max_length=32)
    claim_type: ClaimTypeFilter
    incident_date: str = Field(description="YYYY-MM-DD")
    description: str = Field(min_length=1, max_length=4000)
    garage_id: int
    documents: list[str] = Field(default_factory=list, description="Doc types the customer already holds")
    estimate_lines: list[EstimateLineIn] = Field(default_factory=list)
    # Damaged component NAMES the customer/AI reported (never costs).
    damaged_parts: list[str] = Field(default_factory=list)

    @field_validator("incident_date")
    @classmethod
    def _valid_date(cls, value: str) -> str:
        try:
            from datetime import date

            return date.fromisoformat(value).isoformat()
        except ValueError:
            raise ValueError("incident_date must be a valid YYYY-MM-DD date")

    @field_validator("documents")
    @classmethod
    def _known_doc_types(cls, value: list[str]) -> list[str]:
        cleaned = [v.strip().upper() for v in value]
        unknown = [v for v in cleaned if v not in DOC_TYPES]
        if unknown:
            raise ValueError(f"unknown document types: {', '.join(sorted(set(unknown)))}")
        return cleaned

    def document_slots(self) -> list[dict]:
        """Doc rows to persist: B1-required types for this claim type plus
        anything extra the customer holds; provided = held by customer."""
        required = REQUIRED_DOCS_BY_TYPE[self.claim_type]
        slots = {doc: doc in set(self.documents) for doc in required}
        for doc in self.documents:
            slots.setdefault(doc, True)
        return [{"doc_type": doc, "provided": held} for doc, held in slots.items()]


class ClaimTriageResponse(BaseModel):
    """POST /api/claims response — Part C contract, exact field names:

    {"claim_id", "status", "flags", "estimated_payable_inr",
     "missing_documents", "notifications"}
    """

    claim_id: str
    status: str
    flags: list[str]
    estimated_payable_inr: int
    missing_documents: list[str]
    notifications: list[NotificationOut] = []  # the B4 outbox rows written for this claim


class RunSlaRequest(BaseModel):
    """POST /api/admin/run-sla body (Part C): the IST wall-clock to run the
    B5 job with — no timezone suffix."""

    now: str = Field(min_length=1, description="e.g. 2026-12-12T18:00:00")


class NcbDecisionRequest(BaseModel):
    """The customer's answer to the R6 NCB advisory (no Part C field exists
    for it, so the vocabulary stays minimal and explicit)."""

    decision: Literal["PROCEED", "WITHDRAW"]


class StatusUpdateRequest(BaseModel):
    """Ops status change (§3.2). Vocabulary = STATUS_VALUES from the rules."""

    status: str = Field(min_length=1, max_length=64)
    note: str | None = Field(default=None, max_length=2000)

    @field_validator("status")
    @classmethod
    def _known_status(cls, value: str) -> str:
        value = value.strip().upper()
        from app.domain import STATUS_VALUES

        if value not in STATUS_VALUES:
            raise ValueError(f"status must be one of: {', '.join(STATUS_VALUES)}")
        return value


class NoteCreateRequest(BaseModel):
    """Ops note (§3.2). Notes never change the status or the SLA clock."""

    note: str = Field(min_length=1, max_length=2000)


class EstimateUpdateRequest(BaseModel):
    """Ops repair assessment (Level 3): the handler's itemised estimate.

    Replaces the claim's lines wholesale and re-runs the deterministic
    engine — the API never computes money itself (DECISION_LOG #27)."""

    lines: list[EstimateLineIn] = Field(default_factory=list)
    note: str | None = Field(default=None, max_length=2000)
    source: str = Field(default="garage_manual", max_length=32)
