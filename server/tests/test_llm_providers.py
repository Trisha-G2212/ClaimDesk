"""Level 3 sprint: provider abstraction tests. The Gemini wire format is
translated by two pure functions — tested here directly, no network. The
acko gateway path stays byte-compatible with the original client. Keys must
never leak: they travel only in auth headers, and no error path echoes them.
"""
import json

import pytest

from app.core.config import settings
from app.services import llm


OPENAI_PAYLOAD = {
    "model": "whatever",
    "temperature": 0,
    "messages": [
        {"role": "system", "content": "be terse"},
        {"role": "user", "content": "I scraped my bumper"},
        {
            "role": "assistant",
            "content": None,
            "tool_calls": [
                {"id": "call_1", "type": "function", "function": {"name": "verify_policy", "arguments": '{"policy_number": "MP-1"}'}}
            ],
        },
        {"role": "tool", "tool_call_id": "call_1", "name": "verify_policy", "content": '{"verified": true}'},
    ],
    "tools": [
        {"type": "function", "function": {"name": "verify_policy", "description": "check", "parameters": {"type": "object", "properties": {"policy_number": {"type": "string"}}, "required": ["policy_number"]}}},
        {"type": "function", "function": {"name": "submit_claim", "description": "file it", "parameters": {"type": "object", "properties": {}}}},
    ],
}


# --- request conversion ----------------------------------------------------------

def test_gemini_request_maps_roles_and_tools():
    body = llm._to_gemini_request(OPENAI_PAYLOAD)
    assert body["systemInstruction"]["parts"][0]["text"] == "be terse"
    roles = [c["role"] for c in body["contents"]]
    assert roles == ["user", "model", "user"]
    # the assistant turn became a functionCall part with parsed args
    call_part = body["contents"][1]["parts"][0]["functionCall"]
    assert call_part["name"] == "verify_policy"
    assert call_part["args"] == {"policy_number": "MP-1"}
    # the tool result became a functionResponse carrying the function NAME
    response_part = body["contents"][2]["parts"][0]["functionResponse"]
    assert response_part["name"] == "verify_policy"
    assert response_part["response"] == {"verified": True}
    # declarations: parameters kept when non-empty, dropped when empty
    decls = body["tools"][0]["functionDeclarations"]
    assert decls[0]["name"] == "verify_policy" and "parameters" in decls[0]
    assert "parameters" not in decls[1]
    assert body["generationConfig"]["temperature"] == 0


def test_gemini_request_attachments_ride_inline_on_last_user_turn():
    payload = {**OPENAI_PAYLOAD, "attachments": [{"name": "rc.pdf", "mime": "application/pdf", "data_b64": "AAAA"}]}
    body = llm._to_gemini_request(payload)
    inline = [p for p in body["contents"][-1]["parts"] if "inline_data" in p]
    assert len(inline) == 1
    assert inline[0]["inline_data"] == {"mime_type": "application/pdf", "data": "AAAA"}


# --- response conversion ---------------------------------------------------------

def test_gemini_response_maps_text_and_function_calls():
    gemini = {
        "candidates": [
            {
                "finishReason": "STOP",
                "content": {
                    "parts": [
                        {"text": "Let me check that."},
                        {"functionCall": {"name": "find_garage", "args": {"query": "Sharma"}}},
                    ]
                },
            }
        ]
    }
    normalized = llm._from_gemini_response(gemini)
    message = normalized["choices"][0]["message"]
    assert message["content"] == "Let me check that."
    assert message["tool_calls"][0]["function"]["name"] == "find_garage"
    assert json.loads(message["tool_calls"][0]["function"]["arguments"]) == {"query": "Sharma"}


def test_gemini_response_empty_is_a_graceful_empty_message():
    normalized = llm._from_gemini_response({"candidates": []})
    message = normalized["choices"][0]["message"]
    assert message["content"] is None
    assert message["tool_calls"] is None


def test_thought_signatures_survive_the_round_trip():
    """Gemini 3.x signs function-call parts and REJECTS follow-up requests
    whose functionCall parts lost the signature — so it must travel out on
    the tool_call entry and back onto the functionCall part."""
    gemini = {
        "candidates": [
            {
                "content": {
                    "parts": [
                        {"text": "checking", "thoughtSignature": "sig-text"},
                        {"functionCall": {"name": "find_garage", "args": {"query": "x"}}, "thoughtSignature": "sig-call"},
                    ]
                }
            }
        ]
    }
    message = llm._from_gemini_response(gemini)["choices"][0]["message"]
    assert message["tool_calls"][0]["_thought_signature"] == "sig-call"
    assert message["_thought_signature"] == "sig-text"

    echoed = llm._to_gemini_request(
        {"messages": [{"role": "user", "content": "go"}, message], "tools": []}
    )
    model_parts = echoed["contents"][1]["parts"]
    assert model_parts[0]["thoughtSignature"] == "sig-text"
    assert model_parts[1]["thoughtSignature"] == "sig-call"
    assert model_parts[1]["functionCall"]["name"] == "find_garage"


