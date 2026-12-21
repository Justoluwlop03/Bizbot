"""Groq (free tier) behind the same interface the agent uses for Claude.

The agent speaks the Anthropic Messages format (content blocks, tool_use / tool_result). Groq speaks the
OpenAI chat-completions format. This adapter translates both ways, so the agent, its tools and its tests
stay unchanged. It also walks a chain of models: Groq gives each model its own free daily quota, so when
one is rate limited the next one answers. An optional backup client (OpenRouter) is tried last.

Errors are raised as the anthropic SDK's own exception types, so the agent's existing handling
(rate limit / credit / bad key explanations for the owner) applies to Groq too.
"""
from __future__ import annotations

import json
import logging
import time
from types import SimpleNamespace as NS
from typing import Any

import anthropic
import httpx2

log = logging.getLogger(__name__)

GROQ_BASE_URL = "https://api.groq.com/openai/v1"


# ---- Anthropic -> OpenAI ---------------------------------------------------------------

def _get(block: Any, key: str, default: Any = None) -> Any:
    return block.get(key, default) if isinstance(block, dict) else getattr(block, key, default)


def _system_text(system: Any) -> str:
    if not system:
        return ""
    if isinstance(system, str):
        return system
    return "\n\n".join(_get(b, "text", "") for b in system if _get(b, "type") == "text")


def _tool_result_text(content: Any) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return "\n".join(_get(b, "text", "") for b in content if _get(b, "type") == "text")
    return json.dumps(content, default=str)


def to_openai_messages(system: Any, messages: list[dict]) -> list[dict]:
    out: list[dict] = []
    sys_text = _system_text(system)
    if sys_text:
        out.append({"role": "system", "content": sys_text})
    for m in messages:
        role, content = m["role"], m["content"]
        if isinstance(content, str):
            out.append({"role": role, "content": content})
            continue
        if role == "assistant":
            texts, calls = [], []
            for b in content:
                kind = _get(b, "type")
                if kind == "text" and _get(b, "text"):
                    texts.append(_get(b, "text"))
                elif kind == "tool_use":
                    calls.append({"id": _get(b, "id"), "type": "function",
                                  "function": {"name": _get(b, "name"),
                                               "arguments": json.dumps(_get(b, "input") or {})}})
            msg: dict = {"role": "assistant", "content": "\n".join(texts) or None}
            if calls:
                msg["tool_calls"] = calls
            out.append(msg)
        else:
            texts = []
            for b in content:
                kind = _get(b, "type")
                if kind == "tool_result":
                    text = _tool_result_text(_get(b, "content", ""))
                    if _get(b, "is_error"):
                        text = f"ERROR: {text}"
                    out.append({"role": "tool", "tool_call_id": _get(b, "tool_use_id"), "content": text})
                elif kind == "text":
                    texts.append(_get(b, "text", ""))
            if texts:
                out.append({"role": "user", "content": "\n".join(texts)})
    return out


def _nullable_optionals(schema: dict) -> dict:
    """Open models often send null for optional arguments; Groq validates strictly, so allow it."""
    schema = json.loads(json.dumps(schema or {"type": "object", "properties": {}}))
    required = set(schema.get("required", []))
    for name, prop in (schema.get("properties") or {}).items():
        if name not in required and isinstance(prop.get("type"), str):
            prop["type"] = [prop["type"], "null"]
    return schema


def to_openai_tools(tools: list[dict] | None) -> list[dict] | None:
    if not tools:
        return None
    return [{"type": "function", "function": {"name": t["name"], "description": t.get("description", ""),
                                              "parameters": _nullable_optionals(t.get("input_schema"))}}
            for t in tools]


# ---- OpenAI -> Anthropic ---------------------------------------------------------------

def from_openai_response(data: dict) -> NS:
    choice = (data.get("choices") or [{}])[0]
    msg = choice.get("message") or {}
    blocks: list[NS] = []
    if msg.get("content"):
        blocks.append(NS(type="text", text=msg["content"]))
    for call in msg.get("tool_calls") or []:
        fn = call.get("function") or {}
        try:
            args = json.loads(fn.get("arguments") or "{}")
            if not isinstance(args, dict):
                args = {}
            args = {k: v for k, v in args.items() if v is not None}  # null = "not given"
        except json.JSONDecodeError:
            args = {}
        blocks.append(NS(type="tool_use", id=call.get("id") or f"call_{len(blocks)}", name=fn.get("name", ""),
                         input=args))
    finish = choice.get("finish_reason")
    if any(b.type == "tool_use" for b in blocks):
        stop = "tool_use"
    elif finish == "length":
        stop = "max_tokens"
    elif finish == "content_filter":
        stop = "refusal"
    else:
        stop = "end_turn"
    return NS(content=blocks, stop_reason=stop, model=data.get("model"))


