"""Part A payout engine: deterministic, explainable, LLM-free.

Implements M-2..M-5 and the "Payout estimate" paragraph of
02-Rules-and-API-Contract.pdf literally:

    Add up each line after depreciation, subtract the ₹1,000 deductible,
    and keep the result between ₹0 and the IDV. Round to the nearest
    rupee. For theft, the payout is the IDV minus ₹1,000.

Arithmetic is exact (fractions.Fraction); the ONLY rounding step is
round-half-up at the very end, after the clamp — the paragraph reads as one
rounding of the final result, not per-line rounding (DECISION_LOG #21).

This module is pure: no database, no API, no clock. Triage (B3) will build
the inputs from the claim row and consume the breakdown.
"""
import math
from dataclasses import dataclass
from datetime import date
from fractions import Fraction

from app.domain import DEDUCTIBLE_INR, ZERO_DEP_CLAIM_LIMIT

# M-4: depreciation by part type. Metal is resolved from car age separately.
FIXED_DEPRECIATION_PERCENT: dict[str, int] = {
    "plastic": 50,
    "rubber": 50,
    "fibreglass": 30,
    "glass": 0,
    "paint": 25,
    "labour": 0,
}

# M-4: metal depreciation by car age in full months (upper bound -> percent).
# Age above the last band (> 60 months) depreciates at 40%.
_METAL_BANDS: tuple[tuple[int, int], ...] = (
    (6, 0), (12, 5), (24, 10), (36, 15), (48, 25), (60, 35),
)
_METAL_ABOVE_LAST_BAND = 40


def metal_depreciation_percent(age_months: int) -> int:
    """M-4 metal table. `age_months` is the car's age in full months on the
    incident date; each band's upper bound is inclusive."""
    for upper, percent in _METAL_BANDS:
        if age_months <= upper:
            return percent
    return _METAL_ABOVE_LAST_BAND


def full_months_between(start: date, end: date) -> int:
    """Full calendar months from `start` to `end`.

    A month counts as complete only when the day of the month has been
    reached (M-4): 2026-06-15 -> 2026-12-14 is 5 months, -> 2026-12-15 is 6.
    """
    months = (end.year - start.year) * 12 + (end.month - start.month)
    if end.day < start.day:
        months -= 1
    return months


def part_depreciation_percent(part_type: str, age_months: int) -> int:
    """M-4: the depreciation percent for one estimate line."""
    if part_type == "metal":
        return metal_depreciation_percent(age_months)
    return FIXED_DEPRECIATION_PERCENT[part_type]


def zero_dep_applies(zero_dep_addon: bool, approved_prior: int) -> bool:
    """M-5: the add-on waives depreciation for the first 2 approved claims
    in a policy year. `approved_prior` counts EARLIER approved claims — the
    claim being estimated is not approved yet when triage runs."""
    return zero_dep_addon and approved_prior < ZERO_DEP_CLAIM_LIMIT


def is_policy_active(policy: "PolicyTerms", incident_date: str) -> bool:
    """M-7: the incident date must fall between start_date and end_date,
    inclusive."""
    return policy.start_date <= incident_date <= policy.end_date


def ncb_at_stake_inr(policy: "PolicyTerms") -> int:
    """M-9: the NCB the customer loses by claiming — ncb_percent x base OD
    premium, rounded to the nearest rupee (half up, like the payout)."""
    exact = Fraction(policy.ncb_percent * policy.base_od_premium_inr, 100)
    return _round_half_up(exact)


def _round_half_up(value: Fraction) -> int:
    return math.floor(value + Fraction(1, 2))


# --- inputs and output -----------------------------------------------------------


@dataclass(frozen=True)
class PolicyTerms:
    """The Part A inputs a payout needs, so the calculator never touches the
    ORM. Triage builds this from the policy row."""

    first_registration_date: str  # YYYY-MM-DD; drives M-4 metal depreciation
    idv_inr: int  # M-2 cap (and the theft basis)
    start_date: str  # M-7 window
    end_date: str
    zero_dep_addon: bool = False  # M-5
    ncb_percent: int = 0  # M-9: NCB discount percent at stake
    base_od_premium_inr: int = 0  # M-9: NCB-at-stake base


@dataclass(frozen=True)
class LineItem:
    """One estimate line as the engine consumes it."""

    part: str
    part_type: str
    amount_inr: int


@dataclass(frozen=True)
class LineBreakdown:
    """Per-line explanation: gross, depreciation rate, depreciation, payable."""

    part: str
    part_type: str
    gross_inr: int
    depreciation_percent: int
    depreciation_inr: Fraction
    payable_inr: Fraction  # gross minus depreciation, exact


@dataclass
class PayoutBreakdown:
    """Structured, explainable result — every deduction is visible."""

    claim_type: str
    theft: bool
    zero_dep_applied: bool
    zero_dep_reason: str
    car_age_months: int
    lines: list[LineBreakdown]
    gross_total_inr: Fraction
    depreciation_total_inr: Fraction
    subtotal_after_depreciation_inr: Fraction
    deductible_inr: int
    after_deductible_inr: Fraction
    idv_cap_inr: int
    capped: bool
    floored: bool
    estimated_payable_inr: int  # final, whole rupees


