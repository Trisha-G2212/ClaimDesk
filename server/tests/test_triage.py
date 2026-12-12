"""B2/B3 triage tests: every flag boundary, every rule, first-match priority.

Engine tests call `triage.evaluate` directly with synthetic facts — the module
is pure, so thresholds are pinned exactly (15 days, 7 days, 3 days, 75%,
₹1,00,000, ₹25,000). API tests prove the engine is wired into filing (Part C
response, persistence, audit trail) using fixture policies selected by their
attributes, never hard-coded claim ids.
"""
import json
from dataclasses import replace
from datetime import date, timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.services.payout import LineItem, PolicyTerms
from app.services import triage

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"
POLICIES = json.loads((FIXTURES / "policies.json").read_text(encoding="utf-8"))

TODAY = date.today()
RECENT = (TODAY - timedelta(days=2)).isoformat()  # inside every window used below

# A clean baseline: mid-window incident reported 2 days later, docs complete,
# small glass line (0% depreciation), network garage, no siblings, NCB 0.
# Triage lands this on R7 -> FAST_TRACK_APPROVED with no flags.
BASE_POLICY = PolicyTerms(
    first_registration_date="2020-01-01",
    idv_inr=500_000,
    start_date="2026-01-01",
    end_date="2026-12-31",
    zero_dep_addon=False,
    ncb_percent=0,
    base_od_premium_inr=0,
)


def facts(**overrides):
    base = dict(
        claim_type="glass",
        incident_date="2026-12-10",
        reported_at="2026-12-12T10:00:00",
        provided_documents=["RC", "PHOTOS", "REPAIR_ESTIMATE"],
        estimate_lines=[LineItem(part="Windshield", part_type="glass", amount_inr=8_000)],
        garage_network=True,
        policy=BASE_POLICY,
    )
    base.update(overrides)
    return triage.ClaimFacts(**base)


def _client():
    return TestClient(app)


def _network_garage_id() -> int:
    return next(g["id"] for g in _client().get("/api/garages").json() if g["network"])


def _find_policy(**conds) -> dict:
    """First fixture policy matching every given field value (data-driven)."""
    for p in POLICIES:
        if all(p[k] == v for k, v in conds.items()):
            return p
    raise AssertionError(f"fixtures changed: no policy with {conds}")


def _payload(policy: dict, **overrides) -> dict:
    payload = {
        "policy_number": policy["policy_number"],
        "vehicle_registration": policy["vehicle_registration"],
        "claim_type": "accident",
        "incident_date": RECENT,
        "description": "Rear bumper cracked in the market parking.",
        "garage_id": _network_garage_id(),
        "documents": ["RC", "DRIVING_LICENCE", "REPAIR_ESTIMATE", "PHOTOS"],
        "estimate_lines": [{"part": "Bumper", "part_type": "plastic", "amount_inr": 8_000}],
    }
    payload.update(overrides)
    return payload


# --- engine: baseline ------------------------------------------------------------


def test_baseline_clean_small_claim_fast_tracks():
    result = triage.evaluate(facts())
    assert result.matched_rule == "R7"
    assert result.status == "FAST_TRACK_APPROVED"
    assert result.flags == []
    assert result.missing_documents == []
    assert result.payout_inr == 7_000  # glass 0% depreciation - deductible
    assert result.decision["matched_rule"] == "R7"


# --- engine: B2 EARLY_CLAIM — incident less than 15 days after start ------------


@pytest.mark.parametrize("start", ["2026-12-10", "2026-11-26"])  # 0 and 14 days before incident
def test_early_claim_day_0_and_day_14_flag(start):
    result = triage.evaluate(facts(policy=replace(BASE_POLICY, start_date=start)))
    assert result.flags == ["EARLY_CLAIM"]
    assert result.matched_rule == "R5"
    assert result.status == "MANUAL_REVIEW"


def test_early_claim_day_15_is_not_flagged():
    result = triage.evaluate(facts(policy=replace(BASE_POLICY, start_date="2026-11-25")))
    assert result.flags == []
    assert result.matched_rule == "R7"  # falls through to fast track


# --- engine: B2 LATE_INTIMATION — reported more than 7 days after incident ------


