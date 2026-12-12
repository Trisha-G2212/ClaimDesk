"""Stage 12 (Level 3): the thinnest possible OpenAI-compatible client.

The buildathon gateway (ACKO_LLM_BASE_URL) speaks the chat-completions wire
format with Bearer auth; the stdlib urllib stack is enough for one request
shape, so the server gains no new dependency. Only this module knows the
endpoint exists — everything above it (the agent loop, the tests) talks to
`chat()` and can stub it.

Failures raise LlmError with a stable machine code plus a human message, so
the agent router can degrade gracefully instead of leaking a stack trace.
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
    """One chat-completions call. Returns the full response JSON; the caller
    reads choices[0].message. No retries here — the agent loop decides
    whether a retry is meaningful, and a bounded loop must not multiply
    latency silently."""
    key = settings.llm_api_key
    if not key:
        raise LlmError("LLM_NOT_CONFIGURED", "The AI assistant is not configured on this server.")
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
    logger.info("llm call model=%s turns=%s", payload.get("model"), len(payload.get("messages", [])))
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