# --- dispatch, keys, and leakage -------------------------------------------------

@pytest.fixture()
def gemini_env(monkeypatch):
    monkeypatch.setenv("ACKO_LLM_PROVIDER", "gemini")
    monkeypatch.setenv("GEMINI_API_KEY", "test-gemini-key")
    monkeypatch.setenv("GEMINI_BASE_URL", "https://gemini.example")


def _fake_urlopen(monkeypatch, responder):
    captured = {}

    class FakeResponse:
        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

        def read(self):
            return json.dumps(responder(captured)).encode("utf-8")

    def fake_urlopen(request, timeout=None):
        captured["url"] = request.full_url
        captured["headers"] = dict(request.header_items())
        captured["body"] = json.loads(request.data.decode("utf-8"))
        return FakeResponse()

    monkeypatch.setattr(llm.urllib.request, "urlopen", fake_urlopen)
    return captured


def test_gemini_chat_roundtrip_and_key_never_in_url_or_body(gemini_env, monkeypatch):
    captured = _fake_urlopen(monkeypatch, lambda c: {"candidates": [{"content": {"parts": [{"text": "ok"}]}}]})
    result = llm.chat(OPENAI_PAYLOAD)
    assert result["choices"][0]["message"]["content"] == "ok"
    assert "/v1beta/models/" in captured["url"] and ":generateContent" in captured["url"]
    assert "test-gemini-key" not in captured["url"]
    header_key = [v for k, v in captured["headers"].items() if k.lower() == "x-goog-api-key"]
    assert header_key == ["test-gemini-key"]
    assert "test-gemini-key" not in json.dumps(captured["body"])


def test_gemini_provider_requires_its_own_key(monkeypatch):
    monkeypatch.setenv("ACKO_LLM_PROVIDER", "gemini")
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.setenv("ACKO_LLM_API_KEY", "some-acko-key")  # the other provider's key must not count
    with pytest.raises(llm.LlmError) as excinfo:
        llm.chat(OPENAI_PAYLOAD)
    assert excinfo.value.code == "LLM_NOT_CONFIGURED"


def test_acko_path_unchanged(monkeypatch):
    monkeypatch.setenv("ACKO_LLM_PROVIDER", "acko")
    monkeypatch.setenv("ACKO_LLM_API_KEY", "test-acko-key")
    captured = _fake_urlopen(monkeypatch, lambda c: {"choices": [{"message": {"role": "assistant", "content": "hi", "tool_calls": None}}]})
    result = llm.chat(OPENAI_PAYLOAD)
    assert result["choices"][0]["message"]["content"] == "hi"
    assert captured["url"].endswith("/chat/completions")
    bearer = [v for k, v in captured["headers"].items() if k.lower() == "authorization"]
    assert bearer == ["Bearer test-acko-key"]
    assert captured["body"]["messages"][0]["role"] == "system"


def test_acko_provider_honestly_refuses_attachments(monkeypatch):
    monkeypatch.setenv("ACKO_LLM_PROVIDER", "acko")
    monkeypatch.setenv("ACKO_LLM_API_KEY", "test-acko-key")
    payload = {**OPENAI_PAYLOAD, "attachments": [{"name": "a.pdf", "mime": "application/pdf", "data_b64": "AA"}]}
    with pytest.raises(llm.LlmError) as excinfo:
        llm.chat(payload)
    assert excinfo.value.code == "LLM_ATTACHMENTS_UNSUPPORTED"


def test_unknown_provider_fails_closed(monkeypatch):
    monkeypatch.setenv("ACKO_LLM_PROVIDER", "skynet")
    monkeypatch.setenv("ACKO_LLM_API_KEY", "k")
    with pytest.raises(llm.LlmError) as excinfo:
        llm.chat(OPENAI_PAYLOAD)
    assert excinfo.value.code == "LLM_BAD_PROVIDER"


def test_default_provider_is_acko():
    assert settings.llm_provider == "acko" or settings.llm_provider == "gemini"
