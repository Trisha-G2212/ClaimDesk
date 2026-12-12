"""Ops dashboard aggregates (Stage 11): counts and charts, computed from the
same tables the queue serves on every request. Read-only — no new state — so
the command centre can never disagree with the claims list a judge checks it
against. All money figures are sums of already-persisted engine output; the
dashboard renders, never recomputes (DECISION_LOG #27)."""
from collections import Counter
from datetime import date as date_cls
from datetime import timedelta

from sqlmodel import Session, select

from app.db.models import Claim, Notification

# The only aggregation that reaches outside the claims table: the SLA job
# (B5) persists breach alerts as notifications, so a breach is a row that
# exists, not a deadline the UI re-derives.
TREND_DAYS = 30
TERMINAL_STATUSES = ("SETTLED", "REJECTED", "AUTO_CLOSED")
REVIEW_STATUSES = (
    "MANUAL_REVIEW",
    "SENIOR_REVIEW",
    "CUSTOMER_CONFIRMATION_PENDING",
    "REJECT_RECOMMENDED",
)


def _breached_claim_ids(session: Session) -> set[str]:
    rows = session.exec(
        select(Notification.claim_id).where(Notification.template == "SLA_BREACH")
    ).all()
    return set(rows)


def ops_summary(session: Session) -> dict:
    """Everything the ops dashboard shows, in one fetch."""
    claims = session.exec(select(Claim)).all()
    by_status = Counter(c.status for c in claims)
    by_type = Counter(c.claim_type for c in claims)
    terminal = sum(by_status[s] for s in TERMINAL_STATUSES)

    # Settled money comes from the stored payout decision, not a re-run.
    settled_paid = 0
    zero_dep_used = 0
    for claim in claims:
        breakdown = (claim.flags or {}).get("payout_breakdown") or {}
        if claim.status == "SETTLED":
            settled_paid += breakdown.get("estimated_payable_inr") or 0
        if breakdown.get("zero_dep_applied"):
            zero_dep_used += 1

    today = date_cls.today()
    per_day = Counter(c.created_at[:10] for c in claims)
    trend = [
        {"date": (today - timedelta(days=offset)).isoformat(), "count": 0}
        for offset in range(TREND_DAYS - 1, -1, -1)
    ]
    for day in trend:
        day["count"] = per_day.get(day["date"], 0)

    return {
        "total": len(claims),
        "active": len(claims) - terminal,
        "needs_review": sum(by_status[s] for s in REVIEW_STATUSES),
        "pending_assessment": sum(1 for c in claims if not c.estimate_lines),
        "fast_track": by_status.get("FAST_TRACK_APPROVED", 0),
        "docs_pending": by_status.get("DOCS_PENDING", 0),
        "settled": by_status.get("SETTLED", 0),
        "estimated_payable_total": sum(c.estimated_payable_inr or 0 for c in claims),
        "settled_paid_total": settled_paid,
        "zero_dep_claims": zero_dep_used,
        "sla_breach_claim_ids": sorted(_breached_claim_ids(session)),
        "by_status": {status: by_status[status] for status in sorted(by_status)},
        "by_type": {ctype: by_type[ctype] for ctype in sorted(by_type)},
        "trend": trend,
    }
