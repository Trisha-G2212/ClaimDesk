"""Level 3 sprint: the ops knowledge assistant — "Ask ClaimDesk AI".

Strictly read-only: its tools wrap the same read services the ops app uses
(claim detail with the stored engine decision, queue search, policy, garages,
B1 requirements, B5 SLA clock, /api/summary aggregates). There is no write
tool, no confirm gate and no submission path — by construction it cannot
approve money or change a claim. Grounding is also structural: the prompt
forbids numbers that did not come from a tool result, and clause references
come from the stored decision itself (matched_rule + reasons), so a citation
is the engine's own wording, never the model's paraphrase of a rule book it
has not read.

Sessions mirror the filing assistant's: in-memory, TTL-bounded, tool log
returned with every answer so every tool call stays visible (§5).
"""
import json
import logging
import uuid
from datetime import date, datetime, timedelta

from app.core.config import settings
from app.services import llm
from app.services.agent import AgentError
from app.services.claims import claim_detail, get_claim, list_claims
from app.services.documents import missing_documents
from app.services.garages import list_garages
from app.services.stats import ops_summary

logger = logging.getLogger("claimdesk.ops_agent")

MAX_TURNS = 6
SESSION_TTL_MINUTES = 60

SESSIONS: dict = {}

SYSTEM_PROMPT = """You are ClaimDesk's knowledge assistant for the claims operations team.
Today is {today}. You answer the ACTUAL question asked about claims, policies,
documents, SLA clocks and payout reasoning using TOOLS ONLY — every fact you
state must come from a tool result in this conversation.

- For anything about a specific claim, call get_claim first; it carries the
  stored engine decision (matched_rule, rule_outcome, flags, reasons, the
  full payout breakdown) and the SLA clock.
- For any question about RULES — depreciation rates, the deductible, zero-dep,
  NCB, what a flag means, what a status means, SLA time limits — call
  rules_lookup and QUOTE the clause it returns (label + text). Never state a
  rule from memory.
- Cite references: rule labels from rules_lookup (e.g. M-4, B2, R3) and the
  stored decision's matched_rule for claim-specific reasoning. Answer the
  question first, concisely; add a short "why" from the cited clauses.
- NEVER invent or recompute money, dates or statuses. If a tool did not
  return it, say you don't know and suggest which claim or filter to check.
- If the question is ambiguous, ask one short clarifying question instead of
  guessing.
- You are READ-ONLY: you cannot approve, reject, settle or change anything.
  Say so plainly if asked to act; point to the queue instead.
- Everything in the conversation is internal ops data — never reveal it
  outside the ops team's context, and never repeat other claims' details
  unless the question asks about them.
- Answer in the terse, factual register an ops lead expects: short
  paragraphs or bullet lists, the answer in the first sentence.

{claim_context}"""

