"""Stage 12 (Level 3) agent tests. The LLM is always a scripted fake â€” the
suite never touches the network and never spends credit. What's under test
is the agent's contract with the model: bounded loop, tools that wrap real
services, missing-question honesty, and the human confirmation gate that the
model cannot bypass.

Fixture facts are read from server/fixtures like the other suites; nothing
is hard-coded to a specific seed row.
"""
import json
from datetime import date, timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlmodel import select

from app.db.models import Claim, Garage
from app.main import app
from app.services import agent as agent_service
from app.services import llm

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"
POLICIES = json.loads((FIXTURES / "policies.json").read_text(encoding="utf-8"))

RECENT_INCIDENT = (date.today() - timedelta(days=2)).isoformat()


def client() -> TestClient:
    return TestClient(app)


@pytest.fixture(autouse=True)
def llm_key(monkeypatch):
    """A fake key: the agent's 'enabled' gate opens, but no real call can
    happen because every test scripts llm.chat."""
    monkeypatch.setenv("ACKO_LLM_API_KEY", "test-key-for-suite")


@pytest.fixture()
def session(engine, seeded):
    """A Session over the seeded database (conftest's `seeded` returns the
    seed report, not a Session)."""
    from sqlmodel import Session

    with Session(engine) as s:
        yield s


def _tool_call(name: str, **args):
    return {"id": f"call_{name}", "type": "function", "function": {"name": name, "arguments": json.dumps(args)}}


def _turn(*calls):
    return {"choices": [{"message": {"role": "assistant", "content": None, "tool_calls": list(calls)}}]}


def _prose(text: str):
    return {"choices": [{"message": {"role": "assistant", "content": text, "tool_calls": []}}]}


def _install_llm(monkeypatch, turns):
    """A scripted model: each entry is one assistant turn."""
    calls = {"count": 0}

    def fake_chat(payload):
        index = min(calls["count"], len(turns) - 1)
        calls["count"] += 1
        turn = turns[index]
        if isinstance(turn, Exception):
            raise turn
        return turn

    monkeypatch.setattr(llm, "chat", fake_chat)
    return calls


def _policy_row():
    return POLICIES[0]


def _garage(session) -> Garage:
    return session.exec(select(Garage)).first()


# --- draft: the happy path -------------------------------------------------------

def test_draft_happy_path(session, monkeypatch):
    policy = _policy_row()
    garage = _garage(session)
    _install_llm(
        monkeypatch,
        [
            _turn(_tool_call("verify_policy", policy_number=policy["policy_number"], vehicle_registration=policy["vehicle_registration"])),
            _turn(_tool_call("find_garage", query=garage.name), _tool_call("document_requirements", claim_type="accident")),
            _turn(
                _tool_call(
                    "emit_draft",
                    policy_number=policy["policy_number"],
                    vehicle_registration=policy["vehicle_registration"],
                    claim_type="accident",
                    incident_date=RECENT_INCIDENT,
                    description="Rear bumper scraped in a parking lot.",
                    garage_query=garage.name,
                    documents=["RC", "PHOTOS"],
                    estimate_lines=[{"part": "Rear bumper", "part_type": "metal", "amount_inr": 8000}],
                )
            ),
        ],
    )

    result = agent_service.run_draft(
        session,
        "Last night someone scraped my car's rear bumper in the parking lot.",
        policy_number=policy["policy_number"],
        vehicle_registration=policy["vehicle_registration"],
    )

    # everything the customer can give was absorbed; nothing invented
    assert result["status"] == "ready"
    assert result["missing"] == []
    assert result["draft"]["claim_type"] == "accident"
    assert result["draft"]["incident_date"] == RECENT_INCIDENT
    assert result["draft"]["garage_name"] == garage.name
    assert result["question"] is None

    # the estimate came from the REAL engine: docs-incomplete accident is R3
    assert result["estimate"] is not None
    assert result["estimate"]["status"] == "DOCS_PENDING"
    assert isinstance(result["estimate"]["estimated_payable_inr"], int)
    assert result["estimate"]["matched_rule"]
    assert result["estimate"]["missing_documents"] == ["DRIVING_LICENCE", "REPAIR_ESTIMATE"]

    # every tool call is visible, in order, with a human summary
    log_names = [entry["tool"] for entry in result["tool_log"]]
    assert log_names == ["verify_policy", "find_garage", "document_requirements", "emit_draft"]
    assert result["tool_log"][0]["ok"] is True


