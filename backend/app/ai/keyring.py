"""AI keys managed from the dashboard, with automatic rotation.

The owner pastes keys (Groq, OpenRouter, Anthropic) on Settings → AI keys. They are stored encrypted in the
database and tried in the owner's order. When a key runs out (HTTP 429/402) it rests until its limit resets and
the next key answers; a rejected key (401/403) is skipped until the owner tests it again. Keys in backend/.env
still work and are tried after the dashboard keys, so nothing breaks for existing setups.

Key health lives in memory (no database writes while a customer is waiting); the dashboard reads it live.
"""
from __future__ import annotations

import json
import logging
import threading
import time
import uuid
from dataclasses import dataclass
from typing import Any

import anthropic
import httpx2

from ..config import get_settings
from ..db import SessionLocal
from ..security import decrypt, encrypt
from ..settings_store import get_setting, set_setting

log = logging.getLogger(__name__)

SETTING = "ai_keys_encrypted"
PROVIDERS = {"groq": "Groq", "openrouter": "OpenRouter", "anthropic": "Anthropic (Claude)"}
COOLDOWN_RATE_LIMIT = 15 * 60   # a rate-limited key rests 15 min (per-minute limits clear sooner; daily ones later)
COOLDOWN_NO_CREDIT = 6 * 3600


@dataclass
class Key:
    id: str
    provider: str
    secret: str
    label: str = ""
    enabled: bool = True
    added_at: float = 0.0
    source: str = "dashboard"  # dashboard | env

    @property
    def masked(self) -> str:
        s = self.secret
        return f"{s[:4]}…{s[-4:]}" if len(s) > 10 else "…"


# ---- storage ----------------------------------------------------------------------------

def load(db) -> list[Key]:
    token = get_setting(db, SETTING)
    if not token:
        return []
    raw = decrypt(token)
    if not raw:
        log.error("AI keys could not be decrypted (SECRET_KEY changed?)")
        return []
    return [Key(**k) for k in json.loads(raw)]


def save(db, keys: list[Key]) -> None:
    data = [{k: v for k, v in vars(x).items() if k != "source"} for x in keys if x.source == "dashboard"]
    set_setting(db, SETTING, encrypt(json.dumps(data)))


def env_keys() -> list[Key]:
    s = get_settings()
    found = {"groq": s.groq_api_key, "openrouter": s.openrouter_api_key, "anthropic": s.anthropic_api_key}
    order = [s.llm_provider.strip().lower()] + [p for p in ("groq", "openrouter", "anthropic")
                                                if p != s.llm_provider.strip().lower()]
    return [Key(id=f"env-{p}", provider=p, secret=found[p], label="from .env file", source="env")
            for p in order if found.get(p)]


def all_keys(db) -> list[Key]:
    return load(db) + env_keys()


def new_key(provider: str, secret: str, label: str = "") -> Key:
    return Key(id=uuid.uuid4().hex[:12], provider=provider, secret=secret.strip(), label=label.strip(),
               added_at=time.time())


# ---- health (in memory) -----------------------------------------------------------------

_health: dict[str, dict] = {}
_lock = threading.Lock()


def health(key_id: str) -> dict:
    with _lock:
        h = dict(_health.get(key_id) or {})
    until = h.get("until", 0)
    if h.get("state") in ("rate_limited", "no_credit") and until and until <= time.time():
        return {"state": "ok", "detail": ""}
    return h or {"state": "unused", "detail": ""}


def mark(key_id: str, state: str, detail: str = "", rest: float = 0) -> None:
    with _lock:
        _health[key_id] = {"state": state, "detail": detail[:200], "at": time.time(),
                           "until": time.time() + rest if rest else 0}


def usable(k: Key) -> bool:
    return k.enabled and health(k.id)["state"] not in ("rate_limited", "no_credit", "invalid")


# ---- checking a key ---------------------------------------------------------------------

