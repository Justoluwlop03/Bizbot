"""Groq adapter: Anthropic-format in, OpenAI-format on the wire, Anthropic-format out; model fallback chain."""
import json

import httpx2
import pytest

from app.ai.groq_client import GroqClient, from_openai_response, to_openai_messages, to_openai_tools
from app.ai.tools import TOOLS


def test_messages_translate_both_ways():
    from types import SimpleNamespace as NS

    msgs = [
        {"role": "user", "content": "Any chains?"},
        {"role": "assistant", "content": [NS(type="text", text="Let me check."),
                                          NS(type="tool_use", id="t1", name="search_products", input={"query": "chain"})]},
        {"role": "user", "content": [{"type": "tool_result", "tool_use_id": "t1", "content": '{"count": 1}',
                                      "is_error": False}]},
    ]
    out = to_openai_messages([{"type": "text", "text": "RULES"}, {"type": "text", "text": "KB"}], msgs)
    assert out[0] == {"role": "system", "content": "RULES\n\nKB"}
    assert out[2]["tool_calls"][0]["function"] == {"name": "search_products", "arguments": '{"query": "chain"}'}
    assert out[3] == {"role": "tool", "tool_call_id": "t1", "content": '{"count": 1}'}


def test_optional_tool_args_may_be_null_and_nulls_are_dropped():
    tools = {t["function"]["name"]: t["function"]["parameters"] for t in to_openai_tools(TOOLS)}
    assert tools["search_products"]["properties"]["karat"]["type"] == ["string", "null"]
    assert tools["get_product"]["properties"]["product_id"]["type"] == "integer"  # required stays strict
    resp = from_openai_response({"choices": [{"finish_reason": "tool_calls", "message": {"content": None, "tool_calls": [
        {"id": "c1", "function": {"name": "search_products", "arguments": json.dumps({"query": None, "karat": "21k"})}}]}}]})
    assert resp.stop_reason == "tool_use" and resp.content[0].input == {"karat": "21k"}


def _client(handler, models=("m1", "m2")):
    c = GroqClient("gsk_test", list(models))
    c._http = httpx2.Client(base_url="https://api.groq.com/openai/v1", transport=httpx2.MockTransport(handler))
    return c


def test_rate_limited_model_falls_through_to_next():
    seen = []

    def handler(req):
        model = json.loads(req.content)["model"]
        seen.append(model)
        if model == "m1":
            return httpx2.Response(429, json={"error": {"message": "Rate limit reached"}})
        return httpx2.Response(200, json={"model": model, "choices": [
            {"finish_reason": "stop", "message": {"content": "Hello from m2"}}]})

    resp = _client(handler).messages.create(model="x", max_tokens=4000, system="S",
                                            messages=[{"role": "user", "content": "hi"}])
    assert seen == ["m1", "m2"] and resp.content[0].text == "Hello from m2" and resp.stop_reason == "end_turn"


def test_all_models_limited_raises_rate_limit():
    import anthropic

    c = _client(lambda req: httpx2.Response(429, json={"error": {"message": "limit"}}))
    with pytest.raises(anthropic.RateLimitError):
        c.messages.create(model="x", messages=[{"role": "user", "content": "hi"}])


def test_reply_budget_is_capped_for_free_tier():
    sent = {}

    def handler(req):
        sent.update(json.loads(req.content))
        return httpx2.Response(200, json={"choices": [{"finish_reason": "stop", "message": {"content": "ok"}}]})

    _client(handler, models=("m1",)).messages.create(model="x", max_tokens=4000,
                                                     messages=[{"role": "user", "content": "hi"}])
    assert sent["max_tokens"] == 1024


def test_backup_gets_plain_dicts_after_groq_tool_turns():
    """Regression: falling back to OpenRouter mid-conversation crashed on Groq's block objects."""
    from types import SimpleNamespace as NS

    got = {}

    class Backup:
        messages = NS(create=lambda **kw: got.update(kw) or NS(content=[NS(type="text", text="ok")], stop_reason="end_turn"))

    c = _client(lambda req: httpx2.Response(429, json={"error": {"message": "limit"}}), models=("m1",))
    c.backup, c.backup_model = Backup(), "backup-model"
    msgs = [{"role": "user", "content": "hi"},
            {"role": "assistant", "content": [NS(type="tool_use", id="t1", name="get_today_rates", input={})]},
            {"role": "user", "content": [{"type": "tool_result", "tool_use_id": "t1", "content": "{}"}]}]
    c.messages.create(model="x", messages=msgs)
    json.dumps(got["messages"])  # must be serialisable
    assert got["model"] == "backup-model"
    assert got["messages"][1]["content"][0] == {"type": "tool_use", "id": "t1", "name": "get_today_rates", "input": {}}