def test_late_intimation_boundary():
    on_time = triage.evaluate(facts(reported_at="2026-12-17T09:00:00"))  # 7 days: not late
    assert on_time.flags == []
    assert on_time.matched_rule == "R7"

    late = triage.evaluate(facts(reported_at="2026-12-18T09:00:00"))  # 8 days: late
    assert late.flags == ["LATE_INTIMATION"]
    assert late.matched_rule == "R5"
    assert late.status == "MANUAL_REVIEW"


# --- engine: B2 DUPLICATE_SUSPECTED — sibling within 3 days, not REJECTED/AUTO_CLOSED


@pytest.mark.parametrize("days_apart,expected", [(0, True), (3, True), (4, False)])
def test_duplicate_window_boundary(days_apart, expected):
    sibling = ("CL-9001", "DOCS_PENDING", date(2026, 12, 10 + days_apart).isoformat())
    result = triage.evaluate(facts(sibling_claims=(sibling,)))
    assert ("DUPLICATE_SUSPECTED" in result.flags) is expected


@pytest.mark.parametrize(
    "status,expected",
    [
        ("SUBMITTED", True), ("DOCS_PENDING", True), ("SETTLED", True),
        ("REJECTED", False), ("AUTO_CLOSED", False),
    ],
)
def test_duplicate_ignores_closed_or_rejected_siblings(status, expected):
    # B2: "another claim on the same policy (not REJECTED or AUTO_CLOSED)"
    sibling = ("CL-9001", status, "2026-12-10")
    result = triage.evaluate(facts(sibling_claims=(sibling,)))
    assert ("DUPLICATE_SUSPECTED" in result.flags) is expected


def test_duplicate_reason_names_the_other_claim():
    sibling = ("CL-9001", "DOCS_PENDING", "2026-12-10")
    result = triage.evaluate(facts(sibling_claims=(sibling,)))
    assert any("CL-9001" in r for r in result.reasons)


# --- engine: B2 TOTAL_LOSS_CANDIDATE — not theft, gross strictly > 75% of IDV ----


def test_total_loss_at_exactly_75pct_is_not_flagged():
    result = triage.evaluate(
        facts(policy=replace(BASE_POLICY, idv_inr=10_000),
              estimate_lines=[LineItem(part="Glass", part_type="glass", amount_inr=7_500)])
    )
    assert result.flags == []  # 75% of ₹10,000 is not MORE than 75%
    assert result.matched_rule == "R7"


def test_total_loss_above_75pct_goes_to_senior_review():
    result = triage.evaluate(
        facts(policy=replace(BASE_POLICY, idv_inr=10_000),
              estimate_lines=[LineItem(part="Glass", part_type="glass", amount_inr=7_501)])
    )
    assert result.flags == ["TOTAL_LOSS_CANDIDATE"]
    assert result.matched_rule == "R4"
    assert result.status == "SENIOR_REVIEW"


def test_theft_is_never_a_total_loss_candidate():
    result = triage.evaluate(
        facts(
            claim_type="theft",
            provided_documents=["RC", "DRIVING_LICENCE", "FIR", "BOTH_KEYS"],
            estimate_lines=[LineItem(part="Ignored", part_type="glass", amount_inr=9_999)],
            policy=replace(BASE_POLICY, idv_inr=10_000),
        )
    )
    assert "TOTAL_LOSS_CANDIDATE" not in result.flags  # B2: "Not theft"
    assert result.matched_rule == "R4"
    assert result.payout_inr == 9_000  # IDV - deductible; estimate lines ignored


# --- engine: B2 HIGH_VALUE — estimated payout strictly more than ₹1,00,000 -------


def test_high_value_boundary():
    exactly = triage.evaluate(facts(estimate_lines=[LineItem(part="Glass", part_type="glass", amount_inr=101_000)]))
    assert exactly.payout_inr == 100_000
    assert exactly.flags == []  # exactly ₹1,00,000 is not "more than"
    assert exactly.matched_rule == "R8"  # payout > ₹25,000, so no fast track

    over = triage.evaluate(facts(estimate_lines=[LineItem(part="Glass", part_type="glass", amount_inr=101_001)]))
    assert over.flags == ["HIGH_VALUE"]
    assert over.matched_rule == "R4"
    assert over.status == "SENIOR_REVIEW"