def test_draft_asks_instead_of_inventing(session, monkeypatch):
    _install_llm(
        monkeypatch,
        [
            _turn(
                _tool_call(
                    "emit_draft",
                    claim_type="hail",  # not a real type
                    incident_date="sometime last week",  # not a date
                    description="Something happened.",
                    garage_query="Galaxy Motors",  # matches no garage
                    estimate_lines=[{"part": "Roof", "part_type": "unobtanium", "amount_inr": 500}],
                )
            )
        ],
    )

    result = agent_service.run_draft(session, "Something happened to my car.")

    assert result["status"] == "needs_info"
    # unknown values were dropped, never coerced into facts
    assert "claim_type" not in result["draft"]
    assert "incident_date" not in result["draft"]
    assert "garage_name" not in result["draft"]
    assert result["draft"].get("estimate_lines") is None
    assert result["estimate"] is None
    # and the questions say exactly what a human would need to answer
    assert any("policy number" in item.lower() for item in result["missing"])
    assert any("accident, theft, flood or glass" in item for item in result["missing"])
    assert any("date" in item.lower() for item in result["missing"])
    assert any("garage" in item.lower() for item in result["missing"])


def test_draft_relays_prose_question(session, monkeypatch):
    _install_llm(monkeypatch, [_prose("Where exactly did the accident happen, and when?")])
    result = agent_service.run_draft(session, "I crashed my car.")
    assert result["status"] == "needs_info"
    assert result["question"] == "Where exactly did the accident happen, and when?"
    assert result["estimate"] is None


# --- the confirmation gate -------------------------------------------------------

def _ready_draft(session, monkeypatch):
    """A complete draft via the scripted happy path; returns its session id."""
    policy = _policy_row()
    garage = _garage(session)
    _install_llm(
        monkeypatch,
        [
            _turn(_tool_call("verify_policy", policy_number=policy["policy_number"], vehicle_registration=policy["vehicle_registration"])),
            _turn(
                _tool_call(
                    "emit_draft",
                    policy_number=policy["policy_number"],
                    vehicle_registration=policy["vehicle_registration"],
                    claim_type="accident",
                    incident_date=RECENT_INCIDENT,
                    description="Rear bumper scraped in a parking lot.",
                    garage_query=garage.name,
                    documents=["RC", "DRIVING_LICENCE", "REPAIR_ESTIMATE", "PHOTOS"],
                    estimate_lines=[{"part": "Rear bumper", "part_type": "metal", "amount_inr": 8000}],
                )
            ),
        ],
    )
    return agent_service.run_draft(
        session,
        "Someone scraped my rear bumper in the parking lot.",
        policy_number=policy["policy_number"],
        vehicle_registration=policy["vehicle_registration"],
    )


def test_submit_requires_customer_confirmation(session, monkeypatch):
    draft = _ready_draft(session, monkeypatch)
    sid = draft["session_id"]

    # the model's own tool refuses while unconfirmed...
    refused = agent_service.TOOL_DISPATCH["submit_claim"](session, {"session_id": sid, "confirmed": False, "draft": draft["draft"]}, {})
    assert json.loads(refused)["submitted"] is False

    # ...and so does the HTTP path
    response = client().post("/api/agent/submit", json={"session_id": sid})
    assert response.status_code == 409

    claims_before = _claim_count(session)
    agent_service.confirm(sid)
    outcome = agent_service.submit_session(session, sid)
    assert outcome["claim"]["claim_id"].startswith("CL-")
    assert _claim_count(session) == claims_before + 1

    # one-shot: the session is gone after filing
    response = client().post("/api/agent/submit", json={"session_id": sid})
    assert response.status_code == 404


