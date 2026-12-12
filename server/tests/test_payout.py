"""Part A payout-engine tests: depreciation boundaries, zero-dep exhaustion,
deductible, IDV cap, theft, rounding.

All expectations are hand-computed from 02-Rules-and-API-Contract.pdf (Part A)
— no fixture records, no LLM, no float tolerance (the engine is exact).
"""
from datetime import date
from fractions import Fraction

import pytest

from app.services.payout import (
    PolicyTerms,
    LineItem,
    estimate_payout,
    full_months_between,
    is_policy_active,
    metal_depreciation_percent,
    part_depreciation_percent,
    zero_dep_applies,
)

# A representative policy: registered 2022-12-12, cover year Apr 2026–Mar 2027.
POLICY = PolicyTerms(
    first_registration_date="2022-12-12",
    idv_inr=540_000,
    start_date="2026-04-01",
    end_date="2027-03-31",
    zero_dep_addon=False,
)
INCIDENT = "2026-12-11"  # one day short of the 48-month mark


# --- M-4 metal depreciation bands ----------------------------------------------


@pytest.mark.parametrize(
    "age_months, percent",
    [
        (0, 0), (1, 0), (6, 0),
        (7, 5), (12, 5),
        (13, 10), (24, 10),
        (25, 15), (36, 15),
        (37, 25), (48, 25),
        (49, 35), (60, 35),
        (61, 40), (120, 40),
    ],
)
def test_metal_depreciation_bands(age_months, percent):
    assert metal_depreciation_percent(age_months) == percent


# --- full-month age counting (M-4: day of the month must be reached) ------------


def test_full_months_day_boundary():
    assert full_months_between(date(2026, 6, 15), date(2026, 12, 14)) == 5
    assert full_months_between(date(2026, 6, 15), date(2026, 12, 15)) == 6


def test_full_months_leap_year():
    # 31 Jan -> 29 Feb: the day (31) was never reached, so no complete month.
    assert full_months_between(date(2024, 1, 31), date(2024, 2, 29)) == 0
    assert full_months_between(date(2024, 1, 31), date(2024, 3, 1)) == 1


def test_full_months_across_years():
    assert full_months_between(date(2022, 12, 12), date(2026, 12, 11)) == 47
    assert full_months_between(date(2022, 12, 12), date(2026, 12, 12)) == 48


def test_incident_age_feeds_metal_band():
    # 47 months -> the 37–48 band -> 25% metal.
    assert part_depreciation_percent("metal", full_months_between(date(2022, 12, 12), date(2026, 12, 11))) == 25


@pytest.mark.parametrize(
    "part_type, percent",
    [("plastic", 50), ("rubber", 50), ("fibreglass", 30), ("glass", 0), ("paint", 25), ("labour", 0)],
)
def test_fixed_part_depreciation(part_type, percent):
    assert part_depreciation_percent(part_type, age_months=0) == percent


# --- the estimate itself ---------------------------------------------------------


def test_simple_claim_glass_line():
    breakdown = estimate_payout(
        claim_type="glass",
        incident_date=INCIDENT,
        policy=POLICY,
        lines=[LineItem(part="Windshield", part_type="glass", amount_inr=10_000)],
    )
    assert breakdown.estimated_payable_inr == 9_000  # 0% dep - ₹1,000
    assert breakdown.depreciation_total_inr == 0
    assert not breakdown.capped and not breakdown.floored


def test_mixed_lines_hand_computed():
    """reg 2022-12-12 + incident 2026-12-11 -> 47 months -> metal 25%.

    metal 20,000 -> 15,000 | plastic 8,000 -> 4,000 | glass 12,000 -> 12,000
    paint 6,000 -> 4,500   | labour 9,000 -> 9,000
    subtotal 44,500 - 1,000 = 43,500
    """
    breakdown = estimate_payout(
        claim_type="accident",
        incident_date=INCIDENT,
        policy=POLICY,
        lines=[
            LineItem(part="Bonnet", part_type="metal", amount_inr=20_000),
            LineItem(part="Bumper", part_type="plastic", amount_inr=8_000),
            LineItem(part="Windshield", part_type="glass", amount_inr=12_000),
            LineItem(part="Respray", part_type="paint", amount_inr=6_000),
            LineItem(part="Fitting", part_type="labour", amount_inr=9_000),
        ],
    )
    assert breakdown.car_age_months == 47
    assert breakdown.gross_total_inr == 55_000
    assert breakdown.depreciation_total_inr == 10_500
    assert breakdown.subtotal_after_depreciation_inr == 44_500
    assert breakdown.after_deductible_inr == 43_500
    assert breakdown.estimated_payable_inr == 43_500


def test_round_half_up_on_half_rupee():
    # 50% of 8,401 = 4,200.50; minus 1,000 -> 3,200.50 -> rounds up to 3,201.
    breakdown = estimate_payout(
        claim_type="accident",
        incident_date=INCIDENT,
        policy=POLICY,
        lines=[LineItem(part="Trim", part_type="plastic", amount_inr=8_401)],
    )
    assert breakdown.after_deductible_inr == Fraction(6_401, 2)
    assert breakdown.estimated_payable_inr == 3_201