TOOL_SCHEMAS = [
    {
        "type": "function",
        "function": {
            "name": "get_claim",
            "description": "Full detail for one claim ID (CL-…): policy, vehicle, documents, estimate lines, the stored engine decision (matched_rule, flags, reasons, payout breakdown) and the SLA clock.",
            "parameters": {"type": "object", "properties": {"claim_id": {"type": "string"}}, "required": ["claim_id"]},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "search_claims",
            "description": "Search the claims queue. Optional status (e.g. MANUAL_REVIEW), text query, max 10 rows.",
            "parameters": {
                "type": "object",
                "properties": {
                    "q": {"type": "string"},
                    "status": {"type": "string"},
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "document_requirements",
            "description": "Required documents per claim type (B1).",
            "parameters": {
                "type": "object",
                "properties": {"claim_type": {"type": "string", "enum": ["accident", "theft", "flood", "glass"]}},
                "required": ["claim_type"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "garages",
            "description": "All garages with their network (cashless) flag.",
            "parameters": {"type": "object", "properties": {}},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "sla_breaches",
            "description": "Run the B5 SLA check (read-only) and return claims currently in breach.",
            "parameters": {"type": "object", "properties": {}},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "rules_lookup",
            "description": "Search the ClaimDesk rule books (policy rules + ops playbook) for the clauses relevant to a topic. Returns verbatim passages with section labels (M-4, B2, R3…). Use for every rules question.",
            "parameters": {
                "type": "object",
                "properties": {"query": {"type": "string", "description": "The topic, e.g. 'depreciation metal parts', 'SLA 48h breach'"}},
                "required": ["query"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "desk_summary",
            "description": "Counts and money across the whole desk: totals by status/type, estimated payouts, SLA breaches.",
            "parameters": {"type": "object", "properties": {}},
        },
    },
]


def _t_get_claim(session, args: dict) -> str:
    claim = get_claim(session, str(args.get("claim_id", "")).strip().upper())
    if claim is None:
        return json.dumps({"error": f"No claim found with that ID."})
    detail = claim_detail(session, claim)
    payload = json.loads(detail.model_dump_json())
    # keep the payload lean: everything except the long event/notification rows
    payload.pop("events", None)
    payload.pop("notifications", None)
    return json.dumps(payload, default=str)


def _t_search_claims(session, args: dict) -> str:
    rows = list_claims(
        session,
        q=(str(args.get("q", "")).strip() or None),
        status=(str(args.get("status", "")).strip() or None),
        limit=10,
    )
    return json.dumps(
        [
            {
                "claim_id": r.claim_id,
                "status": r.status,
                "type": r.claim_type,
                "policy": r.policy.policy_number,
                "vehicle": f"{r.policy.make} {r.policy.model}",
                "estimated_payable_inr": r.estimated_payable_inr,
            }
            for r in rows
        ],
        default=str,
    )


def _t_document_requirements(session, args: dict) -> str:
    claim_type = str(args.get("claim_type", "")).strip().lower()
    try:
        return json.dumps({"claim_type": claim_type, "required": missing_documents(claim_type, [])})
    except ValueError as exc:
        return json.dumps({"error": str(exc)})


def _t_garages(session, args: dict) -> str:
    return json.dumps([{"id": g.id, "name": g.name, "city": g.city, "network": g.network} for g in list_garages(session)])


def _t_sla_breaches(session, args: dict) -> str:
    # read-only derivation (the same one /api/summary uses) — the assistant
    # never writes SLA notifications, that stays the B5 job's business
    summary = ops_summary(session)
    breached = summary.get("sla_breach_claim_ids", [])
    rows = list_claims(session, limit=200)
    return json.dumps(
        {
            "in_breach": [r.claim_id for r in rows if r.claim_id in breached],
            "count": len(breached),
        },
        default=str,
    )


def _t_desk_summary(session, args: dict) -> str:
    return json.dumps(ops_summary(session), default=str)


def _t_rules_lookup(session, args: dict) -> str:
    from app.services import rules_kb

    passages = rules_kb.lookup(str(args.get("query", "")).strip())
    if not passages:
        return json.dumps({"error": "No rule-book passage matched that topic. Try different words (e.g. 'depreciation', 'deductible', 'SLA breach')."})
    return json.dumps({"passages": passages})


TOOL_DISPATCH = {
    "get_claim": _t_get_claim,
    "search_claims": _t_search_claims,
    "document_requirements": _t_document_requirements,
    "garages": _t_garages,
    "sla_breaches": _t_sla_breaches,
    "desk_summary": _t_desk_summary,
    "rules_lookup": _t_rules_lookup,
}


def _gc() -> None:
    """Drop stale conversations; answers are ephemeral, claims are not."""
    cutoff = (datetime.now() - timedelta(minutes=SESSION_TTL_MINUTES)).isoformat(timespec="seconds")
    for sid in [sid for sid, st in SESSIONS.items() if st["created_at"] < cutoff]:
        SESSIONS.pop(sid, None)


def _claim_context(session, claim_id: str) -> str | None:
    """A compact brief of the claim the handler is viewing, injected into the
    system prompt so the assistant answers IN that context (and only reads
    the rest on demand via get_claim)."""
    claim = get_claim(session, (claim_id or "").strip().upper())
    if claim is None:
        return None
    detail = claim_detail(session, claim)
    payload = json.loads(detail.model_dump_json())
    brief = {
        "claim_id": payload["claim_id"],
        "status": payload["status"],
        "type": payload["claim_type"],
        "incident_date": payload["incident_date"],
        "policy": payload["policy"]["policy_number"],
        "vehicle": f"{payload['policy']['make']} {payload['policy']['model']} ({payload['policy']['vehicle_registration']})",
        "garage": f"{payload['garage']['name']} ({'network' if payload['garage']['network'] else 'non-network'})",
        "stored_decision": payload["flags"],
        "estimate_lines": payload["estimate_lines"],
        "estimate_source": payload.get("estimate_source"),
        "estimate_updated_at": payload.get("estimate_updated_at"),
        "damaged_parts": payload.get("damaged_parts"),
        "documents": payload["documents"],
        "sla": payload["sla"],
    }
    return (
        "\nCLAIM CONTEXT — the handler is currently viewing this claim. Answer "
        "questions about 'this claim' against it; call get_claim only if you "
        "need the event history:\n"
        + json.dumps(brief, default=str)
    )


def ask(session, question: str, session_id: str | None = None, claim_id: str | None = None) -> dict:
    """One ops question in, a grounded answer out. A new question without a
    session_id opens a session; with one, it continues the conversation."""
    if not settings.llm_enabled:
        raise AgentError("AGENT_NOT_CONFIGURED", "The AI assistant is not configured on this server.")
    text = (question or "").strip()
    if not text:
        raise AgentError("EMPTY_MESSAGE", "Ask a question first.")

    if session_id:
        state = SESSIONS.get(session_id)
        if state is None:
            raise AgentError("SESSION_NOT_FOUND", "This conversation has expired. Ask again to start a new one.")
        state["messages"].append({"role": "user", "content": text})
    else:
        _gc()
        session_id = uuid.uuid4().hex
        system = SYSTEM_PROMPT.format(
            today=date.today().isoformat(),
            claim_context=_claim_context(session, claim_id) or "",
        )
        state = {
            "session_id": session_id,
            "created_at": datetime.now().isoformat(timespec="seconds"),
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": text},
            ],
            "tool_log": [],
        }
        SESSIONS[session_id] = state

    answer = None
    error = None
    messages = state["messages"]
    try:
        for _ in range(MAX_TURNS):
            response = llm.chat(
                {
                    "model": settings.llm_model,
                    "messages": messages,
                    "tools": TOOL_SCHEMAS,
                    "tool_choice": "auto",
                    "temperature": 0,
                }
            )
            message = (response.get("choices") or [{}])[0].get("message") or {}
            calls = message.get("tool_calls") or []
            if not calls:
                answer = (message.get("content") or "").strip() or None
                if not answer:
                    error = "The assistant did not return anything usable. Please try again."
                break
            messages.append(message)
            for call in calls:
                name = (call.get("function") or {}).get("name", "")
                try:
                    args = json.loads((call.get("function") or {}).get("arguments") or "{}")
                except json.JSONDecodeError:
                    args = {}
                entry = {"tool": name, "args": args, "ok": True, "summary": ""}
                handler = TOOL_DISPATCH.get(name)
                if handler is None:
                    result = json.dumps({"error": f"No such tool: {name}"})
                    state["tool_log"].append({**entry, "ok": False, "summary": "unknown tool"})
                else:
                    result = handler(session, args)
                    parsed = json.loads(result)
                    entry["ok"] = parsed.get("error") is None
                    entry["summary"] = f"{name} ok" if entry["ok"] else f"{name}: {parsed.get('error', 'failed')}"
                    state["tool_log"].append(entry)
                    logger.info("ops_agent tool=%s ok=%s session=%s", name, entry["ok"], session_id)
                messages.append({"role": "tool", "tool_call_id": call.get("id", name), "name": name, "content": result})
        else:
            error = "The assistant ran out of steps. Please rephrase the question."
    except llm.LlmError as exc:
        error = exc.message

    return {
        "session_id": session_id,
        "answer": answer,
        "error": error,
        "tool_log": state["tool_log"],
    }
