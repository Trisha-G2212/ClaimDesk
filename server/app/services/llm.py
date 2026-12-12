"""Stage 12 / Level 3: the thinnest possible LLM client, two providers deep.

`chat(payload)` speaks the OpenAI chat-completions request shape internally —
that is what the agent loops (services/agent.py, services/ops_agent.py) are
written against — and dispatches on `settings.llm_provider`:

- "acko" (default): the buildathon's OpenAI-compatible gateway, Bearer auth.
- "gemini": Google's Generative Language API. The request is translated to
  `contents`/`functionDeclarations` and the response translated back, so the
  agent loops never learn a second wire format. Function calling maps 1:1
  (tool_calls <-> functionCall/functionResponse), which keeps structured
  extraction and tool use identical across providers.

Only this module knows an endpoint or key exists. Keys travel exclusively in
auth headers (never URL query strings, never logs, never the frontend); they
come from the environment and this repo stays public. Failures raise LlmError
with a stable machine code plus a human message, so the agent routers degrade
gracefully instead of leaking a stack trace.

Failures raise LlmError with a stable machine code plus a human message.
"""
import json
import logging
import urllib.error
import urllib.request

from app.core.config import settings

logger = logging.getLogger("claimdesk.llm")


class LlmError(RuntimeError):
    """A model call failed. `code` is stable for handling; `message` is safe
    to show a customer."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


def chat(payload: dict) -> dict:
    """One chat-completions call in the OpenAI response shape
    ({choices:[{message:{content, tool_calls}}]}); the caller reads
    choices[0].message. No retries — a bounded loop must not multiply
    latency silently."""
    provider = settings.llm_provider
    if not settings.llm_enabled:
        raise LlmError("LLM_NOT_CONFIGURED", "The AI assistant is not configured on this server.")
    if provider == "gemini":
        return _chat_gemini(payload)
    if provider == "acko":
        return _chat_openai_compatible(payload)
    raise LlmError("LLM_BAD_PROVIDER", "The AI assistant is misconfigured (unknown provider).")


# --- provider 1: OpenAI-compatible (the buildathon gateway) -------------------


def _chat_openai_compatible(payload: dict) -> dict:
    if payload.get("attachments"):
        # Honest limitation, never a silent drop: only the Gemini provider
        # reads attached documents.
        raise LlmError(
            "LLM_ATTACHMENTS_UNSUPPORTED",
            "This AI provider can't read attached documents. Please type the details instead.",
        )
    key = settings.llm_api_key
    url = settings.llm_base_url.rstrip("/") + "/chat/completions"
    request = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Authorization": f"Bearer {key}",
            "Content-Type": "application/json",
        },
        method="POST",
    )
    logger.info("llm call provider=acko model=%s turns=%s", payload.get("model"), len(payload.get("messages", [])))
    try:
        with urllib.request.urlopen(request, timeout=settings.llm_timeout_seconds) as response:
            return json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        # Read the body for the log only; never echo gateway internals outward.
        detail = exc.read().decode("utf-8", errors="replace")[:300]
        logger.warning("llm http %s: %s", exc.code, detail)
        raise LlmError(
            f"LLM_HTTP_{exc.code}",
            "The AI service rejected a request. Please try again in a moment.",
        ) from exc
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        logger.warning("llm unreachable: %s", exc)
        raise LlmError(
            "LLM_UNREACHABLE",
            "The AI service is not reachable right now. Please try again in a moment.",
        ) from exc
    except json.JSONDecodeError as exc:
        logger.warning("llm returned non-JSON body")
        raise LlmError(
            "LLM_BAD_RESPONSE",
            "The AI service returned something we couldn't read. Please try again.",
        ) from exc


# --- provider 2: Google Gemini ------------------------------------------------


def _to_gemini_request(payload: dict) -> dict:
    """OpenAI messages/tools -> Gemini contents/systemInstruction/tools.

    Pure function (unit-tested): no settings, no network. Attachments, when
    present, ride as inline_data parts on the LAST user turn — that is how
    document extraction reaches the model.
    """
    contents = []
    system_parts = None
    for msg in payload.get("messages") or []:
        role = msg.get("role")
        content = msg.get("content")
        if role == "system":
            if content:
                system_parts = {"parts": [{"text": str(content)}]}
            continue
        if role == "tool":
            # A tool result -> functionResponse. OpenAI tool messages carry
            # only tool_call_id, so the loops add the function `name`.
            try:
                response_obj = json.loads(content) if content else {}
            except (json.JSONDecodeError, TypeError):
                response_obj = {"raw": str(content)}
            contents.append(
                {
                    "role": "user",
                    "parts": [{"functionResponse": {"name": msg.get("name") or "tool", "response": response_obj}}],
                }
            )
            continue
        if role == "assistant":
            parts = []
            if content:
                text_part = {"text": str(content)}
                # thinking models sign their parts; the signature must ride
                # back on the next request or the API rejects the turn
                if msg.get("_thought_signature"):
                    text_part["thoughtSignature"] = msg["_thought_signature"]
                parts.append(text_part)
            for call in msg.get("tool_calls") or []:
                fn = call.get("function") or {}
                try:
                    args = json.loads(fn.get("arguments") or "{}")
                except (json.JSONDecodeError, TypeError):
                    args = {}
                call_part = {"functionCall": {"name": fn.get("name", ""), "args": args}}
                if call.get("_thought_signature"):
                    call_part["thoughtSignature"] = call["_thought_signature"]
                parts.append(call_part)
            if parts:
                contents.append({"role": "model", "parts": parts})
            continue
        # user
        parts = [{"text": str(content)}] if content else [{"text": ""}]
        contents.append({"role": "user", "parts": parts})

    attachments = payload.get("attachments") or []
    if attachments and contents:
        extra = [{"text": "The customer attached this document; read it and use what it shows."}]
        for att in attachments[:3]:
            extra.append({"inline_data": {"mime_type": att.get("mime", "application/pdf"), "data": att.get("data_b64", "")}})
        contents[-1]["parts"] = contents[-1].get("parts", []) + extra

    body = {"contents": contents}
    if system_parts:
        body["systemInstruction"] = system_parts

    declarations = []
    for tool in payload.get("tools") or []:
        fn = tool.get("function") or {}
        declaration = {"name": fn.get("name"), "description": fn.get("description", "")}
        params = fn.get("parameters")
        # Gemini rejects empty object schemas; omit parameters for no-arg tools.
        if params and params.get("properties"):
            declaration["parameters"] = params
        declarations.append(declaration)
    if declarations:
        body["tools"] = [{"functionDeclarations": declarations}]

    body["generationConfig"] = {"temperature": payload.get("temperature", 0)}
    return body


def _from_gemini_response(data: dict) -> dict:
    """Gemini candidates -> the one OpenAI message the loops consume.

    Pure function (unit-tested). Text parts join into `content`;
    functionCall parts become tool_calls with JSON-string arguments, exactly
    the shape the loops already parse."""
    candidate = (data.get("candidates") or [{}])[0] or {}
    parts = ((candidate.get("content") or {}).get("parts")) or []
    text_bits = []
    tool_calls = []
    text_signature = None
    for index, part in enumerate(parts):
        if not isinstance(part, dict):
            continue
        signature = part.get("thoughtSignature")
        if "functionCall" in part:
            call = part["functionCall"] or {}
            entry = {
                "id": f"call_{index}",
                "type": "function",
                "function": {"name": call.get("name", ""), "arguments": json.dumps(call.get("args") or {})},
            }
            if signature:
                entry["_thought_signature"] = signature  # echoed back on the next request
            tool_calls.append(entry)
        elif part.get("text"):
            text_bits.append(part["text"])
            text_signature = signature or text_signature
    message = {
        "role": "assistant",
        "content": "".join(text_bits) or None,
        "tool_calls": tool_calls or None,
    }
    if text_signature:
        # the text part's signature must ride back even in mixed turns
        message["_thought_signature"] = text_signature
    # A blocked or empty finish surfaces as an empty message; the loops
    # already answer that with a graceful "did not return anything usable".
    return {"choices": [{"message": message}]}


def _chat_gemini(payload: dict) -> dict:
    key = settings.gemini_api_key
    url = f"{settings.gemini_base_url.rstrip('/')}/v1beta/models/{settings.gemini_model}:generateContent"
    body = _to_gemini_request(payload)
    # The key travels ONLY in this header — never the URL, never a log line.
    request = urllib.request.Request(
        url,
        data=json.dumps(body).encode("utf-8"),
        headers={"x-goog-api-key": key, "Content-Type": "application/json"},
        method="POST",
    )
    logger.info("llm call provider=gemini model=%s turns=%s", settings.gemini_model, len(body.get("contents", [])))
    try:
        with urllib.request.urlopen(request, timeout=settings.llm_timeout_seconds) as response:
            return _from_gemini_response(json.loads(response.read().decode("utf-8")))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")[:300]
        logger.warning("llm http %s (provider=gemini): %s", exc.code, detail.replace(key, "") if key else detail)
        raise LlmError(
            f"LLM_HTTP_{exc.code}",
            "The AI service rejected a request. Please try again in a moment.",
        ) from exc
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        logger.warning("llm unreachable (provider=gemini): %s", exc)
        raise LlmError(
            "LLM_UNREACHABLE",
            "The AI service is not reachable right now. Please try again in a moment.",
        ) from exc
    except json.JSONDecodeError as exc:
        logger.warning("llm returned non-JSON body (provider=gemini)")
        raise LlmError(
            "LLM_BAD_RESPONSE",
            "The AI service returned something we couldn't read. Please try again.",
        ) from exc
