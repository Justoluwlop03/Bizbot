"""Settings → AI keys: paste from the dashboard, stored encrypted, masked, rotated when one runs out."""
from types import SimpleNamespace as NS

import anthropic
import httpx2
import pytest

from app.ai import agent, keyring
from app.config import get_settings
from app.models import Setting
from tests.helpers import owner_client


@pytest.fixture(autouse=True)
def clean(monkeypatch):
    for v in ("GROQ_API_KEY", "OPENROUTER_API_KEY", "ANTHROPIC_API_KEY"):
        monkeypatch.setenv(v, "")
    get_settings.cache_clear()
    keyring._health.clear()
    monkeypatch.setattr(keyring, "check", lambda provider, secret: (not secret.endswith("bad"),
                                                                     "Key works" if not secret.endswith("bad")
                                                                     else "The provider rejected this key."))
    agent.set_client(None)
    yield
    get_settings.cache_clear()
    agent.set_client(None)


def test_paste_list_mask_and_encrypt(db):
    c = owner_client()
    r = c.post("/api/ai-keys", json={"provider": "groq", "key": "GROQ_API_KEY=gsk_first_key_123456", "label": "Main"})
    assert r.status_code == 200, r.text
    keys = c.get("/api/ai-keys").json()["keys"]
    assert keys[0]["masked"] == "gsk_…3456" and keys[0]["label"] == "Main"
    assert "gsk_first_key_123456" not in c.get("/api/ai-keys").text          # never returned in full
    raw = db.get(Setting, keyring.SETTING).value
    assert "gsk_first" not in str(raw)                                     # stored encrypted
    assert "ai_keys_encrypted" not in c.get("/api/settings").text           # hidden from generic settings
    assert c.post("/api/ai-keys", json={"provider": "groq", "key": "gsk_this_one_is_bad"}).status_code == 422
    assert c.post("/api/ai-keys", json={"provider": "groq", "key": "gsk_first_key_123456"}).status_code == 409


def test_new_key_goes_first_and_order_can_change(db):
    c = owner_client()
    c.post("/api/ai-keys", json={"provider": "groq", "key": "gsk_old_key_aaaaaa"})
    c.post("/api/ai-keys", json={"provider": "groq", "key": "gsk_new_key_bbbbbb"})
    ids = [k["id"] for k in c.get("/api/ai-keys").json()["keys"]]
    assert c.get("/api/ai-keys").json()["keys"][0]["masked"].endswith("bbbb")
    c.patch(f"/api/ai-keys/{ids[0]}", json={"move": "down"})
    assert [k["id"] for k in c.get("/api/ai-keys").json()["keys"]] == [ids[1], ids[0]]
    assert c.delete(f"/api/ai-keys/{ids[0]}").json() == {"deleted": True}
    assert len(c.get("/api/ai-keys").json()["keys"]) == 1


def _limited():
    return anthropic.RateLimitError("limit", response=httpx2.Response(
        429, request=httpx2.Request("POST", "https://api.groq.com")), body=None)


def test_used_up_key_rotates_to_next_and_rests(db, monkeypatch):
    c = owner_client()
    c.post("/api/ai-keys", json={"provider": "groq", "key": "gsk_second_key_222222", "position": "last"})
    c.post("/api/ai-keys", json={"provider": "groq", "key": "gsk_first_key_111111", "position": "first"})
    calls = []

    def fake_client(k):
        def create(**kw):
            calls.append(k.secret)
            if k.secret.startswith("gsk_first"):
                raise _limited()
            return NS(content=[NS(type="text", text="hi")], stop_reason="end_turn")
        return NS(messages=NS(create=create))

    ring = agent.get_client()
    monkeypatch.setattr(ring, "_client_for", fake_client)
    for _ in range(2):
        agent._create(ring, system="s", messages=[{"role": "user", "content": "hello"}])
    assert calls == ["gsk_first_key_111111", "gsk_second_key_222222", "gsk_second_key_222222"]  # first rests
    states = {k["masked"][-4:]: k["state"] for k in c.get("/api/ai-keys").json()["keys"]}
    assert states == {"1111": "rate_limited", "2222": "ok"}


def test_env_key_still_used_when_dashboard_is_empty(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "gsk_from_env_file_9999")
    get_settings.cache_clear()
    assert [k.source for k in keyring.env_keys()] == ["env"]
