"""Read-side request/response schemas.

Response shapes deliberately exclude internal surrogate keys (numeric ids,
foreign-key columns): claims are identified by claim_id, policies by
policy_number, garages by id+name/city in list contexts.
"""
from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, Field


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


class ClaimDetail(ClaimSummary):
    description: str
    policy: PolicyFull  # widened policy block on detail
    documents: list[DocumentOut]
    estimate_lines: list[EstimateLineOut]
    events: list[ClaimEventOut]
    notifications: list[NotificationOut]


ClaimTypeFilter = Literal["accident", "theft", "flood", "glass"]
ClaimSortField = Literal["created_at", "incident_date", "status", "claim_id"]
ClaimSortOrder = Literal["asc", "desc"]