def to_anthropic_dicts(messages: list[dict]) -> list[dict]:
    """Earlier Groq turns hold our lightweight block objects; the Anthropic SDK (backup) needs plain dicts."""
    out = []
    for m in messages:
        content = m["content"]
        if isinstance(content, list):
            blocks = []
            for b in content:
                if isinstance(b, dict):
                    blocks.append(b)
                elif _get(b, "type") == "text":
                    blocks.append({"type": "text", "text": _get(b, "text", "")})
                elif _get(b, "type") == "tool_use":
                    blocks.append({"type": "tool_use", "id": _get(b, "id"), "name": _get(b, "name"),
                                   "input": _get(b, "input") or {}})
            content = blocks
        out.append({"role": m["role"], "content": content})
    return out


def _api_error(resp: httpx2.Response) -> anthropic.APIStatusError:
    try:
        body = resp.json()
        message = (body.get("error") or {}).get("message") or resp.text
    except ValueError:
        body, message = None, resp.text
    message = f"Groq: {message}"[:500]
    cls = {400: anthropic.BadRequestError, 401: anthropic.AuthenticationError, 403: anthropic.PermissionDeniedError,
           404: anthropic.NotFoundError, 429: anthropic.RateLimitError}.get(resp.status_code)
    if cls is None:
        cls = anthropic.InternalServerError if resp.status_code >= 500 else anthropic.APIStatusError
    return cls(message, response=resp, body=body)


# ---- client ----------------------------------------------------------------------------

class _Messages:
    def __init__(self, owner: GroqClient):
        self._owner = owner

    def create(self, **params) -> NS:
        return self._owner.create(**params)


class GroqClient:
    """Duck-types ``anthropic.Anthropic().messages.create`` for the agent."""

    def __init__(self, api_key: str, models: list[str], backup: Any = None, backup_model: str | None = None,
                 base_url: str = GROQ_BASE_URL, timeout: float = 60.0, max_tokens: int = 1024):
        if not api_key:
            raise RuntimeError("LLM_PROVIDER=groq but GROQ_API_KEY is not set")
        self.models = [m for m in models if m]
        # Groq's free tier counts max_tokens against an 8,000 tokens/minute budget per model, so keep it modest.
        self.max_tokens = max_tokens
        self.backup, self.backup_model = backup, backup_model
        self._http = httpx2.Client(base_url=base_url, timeout=timeout,
                                   headers={"Authorization": f"Bearer {api_key}"})
        self.messages = _Messages(self)
        self.beta = NS(messages=self.messages)

    def _call(self, model: str, params: dict) -> NS:
        body: dict = {"model": model, "messages": to_openai_messages(params.get("system"), params["messages"]),
                      "max_tokens": min(int(params.get("max_tokens") or self.max_tokens), self.max_tokens),
                      "temperature": 0.6}
        tools = to_openai_tools(params.get("tools"))
        if tools:
            body["tools"], body["tool_choice"] = tools, "auto"
        if model.startswith("openai/gpt-oss"):
            body["reasoning_effort"] = "low"  # quick replies; enough for a sales chat
        for attempt in range(2):
            try:
                resp = self._http.post("/chat/completions", json=body)
            except httpx2.HTTPError as e:
                if attempt == 0:
                    time.sleep(1)
                    continue
                raise anthropic.APIConnectionError(message=f"Groq: {e}", request=e.request) from e
            if resp.status_code == 200:
                return from_openai_response(resp.json())
            # A malformed tool call from the model: one retry usually fixes it.
            if resp.status_code == 400 and "tool" in resp.text.lower() and attempt == 0:
                log.warning("Groq %s returned a bad tool call; retrying once", model)
                continue
            if resp.status_code >= 500 and attempt == 0:
                time.sleep(1)
                continue
            raise _api_error(resp)
        raise _api_error(resp)

    def create(self, **params) -> NS:
        last: Exception | None = None
        for model in self.models:
            try:
                result = self._call(model, params)
                if not result.content:  # empty answer (e.g. it spent the budget thinking): let the next model try
                    log.warning("Groq model %s returned an empty answer; trying the next one", model)
                    continue
                return result
            except (anthropic.RateLimitError, anthropic.InternalServerError, anthropic.APIConnectionError,
                    anthropic.NotFoundError, anthropic.BadRequestError) as e:
                log.warning("Groq model %s unavailable (%s); trying the next one", model, type(e).__name__)
                last = e
        if self.backup is not None:
            log.warning("All Groq models unavailable; using the backup provider")
            clean = {k: v for k, v in params.items() if k != "model"}
            clean["messages"] = to_anthropic_dicts(clean.get("messages", []))
            return self.backup.messages.create(model=self.backup_model, **clean)
        if last is None:  # every model answered empty
            raise anthropic.APIConnectionError(message="Groq returned empty answers", request=None)
        raise last
