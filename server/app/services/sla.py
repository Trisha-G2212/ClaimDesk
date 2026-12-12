"""B5 SLA job: reminders, auto-close, breach alerts — on demand with a given now.

The job only ever runs with an explicit `now` (the Part C endpoint, or a
scheduler feeding this same function), so every outcome is reproducible from
persisted timestamps and counters alone — no hidden clock, no LLM. All row
changes of one run commit together, and repeats are prevented by the S1
72-hour clock and the one-breach-per-episode guard, so running the job twice
with the same `now` never duplicates an action.
"""
from datetime import datetime, timedelta
import json

from sqlmodel import Session, select

from app.db.models import Claim, ClaimEvent, Notification
from app.services.notifications import (
    RECIPIENT_CUSTOMER,
    RECIPIENT_OPS_LEAD,
    write_notification,
)

REMINDER_LIMIT = 3
REMINDER_INTERVAL = timedelta(hours=72)  # S1: "at least 72 hours"
AUTO_CLOSE_AFTER = timedelta(days=15)  # S2: "at least 15 days"
BREACH_AFTER = timedelta(hours=48)  # S3: "more than 48 hours" — strict
BREACH_STATUSES = ("MANUAL_REVIEW", "SENIOR_REVIEW")


def parse_now(value: str) -> datetime:
    """The contract's `now` is an IST wall-clock string with no timezone
    suffix (Part C); tz-aware or unparsable values are rejected so every
    comparison stays naive and deterministic."""
    parsed = datetime.fromisoformat(value)
    if parsed.tzinfo is not None:
        raise ValueError("now must be a timezone-less IST datetime")
    return parsed


def _last_reminder_at(session: Session, claim: Claim) -> str | None:
    row = session.exec(
        select(Notification)
        .where(Notification.claim_id == claim.id, Notification.template == "REMINDER")
        .order_by(Notification.created_at.desc(), Notification.id.desc())
    ).first()
    return row.created_at if row else None


def _breach_rows(session: Session, claim: Claim) -> list[Notification]:
    return session.exec(
        select(Notification).where(
            Notification.claim_id == claim.id,
            Notification.template == "SLA_BREACH",
        )
    ).all()


def _breach_already_sent(claim: Claim, rows: list[Notification]) -> bool:
    """One SLA_BREACH per review episode: the breach names the episode it
    refers to (payload status + waiting_since = the status_updated_at it
    waited from), so comparing episodes — not timestamps — is exact even
    when the supplied `now` is far from the wall clock or two status changes
    land in the same second."""
    for row in rows:
        payload = json.loads(row.payload or "{}")
        if (
            payload.get("status") == claim.status
            and payload.get("waiting_since") == claim.status_updated_at
        ):
            return True
    return False


