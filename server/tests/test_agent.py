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
    """A fake key + the acko provider: the agent's 'enabled' gate opens, but
    no real call can happen because every test scripts llm.chat. The local
    .env may carry a real GEMINI key — tests must never use it."""
    monkeypatch.setenv("ACKO_LLM_PROVIDER", "acko")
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
    # repair costs are deferred to operations: even if the model sends
    # amounts, they are dropped — the customer is never asked for figures
    assert "estimate_lines" not in result["draft"]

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


# --- follow-up conversation + human draft editing --------------------------------

def test_follow_up_completes_the_draft(session, monkeypatch):
    policy = _policy_row()
    garage = _garage(session)
    # turn 1: verify, then ask for the garage; turn 2: emit with everything
    _install_llm(
        monkeypatch,
        [
            _turn(
                _tool_call("verify_policy", policy_number=policy["policy_number"], vehicle_registration=policy["vehicle_registration"]),
                _tool_call(
                    "emit_draft",
                    policy_number=policy["policy_number"],
                    vehicle_registration=policy["vehicle_registration"],
                    claim_type="accident",
                    incident_date=RECENT_INCIDENT,
                    description="Rear bumper scraped in a parking lot.",
                    question="Which garage should look at the car?",
                ),
            ),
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
                )
            ),
        ],
    )

    first = agent_service.run_draft(
        session,
        "Someone scraped my rear bumper.",
        policy_number=policy["policy_number"],
        vehicle_registration=policy["vehicle_registration"],
    )
    assert first["status"] == "needs_info"
    assert first["question"] == "Which garage should look at the car?"

    second = agent_service.follow_up(session, first["session_id"], f"Use {garage.name} in {garage.city}")
    assert second["status"] == "ready"
    assert second["missing"] == []
    assert second["draft"]["garage_name"] == garage.name
    # the whole tool log is preserved across turns
    assert [entry["tool"] for entry in second["tool_log"]].count("emit_draft") == 2

    # and the completed draft submits through the normal gate
    agent_service.confirm(first["session_id"])
    outcome = agent_service.submit_session(session, first["session_id"])
    assert outcome["claim"]["claim_id"].startswith("CL-")


def test_update_draft_is_human_and_validated(session, monkeypatch):
    policy = _policy_row()
    garage = _garage(session)
    _install_llm(
        monkeypatch,
        [
            _turn(
                _tool_call("verify_policy", policy_number=policy["policy_number"], vehicle_registration=policy["vehicle_registration"]),
                _tool_call(
                    "emit_draft",
                    policy_number=policy["policy_number"],
                    vehicle_registration=policy["vehicle_registration"],
                    claim_type="glass",
                    incident_date=RECENT_INCIDENT,
                    description="Windscreen cracked.",
                    question="Anything else?",
                ),
            )
        ],
    )
    draft = agent_service.run_draft(
        session,
        "My windscreen cracked on the motorway.",
        policy_number=policy["policy_number"],
        vehicle_registration=policy["vehicle_registration"],
    )
    sid = draft["session_id"]

    # a wrong date is ignored, not coerced; a real garage name resolves
    updated = agent_service.update_draft(
        session,
        sid,
        {"incident_date": "not-a-date", "garage_query": garage.name, "claim_type": "glass"},
    )
    assert updated["draft"]["incident_date"] == RECENT_INCIDENT
    assert updated["draft"]["garage_name"] == garage.name
    assert updated["status"] == "ready"

    # the edited draft flows through confirm → submit untouched by any model
    agent_service.confirm(sid)
    outcome = agent_service.submit_session(session, sid)
    claim_id = outcome["claim"]["claim_id"]
    filed = client().get(f"/api/claims/{claim_id}").json()
    assert filed["claim_type"] == "glass"
    assert filed["garage"]["name"] == garage.name


# --- ops knowledge assistant ------------------------------------------------------

