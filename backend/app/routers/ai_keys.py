"""Settings → AI keys: paste, test, order, pause and delete the AI provider keys (owner only).

Keys are stored encrypted and only ever returned masked (first and last four characters).
"""
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from ..ai import keyring
from ..audit import audit
from ..db import get_db
from ..deps import owner_only
from ..models import User

router = APIRouter(prefix="/api/ai-keys", tags=["ai-keys"])


def _out(k: keyring.Key) -> dict:
    h = keyring.health(k.id)
    state = h.get("state", "unused") if k.enabled else "paused"
    return {"id": k.id, "provider": k.provider, "provider_name": keyring.PROVIDERS.get(k.provider, k.provider),
            "label": k.label, "masked": k.masked, "enabled": k.enabled, "source": k.source, "state": state,
            "detail": h.get("detail", ""), "retry_at": h.get("until") or None, "added_at": k.added_at or None}


@router.get("")
def list_keys(db: Session = Depends(get_db), _: User = Depends(owner_only)):
    keys = keyring.all_keys(db)
    active = next((k for k in keys if keyring.usable(k)), None)
    return {"keys": [_out(k) for k in keys], "active_id": active.id if active else None,
            "providers": keyring.PROVIDERS}


class KeyIn(BaseModel):
    provider: Literal["groq", "openrouter", "anthropic"]
    key: str = Field(min_length=10, max_length=300)
    label: str = Field(default="", max_length=60)
    position: Literal["first", "last"] = "first"


@router.post("")
def add_key(data: KeyIn, db: Session = Depends(get_db), user: User = Depends(owner_only)):
    secret = data.key.strip().removeprefix("GROQ_API_KEY=").removeprefix("OPENROUTER_API_KEY=") \
        .removeprefix("ANTHROPIC_API_KEY=").strip().strip('"').strip("'")
    keys = keyring.load(db)
    if any(k.secret == secret for k in keys):
        raise HTTPException(409, "That key is already in the list.")
    ok, message = keyring.check(data.provider, secret)
    if not ok:
        raise HTTPException(422, message)
    k = keyring.new_key(data.provider, secret, data.label)
    keys = [k, *keys] if data.position == "first" else [*keys, k]
    keyring.save(db, keys)
    audit(db, user.email, "ai_key_add", "ai_key", k.id, None, {"provider": k.provider, "key": k.masked})
    db.commit()
    keyring.mark(k.id, "ok", message if "rate limited" in message else "")
    return {"key": _out(k), "message": message}


class KeyPatch(BaseModel):
    enabled: bool | None = None
    label: str | None = Field(default=None, max_length=60)
    move: Literal["up", "down"] | None = None


def _find(keys: list[keyring.Key], key_id: str) -> int:
    for i, k in enumerate(keys):
        if k.id == key_id:
            return i
    raise HTTPException(404, "Key not found (keys from the .env file can't be changed here)")


@router.patch("/{key_id}")
def update_key(key_id: str, data: KeyPatch, db: Session = Depends(get_db), user: User = Depends(owner_only)):
    keys = keyring.load(db)
    i = _find(keys, key_id)
    k = keys[i]
    if data.enabled is not None:
        k.enabled = data.enabled
    if data.label is not None:
        k.label = data.label.strip()
    if data.move == "up" and i > 0:
        keys[i - 1], keys[i] = keys[i], keys[i - 1]
    if data.move == "down" and i < len(keys) - 1:
        keys[i + 1], keys[i] = keys[i], keys[i + 1]
    keyring.save(db, keys)
    audit(db, user.email, "ai_key_update", "ai_key", k.id, None, data.model_dump(exclude_none=True))
    db.commit()
    return _out(k)


@router.post("/{key_id}/test")
def test_key(key_id: str, db: Session = Depends(get_db), _: User = Depends(owner_only)):
    keys = keyring.all_keys(db)
    k = next((x for x in keys if x.id == key_id), None)
    if k is None:
        raise HTTPException(404, "Key not found")
    ok, message = keyring.check(k.provider, k.secret)
    if ok and "rate limited" not in message:
        keyring.mark(k.id, "ok")
    elif ok:
        keyring.mark(k.id, "rate_limited", "Valid, but used up for now.", keyring.COOLDOWN_RATE_LIMIT)
    else:
        keyring.mark(k.id, "invalid", message)
    return {"ok": ok, "message": message, "key": _out(k)}


@router.delete("/{key_id}")
def delete_key(key_id: str, db: Session = Depends(get_db), user: User = Depends(owner_only)):
    keys = keyring.load(db)
    i = _find(keys, key_id)
    k = keys.pop(i)
    keyring.save(db, keys)
    audit(db, user.email, "ai_key_delete", "ai_key", k.id, {"provider": k.provider, "key": k.masked}, None)
    db.commit()
    return {"deleted": True}
