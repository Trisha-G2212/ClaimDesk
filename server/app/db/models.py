"""SQLModel schema for ClaimDesk (Stage 1).

Storage conventions (DECISION_LOG.md #8):
- money is integer rupees only — the rules round to the nearest rupee;
- timestamps are IST ISO-8601 strings without timezone suffix (Part C);
- flags / estimated_payable_inr stay nullable until the Level 2 engine runs.
"""
from typing import Optional

from sqlalchemy import JSON, Column, UniqueConstraint
from sqlmodel import Field, Relationship, SQLModel


class Policy(SQLModel, table=True):
    """One motor policy. Fields map to rules M-2..M-9; identified by
    policy number + vehicle registration (Level 1 filing requirement)."""

    __tablename__ = "policies"

    id: Optional[int] = Field(default=None, primary_key=True)
    policy_number: str = Field(index=True, unique=True)
    vehicle_registration: str = Field(index=True, unique=True)
    make: str
    model: str
    first_registration_date: str  # YYYY-MM-DD; drives M-4 metal depreciation
    idv_inr: int  # M-2: max payout for the car in a policy year
    start_date: str  # M-7: incident must fall inside this window
    end_date: str
    zero_dep_addon: bool = False  # M-5
    ncb_percent: int = 0  # M-9
    base_od_premium_inr: int = 0  # M-9: NCB-at-stake base

    claims: list["Claim"] = Relationship(back_populates="policy")


class Garage(SQLModel, table=True):
    """Repair garage. network=True means cashless eligible (M-8)."""

    __tablename__ = "garages"
    __table_args__ = (UniqueConstraint("name", "city", name="uq_garage_name_city"),)

    id: Optional[int] = Field(default=None, primary_key=True)
    name: str = Field(index=True)
    city: str
    network: bool

    claims: list["Claim"] = Relationship(back_populates="garage")


class Claim(SQLModel, table=True):
    """A filed claim. flags / estimated_payable_inr are filled by the Level 2
    engine (B2/B3) and stay NULL until then — no migration later."""

    __tablename__ = "claims"

    id: Optional[int] = Field(default=None, primary_key=True)
    claim_id: str = Field(index=True, unique=True)
    policy_id: int = Field(foreign_key="policies.id", index=True)
    garage_id: int = Field(foreign_key="garages.id", index=True)
    claim_type: str = Field(index=True)  # accident | theft | flood | glass (B1)
    incident_date: str
    reported_at: str
    description: str
    status: str = Field(index=True)
    flags: Optional[dict] = Field(default=None, sa_column=Column(JSON, nullable=True))
    estimated_payable_inr: Optional[int] = None
    created_at: str
    status_updated_at: str
    reminders_sent: int = Field(default=0)  # B5/S1: REMINDERs sent for this claim
    # Level 3 sprint: damaged components the customer/AI reported (names only,
    # never costs), and the ops assessment bookkeeping.
    damaged_parts: Optional[list] = Field(default=None, sa_column=Column(JSON, nullable=True))
    estimate_source: Optional[str] = None  # e.g. "garage_manual" (ops-entered)
    estimate_updated_at: Optional[str] = None
    estimate_revisions: Optional[list] = Field(default=None, sa_column=Column(JSON, nullable=True))

    policy: Policy = Relationship(back_populates="claims")
    garage: Garage = Relationship(back_populates="claims")
    estimate_lines: list["EstimateLine"] = Relationship(
        back_populates="claim", sa_relationship_kwargs={"cascade": "all, delete-orphan"}
    )
    documents: list["ClaimDocument"] = Relationship(
        back_populates="claim", sa_relationship_kwargs={"cascade": "all, delete-orphan"}
    )
    events: list["ClaimEvent"] = Relationship(
        back_populates="claim", sa_relationship_kwargs={"cascade": "all, delete-orphan"}
    )
    notifications: list["Notification"] = Relationship(
        back_populates="claim", sa_relationship_kwargs={"cascade": "all, delete-orphan"}
    )


class EstimateLine(SQLModel, table=True):
    """One repair estimate line. part_type drives M-4 depreciation in Level 2."""

    __tablename__ = "estimate_lines"

    id: Optional[int] = Field(default=None, primary_key=True)
    claim_id: int = Field(foreign_key="claims.id", index=True)
    part: str
    part_type: str  # plastic/rubber | fibreglass | glass | paint | labour | metal
    amount_inr: int

    claim: Claim = Relationship(back_populates="estimate_lines")


class ClaimDocument(SQLModel, table=True):
    """Document slot for a claim. The doc_type vocabulary comes from B1."""

    __tablename__ = "claim_documents"
    __table_args__ = (UniqueConstraint("claim_id", "doc_type", name="uq_claim_doc_type"),)

    id: Optional[int] = Field(default=None, primary_key=True)
    claim_id: int = Field(foreign_key="claims.id", index=True)
    doc_type: str  # RC | DRIVING_LICENCE | REPAIR_ESTIMATE | PHOTOS | FIR | BOTH_KEYS
    provided: bool = False

    claim: Claim = Relationship(back_populates="documents")


class ClaimEvent(SQLModel, table=True):
    """Append-only audit trail; the same rows drive the customer timeline."""

    __tablename__ = "claim_events"

    id: Optional[int] = Field(default=None, primary_key=True)
    claim_id: int = Field(foreign_key="claims.id", index=True)
    actor: str  # CUSTOMER | OPS | SYSTEM
    kind: str  # FILED | STATUS_CHANGED | NOTE (Level 2 adds engine events)
    from_status: Optional[str] = None
    to_status: Optional[str] = None
    note: Optional[str] = None
    created_at: str

    claim: Claim = Relationship(back_populates="events")


class Notification(SQLModel, table=True):
    """Outbox per B4. Written by Level 2 automation; empty at seed time."""

    __tablename__ = "notifications"

    id: Optional[int] = Field(default=None, primary_key=True)
    claim_id: Optional[int] = Field(default=None, foreign_key="claims.id", index=True)
    template: str  # ACK | DOCS_MISSING | APPROVED | NCB_ADVISORY | REMINDER | AUTO_CLOSED | SLA_BREACH
    recipient: str  # CUSTOMER | OPS_LEAD
    payload: Optional[str] = None  # JSON string; exact shape decided in Level 2
    created_at: str
    sent_at: Optional[str] = None

    claim: Claim = Relationship(back_populates="notifications")