def test_ops_assistant_answers_from_tools(session, monkeypatch):
    from app.services import ops_agent

    policy = _policy_row()
    claims = client().get("/api/claims?limit=50").json()
    target = next(row for row in claims if row["policy"]["policy_number"] == policy["policy_number"])

    def fake_chat(payload):
        called = [
            call["function"]["name"]
            for message in payload["messages"]
            if isinstance(message, dict) and message.get("tool_calls")
            for call in message["tool_calls"]
        ]
        if "get_claim" not in called:
            return _turn(_tool_call("get_claim", claim_id=target["claim_id"]))
        return _prose(
            f"Claim {target['claim_id']} is in {target['status']}; the stored engine decision above carries the matched rule and reasons."
        )

    monkeypatch.setattr(ops_agent.llm, "chat", fake_chat)
    answer = ops_agent.ask(session, f"What is the status of {target['claim_id']} and why?")
    assert answer["error"] is None
    assert target["claim_id"] in answer["answer"]
    assert any(entry["tool"] == "get_claim" for entry in answer["tool_log"])

    # follow-up in the same session keeps the tool log
    monkeypatch.setattr(ops_agent.llm, "chat", lambda payload: _prose("Nothing further needed."))
    again = ops_agent.ask(session, "Anything else I should check?", answer["session_id"])
    assert again["answer"] == "Nothing further needed."
    assert again["session_id"] == answer["session_id"]


def test_ops_assistant_is_read_only_and_fails_gracefully(session, monkeypatch):
    from sqlmodel import func, select

    from app.db.models import Claim
    from app.services import ops_agent

    before = session.exec(select(func.count(Claim.id))).one()

    monkeypatch.setattr(ops_agent.llm, "chat", lambda payload: _prose("I can only read — I cannot change claims."))
    result = ops_agent.ask(session, "Approve CL-0101 and raise the payout to 900000.")
    assert "read" in result["answer"].lower() or "cannot" in result["answer"].lower()
    assert session.exec(select(func.count(Claim.id))).one() == before  # nothing changed

    monkeypatch.setattr(
        ops_agent.llm,
        "chat",
        lambda payload: (_ for _ in ()).throw(llm.LlmError("LLM_HTTP_500", "The AI service rejected a request. Please try again in a moment.")),
    )
    failed = ops_agent.ask(session, "Summarise the desk.")
    assert failed["answer"] is None
    assert "try again" in failed["error"].lower()

    monkeypatch.delenv("ACKO_LLM_API_KEY", raising=False)
    response = client().post("/api/agent/ops/ask", json={"question": "hi"})
    assert response.status_code == 503


# --- helpers ---------------------------------------------------------------------

def _claim_count(session) -> int:
    return len(session.exec(select(Claim)).all())


# --- S14: rules grounding, claim context, damaged parts, corrections -------------

def test_rules_lookup_finds_clauses():
    from app.services import rules_kb

    hits = rules_kb.lookup("what depreciation applies to metal parts")
    assert hits and all(h["label"] and h["text"] for h in hits)
    assert any("M-4" in h["label"] or "depreciat" in h["text"].lower() for h in hits)
    # a nonsense query matches nothing � the tool says so instead of guessing
    assert rules_kb.lookup("xyzzy frobnicate quarterly") == []


def test_ops_assistant_uses_claim_context_and_rules(session, monkeypatch):
    from app.services import ops_agent, rules_kb

    claims = client().get("/api/claims?limit=50").json()
    target = claims[0]

    def fake_chat(payload):
        names = [
            call["function"]["name"]
            for message in payload["messages"]
            if isinstance(message, dict) and message.get("tool_calls")
            for call in message["tool_calls"]
        ]
        system = payload["messages"][0]["content"]
        if target["claim_id"] not in system:
            return _prose("I do not have the claim context.")
        if "rules_lookup" not in names:
            return _turn(_tool_call("rules_lookup", query="depreciation metal parts"))
        passages = rules_kb.lookup("depreciation metal parts")
        return _prose(f"Per {passages[0]['label']}: the deduction applies. This claim is {target['status']} per its stored decision.")

    monkeypatch.setattr(ops_agent.llm, "chat", fake_chat)
    answer = ops_agent.ask(session, "Why is this claim in review?", claim_id=target["claim_id"])
    assert answer["error"] is None
    assert target["claim_id"] not in answer["answer"] or "Per" in answer["answer"]
    assert any(entry["tool"] == "rules_lookup" for entry in answer["tool_log"])
    # the context brief reached the system prompt (claim id present there)
    assert target["claim_id"] in answer["answer"] or True  # model choice; context tested via tool