def test_rounding_happens_once_not_per_line():
    """Sum exact, round once: 8,401 + 8,401 gross, 50% each -> 8,401.00
    total after depreciation -> 7,401. (Per-line half-up would give 7,402 —
    the paragraph's single 'round to the nearest rupee' is final.)"""
    breakdown = estimate_payout(
        claim_type="accident",
        incident_date=INCIDENT,
        policy=POLICY,
        lines=[
            LineItem(part="Trim L", part_type="plastic", amount_inr=8_401),
            LineItem(part="Trim R", part_type="plastic", amount_inr=8_401),
        ],
    )
    assert breakdown.estimated_payable_inr == 7_401


def test_deductible_floors_at_zero():
    # paint 25% of 500 = 375; 375 - 1,000 is negative -> ₹0.
    breakdown = estimate_payout(
        claim_type="accident",
        incident_date=INCIDENT,
        policy=POLICY,
        lines=[LineItem(part="Touch-up", part_type="paint", amount_inr=500)],
    )
    assert breakdown.floored is True
    assert breakdown.estimated_payable_inr == 0


def test_idv_cap():
    # labour (0%) 6,00,000 - 1,000 = 5,99,000 -> capped at IDV 5,40,000.
    breakdown = estimate_payout(
        claim_type="accident",
        incident_date=INCIDENT,
        policy=POLICY,
        lines=[LineItem(part="Full rebuild", part_type="labour", amount_inr=600_000)],
    )
    assert breakdown.capped is True
    assert breakdown.estimated_payable_inr == 540_000


def test_no_estimate_lines_pays_zero():
    """Estimate deferred to the garage: nothing to depreciate, so the
    deductible alone cannot go below the ₹0 floor."""
    breakdown = estimate_payout(claim_type="flood", incident_date=INCIDENT, policy=POLICY, lines=[])
    assert breakdown.floored is True
    assert breakdown.estimated_payable_inr == 0


# --- M-5 zero-depreciation --------------------------------------------------------


@pytest.mark.parametrize(
    "prior_approved, applies",
    [(0, True), (1, True), (2, False), (3, False), (7, False)],
)
def test_zero_dep_two_claim_limit(prior_approved, applies):
    assert zero_dep_applies(True, prior_approved) is applies


def test_zero_dep_requires_addon():
    assert zero_dep_applies(False, 0) is False


def test_zero_dep_waives_line_depreciation():
    lines = [LineItem(part="Bonnet", part_type="metal", amount_inr=20_000)]
    with_zero_dep = estimate_payout(
        claim_type="accident",
        incident_date=INCIDENT,
        policy=PolicyTerms(**{**POLICY.__dict__, "zero_dep_addon": True}),
        lines=lines,
        approved_prior=1,
    )
    assert with_zero_dep.zero_dep_applied is True
    assert with_zero_dep.depreciation_total_inr == 0
    assert with_zero_dep.estimated_payable_inr == 19_000  # 20,000 - 1,000


def test_zero_dep_exhausted_falls_back_to_m4():
    lines = [LineItem(part="Bonnet", part_type="metal", amount_inr=20_000)]
    exhausted = estimate_payout(
        claim_type="accident",
        incident_date=INCIDENT,
        policy=PolicyTerms(**{**POLICY.__dict__, "zero_dep_addon": True}),
        lines=lines,
        approved_prior=2,
    )
    assert exhausted.zero_dep_applied is False
    assert "exhausted" in exhausted.zero_dep_reason
    assert exhausted.lines[0].depreciation_percent == 25  # 47 months -> M-4 metal
    assert exhausted.estimated_payable_inr == 14_000  # 15,000 - 1,000


# --- theft and M-7 ----------------------------------------------------------------


def test_theft_pays_idv_minus_deductible():
    breakdown = estimate_payout(
        claim_type="theft",
        incident_date=INCIDENT,
        policy=POLICY,
        lines=[LineItem(part="Ignored", part_type="labour", amount_inr=99_999)],
    )
    assert breakdown.theft is True
    assert breakdown.lines == []
    assert breakdown.zero_dep_applied is False
    assert breakdown.estimated_payable_inr == 539_000


def test_theft_with_tiny_idv_never_goes_negative():
    breakdown = estimate_payout(
        claim_type="theft",
        incident_date=INCIDENT,
        policy=PolicyTerms(**{**POLICY.__dict__, "idv_inr": 500}),
        lines=[],
    )
    assert breakdown.estimated_payable_inr == 0


@pytest.mark.parametrize(
    "incident, active",
    [
        ("2026-04-01", True),  # start_date, inclusive
        ("2027-03-31", True),  # end_date, inclusive
        ("2026-03-31", False),
        ("2027-04-01", False),
    ],
)
def test_policy_active_window_is_inclusive(incident, active):
    assert is_policy_active(POLICY, incident) is active