def run_sla(session: Session, now: str) -> list[dict]:
    """Apply S1-S3 to every claim in claim_id order; return the Part C
    actions list: [{"claim_id", "action": "REMINDER_SENT" | "AUTO_CLOSED" |
    "SLA_BREACH"}]."""
    now_dt = parse_now(now)
    now_str = now_dt.isoformat(timespec="seconds")
    actions: list[dict] = []

    claims = session.exec(select(Claim).order_by(Claim.claim_id)).all()
    for claim in claims:
        waiting = now_dt - datetime.fromisoformat(claim.status_updated_at)

        if claim.status == "DOCS_PENDING":
            last = _last_reminder_at(session, claim) or claim.status_updated_at
            since_reminder = now_dt - datetime.fromisoformat(last)

            # S1 — first, so a claim still inside its reminder cycle is never
            # auto-closed however long the total wait has been.
            if claim.reminders_sent < REMINDER_LIMIT and since_reminder >= REMINDER_INTERVAL:
                claim.reminders_sent += 1
                write_notification(
                    session,
                    claim_id=claim.id,
                    template="REMINDER",
                    recipient=RECIPIENT_CUSTOMER,
                    payload={
                        "message": "Please send the pending documents to keep your claim moving.",
                        "reminder_number": claim.reminders_sent,
                    },
                    now=now_str,
                )
                session.add(
                    ClaimEvent(
                        claim_id=claim.id,
                        actor="SYSTEM",
                        kind="REMINDER_SENT",
                        note=(
                            f"S1: reminder {claim.reminders_sent} of {REMINDER_LIMIT} "
                            f"sent — 72 hours since the last contact."
                        ),
                        created_at=now_str,
                    )
                )
                actions.append({"claim_id": claim.claim_id, "action": "REMINDER_SENT"})

            # S2 — only once the reminder cycle is exhausted.
            elif claim.reminders_sent >= REMINDER_LIMIT and waiting >= AUTO_CLOSE_AFTER:
                previous = claim.status
                claim.status = "AUTO_CLOSED"
                claim.status_updated_at = now_str
                write_notification(
                    session,
                    claim_id=claim.id,
                    template="AUTO_CLOSED",
                    recipient=RECIPIENT_CUSTOMER,
                    payload={
                        "message": (
                            "Your claim was closed because the requested documents "
                            "did not arrive. You can file again at any time."
                        ),
                    },
                    now=now_str,
                )
                session.add(
                    ClaimEvent(
                        claim_id=claim.id,
                        actor="SYSTEM",
                        kind="STATUS_CHANGED",
                        from_status=previous,
                        to_status="AUTO_CLOSED",
                        note=(
                            f"S2: auto-closed — {REMINDER_LIMIT} reminders sent and "
                            f"15 days with no documents."
                        ),
                        created_at=now_str,
                    )
                )
                actions.append({"claim_id": claim.claim_id, "action": "AUTO_CLOSED"})

        # S3 — an unattended review is a breach of the ops SLA, alerted once
        # per episode until someone acts on the claim.
        elif (
            claim.status in BREACH_STATUSES
            and waiting > BREACH_AFTER
            and not _breach_already_sent(claim, _breach_rows(session, claim))
        ):
            write_notification(
                session,
                claim_id=claim.id,
                template="SLA_BREACH",
                recipient=RECIPIENT_OPS_LEAD,
                payload={
                    "message": (
                        f"Claim {claim.claim_id} has been in {claim.status} for "
                        f"more than 48 hours."
                    ),
                    "status": claim.status,
                    "waiting_since": claim.status_updated_at,
                },
                now=now_str,
            )
            session.add(
                ClaimEvent(
                    claim_id=claim.id,
                    actor="SYSTEM",
                    kind="SLA_BREACH",
                    note=f"S3: {claim.status} for more than 48 hours — ops lead alerted.",
                    created_at=now_str,
                )
            )
            actions.append({"claim_id": claim.claim_id, "action": "SLA_BREACH"})

    session.commit()
    return actions


def sla_deadlines(claim: Claim, breach_rows: list[Notification]) -> dict | None:
    """The B5 clock for one claim, computed only from persisted timestamps and
    counters — the ops UI renders this instead of re-deriving SLA rules in the
    browser (one source of truth for the deadlines)."""
    if claim.status == "DOCS_PENDING":
        out = {
            "rule": "S1/S2",
            "reminders_sent": claim.reminders_sent,
            "reminder_limit": REMINDER_LIMIT,
            "next_reminder_at": None,
            "auto_close_at": None,
        }
        if claim.reminders_sent < REMINDER_LIMIT:
            # S1 clock: 72h since the LAST reminder, or since entry if none
            last_reminder = max(
                (n.created_at for n in claim.notifications if n.template == "REMINDER"),
                default=claim.status_updated_at,
            )
            out["next_reminder_at"] = (
                datetime.fromisoformat(last_reminder) + REMINDER_INTERVAL
            ).isoformat(timespec="seconds")
        else:
            # S2 clock: 15 days since the claim last moved
            out["auto_close_at"] = (
                datetime.fromisoformat(claim.status_updated_at) + AUTO_CLOSE_AFTER
            ).isoformat(timespec="seconds")
        return out
    if claim.status in BREACH_STATUSES:
        return {
            "rule": "S3",
            "breach_at": (
                datetime.fromisoformat(claim.status_updated_at) + BREACH_AFTER
            ).isoformat(timespec="seconds"),
            "breach_alerted": _breach_already_sent(claim, breach_rows),
        }
    return None