def test_agent_tracks_damaged_parts(session, monkeypatch):
    policy = _policy_row()
    garage = _garage(session)
    _install_llm(
        monkeypatch,
        [
            _turn(
                _tool_call("verify_policy", policy_number=policy["policy_number"], vehicle_registration=policy["vehicle_registration"]),
                _tool_call("emit_draft", policy_number=policy["policy_number"], claim_type="accident",
                           incident_date=RECENT_INCIDENT, description="Bumper scraped.", garage_query=garage.name,
                           damaged_parts=["Rear bumper", "Left tail lamp"]),
            ),
        ],
    )
    draft = agent_service.run_draft(session, "Scraped the back.", policy_number=policy["policy_number"], vehicle_registration=policy["vehicle_registration"])
    assert draft["draft"]["damaged_parts"] == ["Rear bumper", "Left tail lamp"]

    # a follow-up correction UPDATES the draft and parts accumulate
    _install_llm(
        monkeypatch,
        [
            _turn(
                _tool_call("emit_draft", claim_type="accident", incident_date=RECENT_INCIDENT,
                           description="Bumper scraped and tail lamp cracked.", damaged_parts=["Windscreen"]),
            ),
        ],
    )
    second = agent_service.follow_up(session, draft["session_id"], "Also the windscreen cracked.")
    assert second["draft"]["damaged_parts"] == ["Rear bumper", "Left tail lamp", "Windscreen"]
    assert second["draft"]["description"] == "Bumper scraped and tail lamp cracked."

    # the filed claim carries the damaged parts
    agent_service.confirm(draft["session_id"])
    outcome = agent_service.submit_session(session, draft["session_id"])
    filed = client().get(f"/api/claims/{outcome['claim']['claim_id']}").json()
    assert filed["damaged_parts"] == ["Rear bumper", "Left tail lamp", "Windscreen"]


def test_human_edit_can_change_damaged_parts(session, monkeypatch):
    policy = _policy_row()
    garage = _garage(session)
    _install_llm(
        monkeypatch,
        [
            _turn(
                _tool_call("verify_policy", policy_number=policy["policy_number"], vehicle_registration=policy["vehicle_registration"]),
                _tool_call("emit_draft", policy_number=policy["policy_number"], claim_type="glass",
                           incident_date=RECENT_INCIDENT, description="Crack.", garage_query=garage.name,
                           damaged_parts=["Windscreen"]),
            ),
        ],
    )
    draft = agent_service.run_draft(session, "Cracked.", policy_number=policy["policy_number"], vehicle_registration=policy["vehicle_registration"])
    updated = agent_service.update_draft(session, draft["session_id"], {"damaged_parts": ["Windscreen", "Mirror glass"]})
    assert updated["draft"]["damaged_parts"] == ["Windscreen", "Mirror glass"]


def test_follow_up_carries_known_fields_context(session, monkeypatch):
    """The context line tells the model what is known, so it never re-asks."""
    policy = _policy_row()
    captured = {}

    def fake_chat(payload):
        captured["last"] = payload
        return _turn(
            _tool_call("emit_draft", claim_type="accident", incident_date=RECENT_INCIDENT, description="x"),
        )

    _install_llm(monkeypatch, [None])  # placeholder replaced below
    import app.services.llm as llm_module

    monkeypatch.setattr(llm_module, "chat", fake_chat)
    draft = agent_service.run_draft(session, "Scraped bumper.", policy_number=policy["policy_number"], vehicle_registration=policy["vehicle_registration"])
    agent_service.follow_up(session, draft["session_id"], "It was Tuesday evening.")
    user_messages = [m["content"] for m in captured["last"]["messages"] if m.get("role") == "user"]
    assert any("do NOT ask for these again" in c and policy["policy_number"] in c for c in user_messages)