# --- engine: B2 ZERO_DEP_EXHAUSTED + M-5 fallback to M-4 -------------------------


def test_zero_dep_exhausted_flag_and_m4_fallback():
    third = triage.evaluate(
        facts(
            claim_type="accident",
            provided_documents=["RC", "DRIVING_LICENCE", "REPAIR_ESTIMATE", "PHOTOS"],
            estimate_lines=[LineItem(part="Bonnet", part_type="metal", amount_inr=10_000)],
            policy=replace(BASE_POLICY, zero_dep_addon=True),
            approved_prior=2,
        )
    )
    assert third.flags == ["ZERO_DEP_EXHAUSTED"]
    assert third.breakdown.zero_dep_applied is False
    assert third.breakdown.lines[0].depreciation_percent == 40  # car is 83 months old
    assert third.payout_inr == 5_000  # 10,000 - 40% metal - 1,000
    assert third.matched_rule == "R7"  # B3 has no rule keyed on exhaustion


def test_second_approved_claim_still_gets_zero_dep():
    result = triage.evaluate(
        facts(policy=replace(BASE_POLICY, zero_dep_addon=True), approved_prior=1)
    )
    assert result.flags == []
    assert result.breakdown.zero_dep_applied is True


# --- engine: R1/R2 — reject RECOMMENDED, payout zeroed, human confirms ------------


def test_r1_policy_not_active_on_both_sides():
    for incident in ("2025-12-31", "2027-01-01"):  # before start, after end
        result = triage.evaluate(facts(incident_date=incident))
        assert result.matched_rule == "R1"
        assert result.status == "REJECT_RECOMMENDED"  # recommended, never auto-REJECTED
        assert result.payout_inr == 0
        assert result.flags[0] == "POLICY_INACTIVE"
        assert result.decision["payout_override_inr"] == 0


def test_m7_window_is_inclusive():
    first_day = triage.evaluate(facts(incident_date="2026-01-01", reported_at="2026-01-02T09:00:00"))
    last_day = triage.evaluate(facts(incident_date="2026-12-31"))
    assert first_day.flags == ["EARLY_CLAIM"]  # active, but day 0 after start
    assert first_day.matched_rule == "R5"
    assert last_day.flags == []
    assert last_day.matched_rule == "R7"


def test_r2_exclusion_only_with_supplied_evidence():
    result = triage.evaluate(facts(exclusions=("NO_VALID_LICENCE",)))
    assert result.matched_rule == "R2"
    assert result.status == "REJECT_RECOMMENDED"
    assert result.payout_inr == 0
    assert result.flags == ["EXCLUSION"]


def test_r1_beats_r2():
    result = triage.evaluate(facts(incident_date="2027-01-01", exclusions=("NO_VALID_LICENCE",)))
    assert result.matched_rule == "R1"
    assert "POLICY_INACTIVE" in result.flags
    assert "EXCLUSION" not in result.flags


# --- engine: R3 — missing documents, listed exactly ------------------------------


def test_r3_lists_missing_documents_in_b1_order():
    result = triage.evaluate(
        facts(
            claim_type="accident",
            provided_documents=["RC"],
            estimate_lines=[LineItem(part="Bonnet", part_type="metal", amount_inr=10_000)],
        )
    )
    assert result.matched_rule == "R3"
    assert result.status == "DOCS_PENDING"
    assert result.missing_documents == ["DRIVING_LICENCE", "REPAIR_ESTIMATE", "PHOTOS"]
    assert result.decision["rule_outcome"].startswith("R3:")


def test_r3_beats_r4_theft():
    result = triage.evaluate(
        facts(claim_type="theft", provided_documents=["RC"])  # DL, FIR, BOTH_KEYS missing
    )
    assert result.matched_rule == "R3"
    assert result.status == "DOCS_PENDING"  # not SENIOR_REVIEW despite theft


# --- engine: R4/R5 priority -------------------------------------------------------


def test_r4_beats_r5_high_value_with_early_claim():
    result = triage.evaluate(
        facts(
            estimate_lines=[LineItem(part="Glass", part_type="glass", amount_inr=101_001)],
            policy=replace(BASE_POLICY, start_date="2026-12-10"),  # also EARLY_CLAIM
        )
    )
    assert result.flags == ["EARLY_CLAIM", "HIGH_VALUE"]  # B2 table order
    assert result.matched_rule == "R4"
    assert result.status == "SENIOR_REVIEW"


