"""Vocabularies transcribed from ACKO_Reference/2-Rules-and-API-Contract.pdf.

Nothing here is invented: B1 (required documents by claim type), M-4 part
types, and every status the rules name. SUBMITTED is our provisional
pre-triage status (DECISION_LOG #11).
"""
from typing import Literal

# --- B1: documents required by claim type ------------------------------------
REQUIRED_DOCS_BY_TYPE: dict[str, list[str]] = {
    "accident": ["RC", "DRIVING_LICENCE", "REPAIR_ESTIMATE", "PHOTOS"],
    "theft": ["RC", "DRIVING_LICENCE", "FIR", "BOTH_KEYS"],
    "flood": ["RC", "PHOTOS", "REPAIR_ESTIMATE"],
    "glass": ["RC", "PHOTOS", "REPAIR_ESTIMATE"],
}

ClaimType = Literal["accident", "theft", "flood", "glass"]

# --- M-4: part types (plastic and rubber both depreciate 50%) -----------------
PART_TYPES = ("plastic", "rubber", "fibreglass", "glass", "paint", "labour", "metal")

# --- Statuses named in the rules ----------------------------------------------
# B3 triage outcomes + statuses referenced by B4/B5/DUPLICATE + SUBMITTED.
STATUS_VALUES = (
    "SUBMITTED",  # provisional pre-triage state (DECISION_LOG #11)
    "DOCS_PENDING",
    "MANUAL_REVIEW",
    "SENIOR_REVIEW",
    "FAST_TRACK_APPROVED",
    "CUSTOMER_CONFIRMATION_PENDING",
    "REJECT_RECOMMENDED",
    "REJECTED",  # B4: a human must confirm a rejection before the customer is told
    "APPROVED",
    "SETTLED",
    "AUTO_CLOSED",
)
StatusValue = Literal[
    "SUBMITTED",
    "DOCS_PENDING",
    "MANUAL_REVIEW",
    "SENIOR_REVIEW",
    "FAST_TRACK_APPROVED",
    "CUSTOMER_CONFIRMATION_PENDING",
    "REJECT_RECOMMENDED",
    "REJECTED",
    "APPROVED",
    "SETTLED",
    "AUTO_CLOSED",
]

# --- Document types that can appear on any claim (union of B1 lists) ----------
DOC_TYPES = ("RC", "DRIVING_LICENCE", "REPAIR_ESTIMATE", "PHOTOS", "FIR", "BOTH_KEYS")

# --- M-3/M-5: money constants shared by payout, triage and SLA ----------------
DEDUCTIBLE_INR = 1000  # M-3: compulsory deductible on every claim
ZERO_DEP_CLAIM_LIMIT = 2  # M-5: zero-dep covers the first 2 approved claims in a policy year
APPROVED_STATUSES = ("FAST_TRACK_APPROVED", "APPROVED", "SETTLED")  # M-5: what "approved" means
# Closed for good: no further edits (estimate changes included) make sense.
TERMINAL_STATUSES = ("SETTLED", "REJECTED", "AUTO_CLOSED")
