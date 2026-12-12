"""B1 document-check tests: missing documents by claim type, order, hygiene.

Expectations transcribed from the B1 table in 02-Rules-and-API-Contract.pdf.
"""
import pytest

from app.services.documents import missing_documents


@pytest.mark.parametrize(
    "claim_type, required",
    [
        ("accident", ["RC", "DRIVING_LICENCE", "REPAIR_ESTIMATE", "PHOTOS"]),
        ("theft", ["RC", "DRIVING_LICENCE", "FIR", "BOTH_KEYS"]),
        ("flood", ["RC", "PHOTOS", "REPAIR_ESTIMATE"]),
        ("glass", ["RC", "PHOTOS", "REPAIR_ESTIMATE"]),
    ],
)
def test_nothing_missing_when_all_provided(claim_type, required):
    assert missing_documents(claim_type, required) == []


def test_missing_are_listed_in_b1_order():
    assert missing_documents("accident", ["RC"]) == [
        "DRIVING_LICENCE",
        "REPAIR_ESTIMATE",
        "PHOTOS",
    ]


def test_theft_partial():
    assert missing_documents("theft", ["RC", "DRIVING_LICENCE"]) == ["FIR", "BOTH_KEYS"]


def test_provided_is_case_and_whitespace_insensitive():
    assert missing_documents("glass", [" rc "]) == ["PHOTOS", "REPAIR_ESTIMATE"]


def test_extra_documents_do_not_create_missing_entries():
    # FIR is not required for an accident claim; holding it changes nothing.
    assert missing_documents("accident", ["RC", "FIR"]) == [
        "DRIVING_LICENCE",
        "REPAIR_ESTIMATE",
        "PHOTOS",
    ]


def test_no_documents_at_all():
    assert missing_documents("flood", []) == ["RC", "PHOTOS", "REPAIR_ESTIMATE"]


def test_unknown_claim_type_is_rejected():
    with pytest.raises(ValueError, match="unknown claim type"):
        missing_documents("fire", ["RC"])