def test_r5_beats_r7_duplicate_with_small_payout():
    sibling = ("CL-9001", "DOCS_PENDING", "2026-12-10")
    result = triage.evaluate(facts(sibling_claims=(sibling,)))
    assert result.flags == ["DUPLICATE_SUSPECTED"]
    assert result.matched_rule == "R5"
    assert result.status == "MANUAL_REVIEW"  # not FAST_TRACK_APPROVED


# --- engine: R6 — NCB advisory ----------------------------------------------------


def test_r6_when_payout_less_than_ncb_at_stake():
    ncb_policy = replace(BASE_POLICY, ncb_percent=25, base_od_premium_inr=18_500)
    result = triage.evaluate(
        facts(policy=ncb_policy, estimate_lines=[LineItem(part="Glass", part_type="glass", amount_inr=2_000)])
    )
    assert result.payout_inr == 1_000
    assert result.ncb_at_stake_inr == 4_625  # 25% x ₹18,500
    assert result.matched_rule == "R6"
    assert result.status == "CUSTOMER_CONFIRMATION_PENDING"
    assert result.flags == ["NCB_ADVISORY"]
    assert result.decision["ncb_at_stake_inr"] == 4_625


def test_r6_boundary_payout_equal_to_ncb_is_not_r6():
    ncb_policy = replace(BASE_POLICY, ncb_percent=25, base_od_premium_inr=18_500)
    result = triage.evaluate(
        facts(policy=ncb_policy, estimate_lines=[LineItem(part="Glass", part_type="glass", amount_inr=5_625)])
    )
    assert result.payout_inr == 4_625  # == NCB at stake; "less than" is strict
    assert "NCB_ADVISORY" not in result.flags
    assert result.matched_rule == "R7"


def test_r6_requires_ncb_above_zero():
    result = triage.evaluate(
        facts(
            policy=replace(BASE_POLICY, ncb_percent=0, base_od_premium_inr=18_500),
            estimate_lines=[LineItem(part="Glass", part_type="glass", amount_inr=2_000)],
        )
    )
    assert result.matched_rule == "R7"


def test_r6_beats_r7():
    ncb_policy = replace(BASE_POLICY, ncb_percent=25, base_od_premium_inr=18_500)
    result = triage.evaluate(
        facts(policy=ncb_policy, estimate_lines=[LineItem(part="Glass", part_type="glass", amount_inr=2_000)])
    )
    assert result.payout_inr <= 25_000  # would have fast-tracked
    assert result.matched_rule == "R6"


# --- engine: R7/R8 ----------------------------------------------------------------


def test_r7_boundary_25000_fast_tracks():
    at_limit = triage.evaluate(facts(estimate_lines=[LineItem(part="Glass", part_type="glass", amount_inr=26_000)]))
    assert at_limit.payout_inr == 25_000
    assert at_limit.matched_rule == "R7"
    assert at_limit.status == "FAST_TRACK_APPROVED"

    over_limit = triage.evaluate(facts(estimate_lines=[LineItem(part="Glass", part_type="glass", amount_inr=26_001)]))
    assert over_limit.payout_inr == 25_001
    assert over_limit.matched_rule == "R8"
    assert over_limit.status == "MANUAL_REVIEW"


def test_r7_requires_network_garage():
    result = triage.evaluate(facts(garage_network=False))
    assert result.matched_rule == "R8"  # M-8: cashless only at network garages


def test_determinism_same_facts_same_decision():
    f = facts(sibling_claims=(("CL-9001", "DOCS_PENDING", "2026-12-10"),))
    assert triage.evaluate(f).decision == triage.evaluate(f).decision


# --- API: the engine is wired into filing (Part C) -------------------------------


