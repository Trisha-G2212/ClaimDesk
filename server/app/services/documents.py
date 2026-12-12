"""B1 document checks: which required documents a claim is missing.

Pure and DB-free — triage rule R3 (B3) feeds it the claim type and the
document slots already persisted at filing time; nothing here reads or
writes the database.
"""
from app.domain import REQUIRED_DOCS_BY_TYPE


def missing_documents(claim_type: str, provided: list[str]) -> list[str]:
    """B1: required documents for this claim type that the customer has not
    provided, in the B1 table order (stable for the DOCS_MISSING
    notification and the ops view)."""
    try:
        required = REQUIRED_DOCS_BY_TYPE[claim_type]
    except KeyError:
        raise ValueError(f"unknown claim type: {claim_type!r}") from None
    held = {doc.strip().upper() for doc in provided}
    return [doc for doc in required if doc not in held]
