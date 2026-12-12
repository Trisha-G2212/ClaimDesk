"""Stage 11 dashboard-aggregate tests. Like the read-API tests, expectations
are computed from the fixture files and from live API responses — never
hard-coded to seed record IDs, so a DATA_DIR swap keeps them meaningful."""
import json
from collections import Counter
from pathlib import Path

from fastapi.testclient import TestClient

from app.main import app

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"
CLAIMS = json.loads((FIXTURES / "seed_claims.json").read_text(encoding="utf-8"))


def client() -> TestClient:
    return TestClient(app)


def test_summary_counts_match_the_claims_list(seeded):
    """The dashboard can never disagree with the queue it links to."""
    listed = client().get("/api/claims?limit=200").json()
    summary = client().get("/api/summary").json()

    assert summary["total"] == len(listed) == len(CLAIMS)
    assert sum(summary["by_status"].values()) == summary["total"]
    assert sum(summary["by_type"].values()) == summary["total"]

    statuses = Counter(c["status"] for c in listed)
    assert summary["settled"] == statuses.get("SETTLED", 0)
    assert summary["fast_track"] == statuses.get("FAST_TRACK_APPROVED", 0)
    assert summary["docs_pending"] == statuses.get("DOCS_PENDING", 0)

    review = {"MANUAL_REVIEW", "SENIOR_REVIEW", "CUSTOMER_CONFIRMATION_PENDING", "REJECT_RECOMMENDED"}
    assert summary["needs_review"] == sum(n for s, n in statuses.items() if s in review)
    terminal = {"SETTLED", "REJECTED", "AUTO_CLOSED"}
    assert summary["active"] == sum(n for s, n in statuses.items() if s not in terminal)


def test_summary_money_sums_persisted_engine_output_only(seeded):
    """Money on the dashboard is a sum of stored fields — no re-computation."""
    listed = client().get("/api/claims?limit=200").json()
    summary = client().get("/api/summary").json()

    assert summary["estimated_payable_total"] == sum(
        c["estimated_payable_inr"] or 0 for c in listed
    )
    assert summary["settled_paid_total"] == sum(
        ((c["flags"] or {}).get("payout_breakdown") or {}).get("estimated_payable_inr") or 0
        for c in listed
        if c["status"] == "SETTLED"
    )
    assert summary["zero_dep_claims"] == sum(
        1
        for c in listed
        if ((c["flags"] or {}).get("payout_breakdown") or {}).get("zero_dep_applied")
    )


def test_summary_trend_and_breach_shapes(seeded):
    listed = client().get("/api/claims?limit=200").json()
    summary = client().get("/api/summary").json()

    # 30 consecutive days, oldest first; counts must equal the claims whose
    # created_at falls inside the window (computed live, no hard-coded spans).
    dates = [day["date"] for day in summary["trend"]]
    assert len(dates) == 30
    assert dates == sorted(dates)
    window_start = dates[0]
    in_window = sum(1 for c in listed if c["created_at"][:10] >= window_start)
    assert sum(day["count"] for day in summary["trend"]) == in_window

    # Breaches are persisted SLA_BREACH notifications; a fresh seed has none,
    # and any listed id must be a real claim.
    assert summary["sla_breach_claim_ids"] == []
    assert isinstance(summary["sla_breach_claim_ids"], list)