def test_r7_fast_track_via_filing(seeded):
    policy = _find_policy(zero_dep_addon=True, ncb_percent=0)  # zero-dep, no NCB at stake
    body = _client().post(
        "/api/claims",
        json=_payload(
            policy,
            claim_type="glass",
            documents=["RC", "PHOTOS", "REPAIR_ESTIMATE"],
            estimate_lines=[{"part": "Windshield", "part_type": "glass", "amount_inr": 8_000}],
        ),
    ).json()
    assert body["status"] == "FAST_TRACK_APPROVED"
    assert body["flags"] == []
    assert body["missing_documents"] == []
    assert body["estimated_payable_inr"] == 7_000  # zero-dep: no depreciation

    detail = _client().get(f"/api/claims/{body['claim_id']}").json()
    assert detail["flags"]["matched_rule"] == "R7"
    assert detail["flags"]["payout_breakdown"]["zero_dep_applied"] is True


def test_r5_duplicate_suspected_on_second_filing(seeded):
    policy = _find_policy(zero_dep_addon=True, ncb_percent=0)
    first = _client().post(
        "/api/claims",
        json=_payload(
            policy,
            claim_type="glass",
            documents=["RC", "PHOTOS", "REPAIR_ESTIMATE"],
            estimate_lines=[{"part": "Windshield", "part_type": "glass", "amount_inr": 8_000}],
        ),
    ).json()
    assert first["status"] == "FAST_TRACK_APPROVED"

    second = _client().post(
        "/api/claims", json=_payload(policy, incident_date=TODAY.isoformat())
    ).json()  # 2 days after the first incident -> within the 3-day window
    assert second["status"] == "MANUAL_REVIEW"
    assert second["flags"] == ["DUPLICATE_SUSPECTED"]

    detail = _client().get(f"/api/claims/{second['claim_id']}").json()
    reasoning = " ".join(detail["flags"]["reasoning"])
    assert first["claim_id"] in reasoning  # cites exactly which claim matched


def test_r4_theft_via_filing(seeded):
    policy = _find_policy(idv_inr=540_000)
    body = _client().post(
        "/api/claims",
        json=_payload(
            policy,
            claim_type="theft",
            documents=["RC", "DRIVING_LICENCE", "FIR", "BOTH_KEYS"],
            estimate_lines=[],  # theft ignores estimates
        ),
    ).json()
    assert body["status"] == "SENIOR_REVIEW"
    assert body["estimated_payable_inr"] == 539_000  # IDV - ₹1,000
    assert body["flags"] == ["HIGH_VALUE"]  # B2 has no theft carve-out here

    detail = _client().get(f"/api/claims/{body['claim_id']}").json()
    assert detail["flags"]["payout_breakdown"]["theft"] is True
    assert detail["flags"]["payout_breakdown"]["lines"] == []


def test_r4_total_loss_candidate_via_filing(seeded):
    # IDV ₹2,65,000: a ₹2,00,000 gross estimate is >75% of IDV, but at 50%
    # plastic depreciation the payout is ₹99,000 — under the HIGH_VALUE bar,
    # so this isolates the TOTAL_LOSS_CANDIDATE flag.
    policy = _find_policy(idv_inr=265_000)
    body = _client().post(
        "/api/claims",
        json=_payload(
            policy,
            estimate_lines=[{"part": "Full bumper set", "part_type": "plastic", "amount_inr": 200_000}],
        ),
    ).json()
    assert body["status"] == "SENIOR_REVIEW"
    assert body["flags"] == ["TOTAL_LOSS_CANDIDATE"]
    assert body["estimated_payable_inr"] == 99_000
    detail = _client().get(f"/api/claims/{body['claim_id']}").json()
    assert detail["flags"]["payout_breakdown"]["lines"][0]["depreciation_percent"] == 50


