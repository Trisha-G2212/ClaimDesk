"""B2/B3 triage: flags computed on every new claim and the R1-R8 rule cascade.

Deterministic and LLM-free: the first matching rule wins, exactly as B3
orders them. This module is pure — `services/claims.py` gathers the
database facts (prior approvals, sibling claims) and persists the decision
inside the filing transaction.

Known gap, deliberately not papered over (M-6): exclusions have no
structured input in the claim shape (Part C / §3.1 fields), so R2 can only
fire on explicitly supplied evidence, which the API never supplies. No
exclusion is invented from the free-text description.
"""
from dataclasses import dataclass
from datetime import date
from fractions import Fraction

from app.services import payout as payout_engine
from app.services.documents import missing_documents

# B2 vocabulary, in table order (plus the rule-emitted flags R1/R2/R6 add).
RULE_FLAG_INACTIVE = "POLICY_INACTIVE"
RULE_FLAG_EXCLUSION = "EXCLUSION"
FLAG_NCB_ADVISORY = "NCB_ADVISORY"
_HIGH_VALUE_INR = 100_000
_FAST_TRACK_MAX_INR = 25_000
_EARLY_CLAIM_DAYS = 15
_LATE_INTIMATION_DAYS = 7
_DUPLICATE_WINDOW_DAYS = 3
_TOTAL_LOSS_FRACTION = Fraction(75, 100)


def _inr(amount: int) -> str:
    """₹1,00,000 — Indian lakh/crore grouping for the reasoning strings."""
    sign = "-" if amount < 0 else ""
    digits = str(abs(amount))
    if len(digits) <= 3:
        return f"{sign}₹{digits}"
    head, tail = digits[:-3], digits[-3:]
    groups = []
    while len(head) > 2:
        groups.insert(0, head[-2:])
        head = head[:-2]
    if head:
        groups.insert(0, head)
    return f"{sign}₹{','.join(groups + [tail])}"


@dataclass(frozen=True)
class ClaimFacts:
    """Everything B2/B3 need about one new claim, gathered by the caller."""

    claim_type: str
    incident_date: str  # YYYY-MM-DD
    reported_at: str  # ISO datetime, IST, no timezone suffix (Part C)
    provided_documents: list[str]
    estimate_lines: list[payout_engine.LineItem]
    garage_network: bool
    policy: payout_engine.PolicyTerms
    approved_prior: int = 0  # approved claims this policy year, excluding this one (M-5)
    # (claim_id, status, incident_date) of every OTHER claim on the same
    # policy — DUPLICATE_SUSPECTED looks at these without touching the
    # database here; claim_id lets the reasoning cite which claim matched.
    sibling_claims: tuple[tuple[str, str, str], ...] = ()
    exclusions: tuple[str, ...] = ()  # M-6 evidence; never populated by the API


@dataclass
class TriageResult:
    matched_rule: str
    status: str
    flags: list[str]
    missing_documents: list[str]
    payout_inr: int
    breakdown: payout_engine.PayoutBreakdown
    ncb_at_stake_inr: int
    reasons: list[str]
    decision: dict  # the JSON object persisted on the claim row


def _compute_flags(facts: ClaimFacts, missing: list[str], breakdown) -> tuple[list[str], list[str]]:
    """B2 flags in table order, each with a human-readable reason. Flags are
    computed on EVERY new claim regardless of which rule eventually wins."""
    flags: list[str] = []
    reasons: list[str] = []
    incident = date.fromisoformat(facts.incident_date)
    policy = facts.policy

    days_after_start = (incident - date.fromisoformat(policy.start_date)).days
    if 0 <= days_after_start < _EARLY_CLAIM_DAYS:
        flags.append("EARLY_CLAIM")
        reasons.append(
            f"EARLY_CLAIM: incident {facts.incident_date} is {days_after_start} day(s) "
            f"after policy start {policy.start_date} (fewer than {_EARLY_CLAIM_DAYS})"
        )

    reported_date = date.fromisoformat(facts.reported_at.split("T")[0])
    days_after_incident = (reported_date - incident).days
    if days_after_incident > _LATE_INTIMATION_DAYS:
        flags.append("LATE_INTIMATION")
        reasons.append(
            f"LATE_INTIMATION: reported {reported_date.isoformat()}, "
            f"{days_after_incident} day(s) after the incident (more than {_LATE_INTIMATION_DAYS})"
        )

    duplicate = next(
        (
            (claim_id, status, incident_date)
            for claim_id, status, incident_date in facts.sibling_claims
            if status not in ("REJECTED", "AUTO_CLOSED")
            and abs((date.fromisoformat(incident_date) - incident).days) <= _DUPLICATE_WINDOW_DAYS
        ),
        None,
    )
    if duplicate is not None:
        flags.append("DUPLICATE_SUSPECTED")
        reasons.append(
            f"DUPLICATE_SUSPECTED: claim {duplicate[0]} on this policy (status {duplicate[1]}, "
            f"incident {duplicate[2]}) is within {_DUPLICATE_WINDOW_DAYS} day(s) of {facts.incident_date}"
        )

    gross = breakdown.gross_total_inr
    if facts.claim_type != "theft" and gross > _TOTAL_LOSS_FRACTION * facts.policy.idv_inr:
        flags.append("TOTAL_LOSS_CANDIDATE")
        reasons.append(
            f"TOTAL_LOSS_CANDIDATE: gross estimate {_inr(int(gross))} is more than 75% "
            f"of IDV {_inr(facts.policy.idv_inr)}"
        )

    if breakdown.estimated_payable_inr > _HIGH_VALUE_INR:
        flags.append("HIGH_VALUE")
        reasons.append(
            f"HIGH_VALUE: estimated payout {_inr(breakdown.estimated_payable_inr)} "
            f"is more than {_inr(_HIGH_VALUE_INR)}"
        )

    if facts.policy.zero_dep_addon and facts.approved_prior >= 2:
        flags.append("ZERO_DEP_EXHAUSTED")
        reasons.append(
            f"ZERO_DEP_EXHAUSTED: policy has the zero-dep add-on but "
            f"{facts.approved_prior} approved claim(s) already exist this policy year"
        )

    return flags, reasons