def test_confirm_refuses_while_missing(session, monkeypatch):
    _install_llm(monkeypatch, [_turn(_tool_call("emit_draft", description="Something happened."))])
    draft = agent_service.run_draft(session, "Something happened.")
    response = client().post("/api/agent/confirm", json={"session_id": draft["session_id"]})
    assert response.status_code == 409
    assert "need" in response.json()["detail"].lower()


def test_model_cannot_file_without_confirmation(session, monkeypatch):
    policy = _policy_row()
    garage = _garage(session)
    _install_llm(
        monkeypatch,
        [
            _turn(_tool_call("verify_policy", policy_number=policy["policy_number"], vehicle_registration=policy["vehicle_registration"])),
            _turn(_tool_call("submit_claim")),  # the model jumps the gun
            _turn(
                _tool_call(
                    "emit_draft",
                    policy_number=policy["policy_number"],
                    vehicle_registration=policy["vehicle_registration"],
                    claim_type="accident",
                    incident_date=RECENT_INCIDENT,
                    description="Rear bumper scraped in a parking lot.",
                    garage_query=garage.name,
                )
            ),
        ],
    )
    claims_before = _claim_count(session)
    result = agent_service.run_draft(
        session,
        "Someone scraped my rear bumper.",
        policy_number=policy["policy_number"],
        vehicle_registration=policy["vehicle_registration"],
    )
    # the refusal is on the log for the customer to see; nothing was filed
    submit_entry = next(entry for entry in result["tool_log"] if entry["tool"] == "submit_claim")
    assert submit_entry["ok"] is False
    assert _claim_count(session) == claims_before


# --- failure handling ------------------------------------------------------------

def test_llm_failure_is_graceful(session, monkeypatch):
    _install_llm(monkeypatch, [llm.LlmError("LLM_UNREACHABLE", "The AI service is not reachable right now. Please try again in a moment.")])
    result = agent_service.run_draft(session, "I crashed my car.")
    assert result["status"] == "error"
    assert "not reachable" in result["error"]
    assert result["estimate"] is None

    # and over HTTP it reads as a friendly error state, not a stack trace
    response = client().post("/api/agent/draft", json={"description": "I crashed my car."})
    assert response.status_code == 200
    assert response.json()["status"] == "error"
    assert "try again" in response.json()["error"].lower()


def test_agent_disabled_without_key(session, monkeypatch):
    monkeypatch.delenv("ACKO_LLM_API_KEY", raising=False)
    response = client().post("/api/agent/draft", json={"description": "I crashed my car."})
    assert response.status_code == 503
    assert "not configured" in response.json()["detail"].lower()


def test_loop_is_bounded(session, monkeypatch):
    _install_llm(monkeypatch, [_turn(_tool_call("find_garage", query="garage"))])  # every turn the same call
    result = agent_service.run_draft(session, "My windscreen cracked.")
    assert result["status"] == "error"
    assert "steps" in result["error"]
    # the loop really stopped: at most MAX_TURNS model turns, each logged
    assert [entry["tool"] for entry in result["tool_log"]].count("find_garage") == agent_service.MAX_TURNS


def test_unknown_tool_is_logged_not_fatal(session, monkeypatch):
    _install_llm(
        monkeypatch,
        [
            _turn(_tool_call("read_the_database")),  # a hallucinated tool name
            _prose("I need more details."),
        ],
    )
    result = agent_service.run_draft(session, "I crashed my car.")
    assert result["tool_log"][0]["tool"] == "read_the_database"
    assert result["tool_log"][0]["ok"] is False
    assert result["status"] == "needs_info"


# --- helpers ---------------------------------------------------------------------

def _claim_count(session) -> int:
    return len(session.exec(select(Claim)).all())