def check(provider: str, secret: str) -> tuple[bool, str]:
    """Cheap live check that a key is accepted. Never logs the key."""
    urls = {"groq": ("https://api.groq.com/openai/v1/models", {"Authorization": f"Bearer {secret}"}),
            "openrouter": ("https://openrouter.ai/api/v1/key", {"Authorization": f"Bearer {secret}"}),
            "anthropic": ("https://api.anthropic.com/v1/models",
                          {"x-api-key": secret, "anthropic-version": "2023-06-01"})}
    if provider not in urls:
        return False, "Unknown provider"
    url, headers = urls[provider]
    try:
        r = httpx2.get(url, headers=headers, timeout=20)
    except httpx2.HTTPError:
        return False, "Couldn't reach the provider. Check your internet connection and try again."
    if r.status_code == 200:
        return True, "Key works"
    if r.status_code in (401, 403):
        return False, "The provider rejected this key. Check you copied all of it."
    if r.status_code == 429:
        return True, "Key is valid but currently rate limited"
    return False, f"The provider answered {r.status_code}"


# ---- the client the agent uses ----------------------------------------------------------

class _Messages:
    def __init__(self, ring: KeyRing):
        self._ring = ring

    def create(self, **params):
        return self._ring.create(**params)


class KeyRing:
    """Duck-types ``anthropic.Anthropic`` for the agent; each call walks the keys in order."""

    def __init__(self):
        self.messages = _Messages(self)
        self.beta = type("Beta", (), {"messages": self.messages})()
        self._clients: dict[str, Any] = {}

    def _client_for(self, k: Key):
        cache_id = f"{k.id}:{hash(k.secret)}"
        c = self._clients.get(cache_id)
        if c is None:
            s = get_settings()
            if k.provider == "groq":
                from .groq_client import GroqClient

                c = GroqClient(k.secret, s.groq_model_list, max_tokens=s.groq_max_tokens)
            elif k.provider == "openrouter":
                c = anthropic.Anthropic(api_key=k.secret, base_url=s.openrouter_base_url, max_retries=1,
                                        default_headers={"X-Title": "Gold Seller AI"}, timeout=90.0)
            else:
                c = anthropic.Anthropic(api_key=k.secret, max_retries=1, timeout=90.0)
            self._clients[cache_id] = c
        return c

    @staticmethod
    def _keys() -> list[Key]:
        db = SessionLocal()
        try:
            return all_keys(db)
        finally:
            db.close()

    def create(self, **params):
        from .groq_client import to_anthropic_dicts

        s = get_settings()
        keys = self._keys()
        if not keys:
            raise anthropic.AuthenticationError(
                "No AI key set. Add one on Settings → AI keys.",
                response=httpx2.Response(401, request=httpx2.Request("POST", "https://local/no-key")), body=None)
        candidates = [k for k in keys if usable(k)] or [k for k in keys if k.enabled]
        betas, fallbacks = params.pop("betas", None), params.pop("fallbacks", None)
        params.pop("model", None)
        last: Exception | None = None
        for k in candidates:
            client = self._client_for(k)
            try:
                if k.provider == "groq":
                    resp = client.messages.create(**params)
                else:
                    p = dict(params, messages=to_anthropic_dicts(params["messages"]))
                    if k.provider == "openrouter":
                        resp = client.messages.create(model=s.openrouter_model, **p)
                    elif betas and s.claude_fallbacks:
                        resp = client.beta.messages.create(model=s.claude_model, betas=betas, fallbacks=fallbacks, **p)
                    else:
                        resp = client.messages.create(model=s.claude_model, **p)
                mark(k.id, "ok")
                return resp
            except anthropic.RateLimitError as e:
                mark(k.id, "rate_limited", "Used up for now (rate limit). It will be tried again later.",
                     COOLDOWN_RATE_LIMIT)
                last = e
            except (anthropic.AuthenticationError, anthropic.PermissionDeniedError) as e:
                mark(k.id, "invalid", "Rejected by the provider. Delete it or paste a new key.")
                last = e
            except anthropic.APIStatusError as e:
                if e.status_code == 402:
                    mark(k.id, "no_credit", "Out of credit.", COOLDOWN_NO_CREDIT)
                    last = e
                elif e.status_code >= 500:
                    last = e
                else:
                    raise
            except anthropic.APIConnectionError as e:
                last = e
            log.warning("AI key %s (%s) unavailable; trying the next key", k.label or k.masked,
                        PROVIDERS.get(k.provider))
        assert last is not None
        raise last
