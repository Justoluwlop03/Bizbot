"""OpenRouter keys send Anthropic-format requests to OpenRouter with that key only."""
import json

import httpx2 as httpx
import pytest

from app.ai import agent, keyring
from app.config import get_settings


@pytest.fixture
def openrouter(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "openrouter")
    monkeypatch.setenv("OPENROUTER_API_KEY", "sk-or-test-123456")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "")
    monkeypatch.setenv("GROQ_API_KEY", "")
    monkeypatch.setenv("CLAUDE_EFFORT", "low")
    get_settings.cache_clear()
    agent.set_client(None)
    keyring._health.clear()
    yield
    get_settings.cache_clear()
    agent.set_client(None)


def test_requests_go_to_openrouter(openrouter):
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["url"] = str(request.url)
        seen["headers"] = dict(request.headers)
        seen["body"] = json.loads(request.content)
        return httpx.Response(200, json={
            "id": "msg_1", "type": "message", "role": "assistant", "model": "anthropic/claude-sonnet-5.5",
            "content": [{"type": "text", "text": "Hello!"}], "stop_reason": "end_turn", "stop_sequence": None,
            "usage": {"input_tokens": 1, "output_tokens": 1},
        })

    ring = agent.get_client()
    key = keyring.env_keys()[0]
    ring._clients[f"{key.id}:{hash(key.secret)}"] = ring._client_for(key).with_options(
        http_client=httpx.Client(transport=httpx.MockTransport(handler)))
    resp = agent._create(ring, system="hi", messages=[{"role": "user", "content": "hello"}])

    assert resp.content[0].text == "Hello!"
    assert seen["url"] == "https://openrouter.ai/api/v1/messages"
    assert "sk-or-test-123456" in (seen["headers"].get("authorization", "") + seen["headers"].get("x-api-key", ""))
    assert seen["body"]["model"] == "anthropic/claude-sonnet-5.5"
    assert "fallbacks" not in seen["body"]
    assert seen["body"]["output_config"] == {"effort": "low"}


def test_no_keys_at_all_is_a_clear_error(monkeypatch):
    import anthropic

    for v in ("GROQ_API_KEY", "OPENROUTER_API_KEY", "ANTHROPIC_API_KEY"):
        monkeypatch.setenv(v, "")
    get_settings.cache_clear()
    agent.set_client(None)
    try:
        with pytest.raises(anthropic.AuthenticationError, match="Settings → AI keys"):
            agent._create(agent.get_client(), system="x", messages=[{"role": "user", "content": "hi"}])
    finally:
        get_settings.cache_clear()
        agent.set_client(None)