def estimate_payout(
    *,
    claim_type: str,
    incident_date: str,
    policy: PolicyTerms,
    lines: list[LineItem],
    approved_prior: int = 0,
) -> PayoutBreakdown:
    """The Part A payout estimate for one claim.

    Order of operations (per the Payout estimate paragraph):
    1. theft pays IDV minus the deductible — estimates are not used;
    2. otherwise depreciate each line (M-4, waived if M-5 applies),
    3. sum the depreciated lines,
    4. subtract the compulsory deductible (M-3),
    5. clamp to [₹0, IDV] (M-2),
    6. round to the nearest rupee (half up).
    """
    if claim_type == "theft":
        # M-2: "For theft or total loss, the payout is the IDV minus the
        # deductible." The Payout paragraph pins theft at IDV - ₹1,000.
        payable = max(0, policy.idv_inr - DEDUCTIBLE_INR)
        return PayoutBreakdown(
            claim_type=claim_type,
            theft=True,
            zero_dep_applied=False,
            zero_dep_reason="theft pays IDV minus the deductible; depreciation does not apply",
            car_age_months=full_months_between(
                date.fromisoformat(policy.first_registration_date),
                date.fromisoformat(incident_date),
            ),
            lines=[],
            gross_total_inr=Fraction(0),
            depreciation_total_inr=Fraction(0),
            subtotal_after_depreciation_inr=Fraction(0),
            deductible_inr=DEDUCTIBLE_INR,
            after_deductible_inr=Fraction(payable),
            idv_cap_inr=policy.idv_inr,
            capped=False,
            floored=False,
            estimated_payable_inr=payable,
        )

    use_zero_dep = zero_dep_applies(policy.zero_dep_addon, approved_prior)
    if use_zero_dep:
        zero_dep_reason = (
            f"zero-dep add-on active; {approved_prior} approved claim(s) this "
            f"policy year, under the limit of {ZERO_DEP_CLAIM_LIMIT} (M-5)"
        )
    elif policy.zero_dep_addon:
        zero_dep_reason = (
            f"zero-dep exhausted: {approved_prior} approved claims this "
            f"policy year (M-5)"
        )
    else:
        zero_dep_reason = "policy has no zero-dep add-on (M-5)"

    age_months = full_months_between(
        date.fromisoformat(policy.first_registration_date),
        date.fromisoformat(incident_date),
    )

    breakdown_lines: list[LineBreakdown] = []
    for line in lines:
        percent = 0 if use_zero_dep else part_depreciation_percent(line.part_type, age_months)
        depreciation = Fraction(line.amount_inr * percent, 100)
        breakdown_lines.append(
            LineBreakdown(
                part=line.part,
                part_type=line.part_type,
                gross_inr=line.amount_inr,
                depreciation_percent=percent,
                depreciation_inr=depreciation,
                payable_inr=Fraction(line.amount_inr) - depreciation,
            )
        )

    gross_total = sum((Fraction(l.gross_inr) for l in breakdown_lines), Fraction(0))
    depreciation_total = sum((l.depreciation_inr for l in breakdown_lines), Fraction(0))
    subtotal = gross_total - depreciation_total
    after_deductible = subtotal - DEDUCTIBLE_INR

    capped = after_deductible > policy.idv_inr
    floored = after_deductible < 0
    clamped = min(max(after_deductible, Fraction(0)), Fraction(policy.idv_inr))
    payable = _round_half_up(clamped)

    return PayoutBreakdown(
        claim_type=claim_type,
        theft=False,
        zero_dep_applied=use_zero_dep,
        zero_dep_reason=zero_dep_reason,
        car_age_months=age_months,
        lines=breakdown_lines,
        gross_total_inr=gross_total,
        depreciation_total_inr=depreciation_total,
        subtotal_after_depreciation_inr=subtotal,
        deductible_inr=DEDUCTIBLE_INR,
        after_deductible_inr=after_deductible,
        idv_cap_inr=policy.idv_inr,
        capped=capped,
        floored=floored,
        estimated_payable_inr=payable,
    )


def _money(value: Fraction) -> int | float:
    """Exact rupee value for JSON: int when whole, else float. Depreciation
    percentages divide by 100, so at most two decimals ever occur and the
    float is exact."""
    return int(value) if value.denominator == 1 else float(value)


def breakdown_as_dict(breakdown: PayoutBreakdown) -> dict:
    """The explainable breakdown as plain JSON-serialisable data, so the
    decision stored on the claim (and shown to ops later) carries every
    deduction."""
    return {
        "claim_type": breakdown.claim_type,
        "theft": breakdown.theft,
        "zero_dep_applied": breakdown.zero_dep_applied,
        "zero_dep_reason": breakdown.zero_dep_reason,
        "car_age_months": breakdown.car_age_months,
        "lines": [
            {
                "part": line.part,
                "part_type": line.part_type,
                "gross_inr": line.gross_inr,
                "depreciation_percent": line.depreciation_percent,
                "depreciation_inr": _money(line.depreciation_inr),
                "payable_inr": _money(line.payable_inr),
            }
            for line in breakdown.lines
        ],
        "gross_total_inr": _money(breakdown.gross_total_inr),
        "depreciation_total_inr": _money(breakdown.depreciation_total_inr),
        "subtotal_after_depreciation_inr": _money(breakdown.subtotal_after_depreciation_inr),
        "deductible_inr": breakdown.deductible_inr,
        "after_deductible_inr": _money(breakdown.after_deductible_inr),
        "idv_cap_inr": breakdown.idv_cap_inr,
        "capped": breakdown.capped,
        "floored": breakdown.floored,
        "estimated_payable_inr": breakdown.estimated_payable_inr,
    }