def test_zero_dep_exhaustion_via_two_approvals(seeded):
    """M-5: FAST_TRACK_APPROVED counts as an approved claim, so one seed
    settlement (CL-0106 SETTLED) plus one fast-tracked filing exhausts the
    add-on for the third claim; M-4 depreciation then applies — but B3 has no
    rule keyed on exhaustion, so the small claim still fast-tracks."""

    def one_approved_zero_dep_seed():
        seeds = json.loads((FIXTURES / "seed_claims.json").read_text(encoding="utf-8"))
        for p in POLICIES:
            if not p["zero_dep_addon"]:
                continue
            approved = [
                c for c in seeds
                if c["policy_number"] == p["policy_number"]
                and c["status"] in ("FAST_TRACK_APPROVED", "APPROVED", "SETTLED")
                and p["start_date"] <= c["incident_date"] <= p["end_date"]
            ]
            if len(approved) == 1:
                return p
        raise AssertionError("fixtures changed: no zero-dep policy with exactly one approved seed claim")

    policy = one_approved_zero_dep_seed()
    second = _client().post(
        "/api/claims",
        json=_payload(
            policy,
            incident_date=(TODAY - timedelta(days=6)).isoformat(),  # >3 days from the first
        ),
    ).json()
    assert second["status"] == "FAST_TRACK_APPROVED"  # approved_prior = 1: zero-dep still applies
    assert second["flags"] == []
    assert second["estimated_payable_inr"] == 7_000

    third = _client().post("/api/claims", json=_payload(policy)).json()
    assert third["flags"] == ["ZERO_DEP_EXHAUSTED"]  # seed settlement + second claim
    assert third["estimated_payable_inr"] == 3_000  # 8,000 - 50% plastic - 1,000
    assert third["status"] == "FAST_TRACK_APPROVED"
    detail = _client().get(f"/api/claims/{third['claim_id']}").json()
    assert detail["flags"]["payout_breakdown"]["zero_dep_applied"] is False


def test_r6_ncb_advisory_and_customer_decision(seeded):
    policy = _find_policy(ncb_percent=20, zero_dep_addon=True)  # NCB 20% x ₹18,500
    claim = _client().post(
        "/api/claims",
        json=_payload(
            policy,
            claim_type="glass",
            documents=["RC", "PHOTOS", "REPAIR_ESTIMATE"],
            estimate_lines=[{"part": "Windshield", "part_type": "glass", "amount_inr": 2_000}],
        ),
    ).json()
    assert claim["status"] == "CUSTOMER_CONFIRMATION_PENDING"
    assert claim["flags"] == ["NCB_ADVISORY"]
    assert claim["estimated_payable_inr"] == 1_000
    detail = _client().get(f"/api/claims/{claim['claim_id']}").json()
    assert detail["flags"]["ncb_at_stake_inr"] == 3_700  # more than the payout

    # Part C defines no customer-decision endpoint: the customer's answer is
    # recorded by ops through the standard status change (human in control).
    withdrawn = _client().patch(
        f"/api/claims/{claim['claim_id']}/status",
        json={"status": "REJECTED", "note": "Customer withdraws; NCB preserved."},
    )
    assert withdrawn.status_code == 200
    assert withdrawn.json()["events"][-1]["to_status"] == "REJECTED"


def test_r1_inactive_policy_never_auto_rejects(seeded):
    expired = [p for p in POLICIES if p["end_date"] < TODAY.isoformat()]
    assert expired, "fixtures changed: no policy whose window has ended"
    policy = expired[0]
    incident = (date.fromisoformat(policy["end_date"]) + timedelta(days=1)).isoformat()
    body = _client().post("/api/claims", json=_payload(policy, incident_date=incident)).json()
    assert body["status"] == "REJECT_RECOMMENDED"  # a human must confirm a rejection
    assert body["flags"] == ["POLICY_INACTIVE"]
    assert body["estimated_payable_inr"] == 0
    assert [n["template"] for n in body["notifications"]] == ["ACK"]  # never a rejection note
    detail = _client().get(f"/api/claims/{body['claim_id']}").json()
    assert detail["flags"]["payout_override_inr"] == 0

    confirmed = _client().patch(
        f"/api/claims/{body['claim_id']}/status", json={"status": "REJECTED", "note": "Outside cover."}
    )
    assert confirmed.status_code == 200  # ops confirms; nothing is auto-REJECTED
    assert confirmed.json()["events"][-1]["from_status"] == "REJECT_RECOMMENDED"


def test_r3_missing_docs_win_over_theft_via_filing(seeded):
    policy = _find_policy(idv_inr=540_000)
    body = _client().post(
        "/api/claims",
        json=_payload(policy, claim_type="theft", documents=["RC"]),
    ).json()
    assert body["status"] == "DOCS_PENDING"  # R3 outranks R4's theft rule
    assert body["missing_documents"] == ["DRIVING_LICENCE", "FIR", "BOTH_KEYS"]
