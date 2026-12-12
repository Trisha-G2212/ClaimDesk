"""Seed loader: DATA_DIR (default server/fixtures) -> SQLite.

Contract: the directory must contain policies.json, garages.json and
seed_claims.json — the same file names the official student kit uses, so
swapping datasets is a DATA_DIR change, never a code change (DECISION_LOG #7).

Seeding is idempotent: it runs only when the database is empty, so backend
restarts neither duplicate records nor overwrite live claim activity.
Reset drops all rows and reseeds inside a single transaction.
"""
import json
from pathlib import Path
from typing import Union

from sqlalchemy import delete
from sqlmodel import Session, select

from app.core.config import settings
from app.db.models import (
    Claim,
    ClaimDocument,
    ClaimEvent,
    EstimateLine,
    Garage,
    Notification,
    Policy,
)

SEED_FILE_NAMES = ("policies.json", "garages.json", "seed_claims.json")


def _resolve_dir(data_dir: Union[str, Path, None]) -> Path:
    return Path(data_dir) if data_dir else settings.data_dir


def load_seed_files(data_dir: Union[str, Path, None] = None) -> dict:
    """Read and validate the three seed files; fail fast before any write."""
    directory = _resolve_dir(data_dir)

    def _read(name: str):
        return json.loads((directory / name).read_text(encoding="utf-8"))

    data = {
        "policies": _read("policies.json"),
        "garages": _read("garages.json"),
        "claims": _read("seed_claims.json"),
    }
    for name, rows in data.items():
        if not isinstance(rows, list) or not rows:
            raise ValueError(f"{directory}: {name} must be a non-empty JSON array")
    return data


def seed_if_empty(session: Session, data_dir: Union[str, Path, None] = None) -> dict:
    """Seed the database if it has no policies/claims yet. Idempotent."""
    if _database_is_empty(session):
        counts = _seed(session, load_seed_files(data_dir))
        session.commit()
        return {"seeded": True, **counts}
    return {"seeded": False}


def reset_database(session: Session, data_dir: Union[str, Path, None] = None) -> dict:
    """Restore the database to exactly the seed state, transactionally:
    seed files are loaded and validated before anything is deleted, and the
    single commit happens only after all inserts succeed."""
    data = load_seed_files(data_dir)
    for model in (Notification, ClaimEvent, ClaimDocument, EstimateLine, Claim, Policy, Garage):
        session.exec(delete(model))
    counts = _seed(session, data)
    session.commit()
    return counts


def _database_is_empty(session: Session) -> bool:
    return (
        session.exec(select(Policy)).first() is None
        and session.exec(select(Claim)).first() is None
    )


def _seed(session: Session, data: dict) -> dict:
    policy_by_number: dict[str, Policy] = {}
    for row in data["policies"]:
        policy = Policy(**row)
        session.add(policy)
        policy_by_number[row["policy_number"]] = policy
    session.flush()  # assign ids before claims reference them

    garage_by_name: dict[str, Garage] = {}
    for row in data["garages"]:
        garage = Garage(**row)
        session.add(garage)
        garage_by_name[row["name"]] = garage
    session.flush()

    documents = estimate_lines = events = 0
    for row in data["claims"]:
        claim = Claim(
            claim_id=row["claim_id"],
            policy_id=policy_by_number[row["policy_number"]].id,
            garage_id=garage_by_name[row["garage"]].id,
            claim_type=row["claim_type"],
            incident_date=row["incident_date"],
            reported_at=row["reported_at"],
            description=row["description"],
            status=row["status"],
            estimated_payable_inr=row.get("estimated_payable_inr"),
            created_at=row["created_at"],
            status_updated_at=row["status_updated_at"],
        )
        session.add(claim)
        session.flush()

        for doc in row.get("documents", []):
            session.add(
                ClaimDocument(claim_id=claim.id, doc_type=doc["type"], provided=doc["provided"])
            )
            documents += 1
        for line in row.get("estimate_lines", []):
            session.add(
                EstimateLine(
                    claim_id=claim.id,
                    part=line["part"],
                    part_type=line["part_type"],
                    amount_inr=line["amount_inr"],
                )
            )
            estimate_lines += 1
        for event in row.get("events", []):
            session.add(
                ClaimEvent(
                    claim_id=claim.id,
                    actor=event["actor"],
                    kind=event["kind"],
                    from_status=event.get("from_status"),
                    to_status=event.get("to_status"),
                    note=event.get("note"),
                    created_at=event["created_at"],
                )
            )
            events += 1

    return {
        "policies": len(data["policies"]),
        "garages": len(data["garages"]),
        "claims": len(data["claims"]),
        "documents": documents,
        "estimate_lines": estimate_lines,
        "events": events,
    }