def evaluate(facts: ClaimFacts) -> TriageResult:
    """Run B2 then B3 on one new claim. The first matching rule wins."""
    missing = missing_documents(facts.claim_type, facts.provided_documents)
    breakdown = payout_engine.estimate_payout(
        claim_type=facts.claim_type,
        incident_date=facts.incident_date,
        policy=facts.policy,
        lines=facts.estimate_lines,
        approved_prior=facts.approved_prior,
    )
    ncb = payout_engine.ncb_at_stake_inr(facts.policy)
    flags, reasons = _compute_flags(facts, missing, breakdown)

    payout_inr = breakdown.estimated_payable_inr
    matched: str | None = None
    status: str | None = None
    rule_reason = ""

    # R1: policy not active on the incident date (M-7)
    if matched is None and not payout_engine.is_policy_active(facts.policy, facts.incident_date):
        matched, status = "R1", "REJECT_RECOMMENDED"
        payout_inr = 0
        flags = [RULE_FLAG_INACTIVE] + flags
        rule_reason = (
            f"R1: policy not active on {facts.incident_date} "
            f"(window {facts.policy.start_date} to {facts.policy.end_date}) "
            f"-> REJECT_RECOMMENDED, payout {_inr(0)}"
        )
        reasons.append(rule_reason)

    # R2: any exclusion applies (M-6)
    elif matched is None and facts.exclusions:
        matched, status = "R2", "REJECT_RECOMMENDED"
        payout_inr = 0
        flags = [RULE_FLAG_EXCLUSION] + flags
        rule_reason = (
            f"R2: exclusion applies ({', '.join(facts.exclusions)}) -> "
            f"REJECT_RECOMMENDED, payout {_inr(0)}"
        )
        reasons.append(rule_reason)

    # R3: any required document is missing
    elif matched is None and missing:
        matched, status = "R3", "DOCS_PENDING"
        rule_reason = f"R3: missing required document(s) {', '.join(missing)} -> DOCS_PENDING"
        reasons.append(rule_reason)

    # R4: theft, TOTAL_LOSS_CANDIDATE or HIGH_VALUE
    elif matched is None and (
        facts.claim_type == "theft" or "TOTAL_LOSS_CANDIDATE" in flags or "HIGH_VALUE" in flags
    ):
        matched, status = "R4", "SENIOR_REVIEW"
        why = (
            "theft"
            if facts.claim_type == "theft"
            else ", ".join(f for f in ("TOTAL_LOSS_CANDIDATE", "HIGH_VALUE") if f in flags)
        )
        rule_reason = f"R4: {why} -> SENIOR_REVIEW"
        reasons.append(rule_reason)

    # R5: EARLY_CLAIM, LATE_INTIMATION or DUPLICATE_SUSPECTED
    elif matched is None and any(
        f in flags for f in ("EARLY_CLAIM", "LATE_INTIMATION", "DUPLICATE_SUSPECTED")
    ):
        matched, status = "R5", "MANUAL_REVIEW"
        why = ", ".join(
            f for f in ("EARLY_CLAIM", "LATE_INTIMATION", "DUPLICATE_SUSPECTED") if f in flags
        )
        rule_reason = f"R5: {why} -> MANUAL_REVIEW"
        reasons.append(rule_reason)

    # R6: NCB at stake > 0 and payout < NCB at stake — customer decides
    elif matched is None and ncb > 0 and payout_inr < ncb:
        matched, status = "R6", "CUSTOMER_CONFIRMATION_PENDING"
        flags = flags + [FLAG_NCB_ADVISORY]
        rule_reason = (
            f"R6: payout {_inr(payout_inr)} is less than the NCB at stake {_inr(ncb)} "
            f"-> CUSTOMER_CONFIRMATION_PENDING, NCB_ADVISORY: the customer should decide "
            f"whether claiming is worth it"
        )
        reasons.append(rule_reason)

    # R7: payout <= 25,000 and network garage
    elif matched is None and payout_inr <= _FAST_TRACK_MAX_INR and facts.garage_network:
        matched, status = "R7", "FAST_TRACK_APPROVED"
        rule_reason = (
            f"R7: payout {_inr(payout_inr)} is at most {_inr(_FAST_TRACK_MAX_INR)} "
            f"and the garage is in the network -> FAST_TRACK_APPROVED"
        )
        reasons.append(rule_reason)

    # R8: anything else
    else:
        matched, status = "R8", "MANUAL_REVIEW"
        rule_reason = "R8: no earlier rule matched -> MANUAL_REVIEW"
        reasons.append(rule_reason)

    decision = {
        "flags": flags,
        "matched_rule": matched,
        "rule_outcome": rule_reason,
        "reasoning": reasons,
        "ncb_at_stake_inr": ncb,
        "payout_breakdown": payout_engine.breakdown_as_dict(breakdown),
    }
    if matched in ("R1", "R2"):
        decision["payout_override_inr"] = 0

    return TriageResult(
        matched_rule=matched,
        status=status,
        flags=flags,
        missing_documents=missing,
        payout_inr=payout_inr,
        breakdown=breakdown,
        ncb_at_stake_inr=ncb,
        reasons=reasons,
        decision=decision,
    )
