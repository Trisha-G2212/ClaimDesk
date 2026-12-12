"""B4 notification outbox: exactly the templates the playbook defines.

Rows are written inside the same transaction as the event that triggers
them, so a claim and its customer messages are always consistent. Dedup:
- status-entry templates (DOCS_MISSING, APPROVED, NCB_ADVISORY) once per
  claim — re-entering a status never re-spams the customer;
- REMINDER repeats are legitimate and governed by the S1 clock (B5);
- SLA_BREACH is once per review episode (guarded in services/sla.py);
- REJECT_RECOMMENDED and REJECTED produce NO automatic message (B4): a human
  must confirm a rejection before the customer is told, and the playbook
  defines no rejection template to send even then.
"""
import json

from sqlmodel import Session, select

from app.db.models import Claim, Notification
from app.services.documents import missing_documents
from app.services.payout import PolicyTerms, ncb_at_stake_inr

RECIPIENT_CUSTOMER = "CUSTOMER"
RECIPIENT_OPS_LEAD = "OPS_LEAD"

# B4: the only statuses whose ENTRY has a defined customer template. Every
# other status (SUBMITTED, REJECT_RECOMMENDED, REJECTED, APPROVED, SETTLED,
# MANUAL_REVIEW, SENIOR_REVIEW, AUTO_CLOSED outside the SLA job) maps to no
# automatic message — nothing is invented beyond this table.
STATUS_ENTRY_TEMPLATES = {
    "DOCS_PENDING": "DOCS_MISSING",
    "FAST_TRACK_APPROVED": "APPROVED",
    "CUSTOMER_CONFIRMATION_PENDING": "NCB_ADVISORY",
}


def notification_exists(session: Session, claim_id: int, template: str) -> bool:
    return (
        session.exec(
            select(Notification).where(
                Notification.claim_id == claim_id,
                Notification.template == template,
            )
        ).first()
        is not None
    )


def write_notification(
    session: Session,
    *,
    claim_id: int,
    template: str,
    recipient: str,
    payload: dict,
    now: str,
    once_per_claim: bool = False,
) -> Notification | None:
    """Append one outbox row; None when the dedup rule suppresses it."""
    if once_per_claim and notification_exists(session, claim_id, template):
        return None
    row = Notification(
        claim_id=claim_id,
        template=template,
        recipient=recipient,
        payload=json.dumps(payload, ensure_ascii=False, sort_keys=True),
        created_at=now,
    )
    session.add(row)
    return row


def _ncb_at_stake(claim: Claim) -> int:
    """M-9 amount from the policy row — the single source, so the advisory is
    the same however the claim reached CUSTOMER_CONFIRMATION_PENDING."""
    policy = claim.policy
    return ncb_at_stake_inr(
        PolicyTerms(
            first_registration_date=policy.first_registration_date,
            idv_inr=policy.idv_inr,
            start_date=policy.start_date,
            end_date=policy.end_date,
            zero_dep_addon=policy.zero_dep_addon,
            ncb_percent=policy.ncb_percent,
            base_od_premium_inr=policy.base_od_premium_inr,
        )
    )


def _status_payload(claim: Claim, template: str) -> dict:
    if template == "DOCS_MISSING":  # B4: "listing the missing documents"
        provided = [d.doc_type for d in claim.documents if d.provided]
        return {
            "message": "Documents are needed before your claim can move ahead.",
            "missing_documents": missing_documents(claim.claim_type, provided),
        }
    if template == "APPROVED":  # B4: "with the amount"
        return {
            "message": "Good news — your claim is approved.",
            "amount_inr": claim.estimated_payable_inr,
        }
    # NCB_ADVISORY: B4: "with the payout and the NCB at stake"
    return {
        "message": (
            "Please decide whether to go ahead: the payout is less than the "
            "no-claim bonus you would lose at renewal."
        ),
        "payout_inr": claim.estimated_payable_inr,
        "ncb_at_stake_inr": _ncb_at_stake(claim),
    }


def notify_filing(session: Session, claim: Claim, *, now: str) -> None:
    """B4: every new claim gets an ACK; its triaged status then adds the
    matching template when one is defined."""
    write_notification(
        session,
        claim_id=claim.id,
        template="ACK",
        recipient=RECIPIENT_CUSTOMER,
        payload={
            "message": "We have received your claim and our team is looking at it.",
            "claim_id": claim.claim_id,
        },
        now=now,
    )
    notify_status_entry(session, claim, now=now)


def notify_status_entry(session: Session, claim: Claim, *, now: str) -> None:
    """The B4 template for a claim ENTERING a status, however it got there
    (engine triage at filing or an ops decision) — at most once per claim."""
    template = STATUS_ENTRY_TEMPLATES.get(claim.status)
    if template is None:
        return  # incl. REJECT_RECOMMENDED: no automatic message, ever
    write_notification(
        session,
        claim_id=claim.id,
        template=template,
        recipient=RECIPIENT_CUSTOMER,
        payload=_status_payload(claim, template),
        now=now,
        once_per_claim=True,
    )
