"""AI settings, business settings and encrypted bank details."""
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from ..audit import audit
from ..db import get_db
from ..deps import current_user, owner_only
from ..models import User
from ..security import decrypt, encrypt
from ..settings_store import DEFAULTS, OWNER_ONLY_KEYS, get_all, get_setting, set_setting

router = APIRouter(prefix="/api/settings", tags=["settings"])


def _validate(key: str, value: Any) -> Any:
    default = DEFAULTS[key]
    if key == "tone" and value not in ("friendly", "formal"):
        raise HTTPException(422, "Tone must be friendly or formal")
    if key == "max_discount_pct":
        value = float(value)
        if not 0 <= value <= 50:
            raise HTTPException(422, "Maximum automatic discount must be between 0 and 50%")
    if key in ("human_order_threshold", "price_rounding", "max_followups", "thank_you_days", "birthday_days_before",
               "max_photos", "rates_reminder_hour", "daily_summary_hour"):
        try:
            value = int(value)
        except (TypeError, ValueError) as e:
            raise HTTPException(422, f"{key} must be a whole number") from e
        if value < 0:
            raise HTTPException(422, f"{key} cannot be negative")
        if key.endswith("_hour") and value > 23:
            raise HTTPException(422, "Hour must be 0-23")
    if key == "voice_name":
        from ..voice import VOICES

        if value not in VOICES:
            raise HTTPException(422, "Unknown voice")
    if key == "voice_max_seconds":
        try:
            value = int(value)
        except (TypeError, ValueError) as e:
            raise HTTPException(422, "Voice note limit must be a whole number of seconds") from e
        if not 10 <= value <= 600:
            raise HTTPException(422, "Voice note limit must be between 10 seconds and 10 minutes")
    if key == "rate_change_warn_pct":
        value = float(value)
    if key == "followup_nudge_days":
        if not isinstance(value, list) or not all(isinstance(x, (int, float)) and x > 0 for x in value):
            raise HTTPException(422, "Follow-up days must be a list of positive numbers")
    if key in ("karats", "categories"):
        if not isinstance(value, list) or not value or not all(isinstance(x, str) and x.strip() for x in value):
            raise HTTPException(422, f"{key} must be a non-empty list")
        value = [x.strip() for x in value]
    if key == "business_hours":
        if not isinstance(value, dict) or not {"open", "close", "days"} <= set(value):
            raise HTTPException(422, "Business hours need open, close and days")
    if key == "delivery_fees" and not isinstance(value, dict):
        raise HTTPException(422, "Delivery fees must be area → fee")
    if isinstance(default, bool):
        value = bool(value)
    return value


@router.get("")
def read_settings(db: Session = Depends(get_db), user: User = Depends(current_user)):
    data = get_all(db)
    data["bank_details_set"] = get_setting(db, "bank_details_encrypted") is not None
    return data


class SettingsIn(BaseModel):
    values: dict[str, Any]


@router.put("")
def update_settings(data: SettingsIn, db: Session = Depends(get_db), user: User = Depends(owner_only)):
    changed = {}
    for key, value in data.values.items():
        if key not in OWNER_ONLY_KEYS:
            raise HTTPException(422, f"Unknown setting {key}")
        value = _validate(key, value)
        old = set_setting(db, key, value)
        if old != value:
            audit(db, user.email, "setting_change", "setting", key, old, value)
            changed[key] = value
    db.commit()
    return {"changed": changed, "settings": get_all(db)}


class BankIn(BaseModel):
    bank_name: str = Field(min_length=2, max_length=100)
    account_name: str = Field(min_length=2, max_length=150)
    account_number: str = Field(pattern=r"^\d{10}$")


@router.get("/bank")
def get_bank(db: Session = Depends(get_db), _: User = Depends(owner_only)):
    import json

    enc = get_setting(db, "bank_details_encrypted")
    if not enc:
        return {"set": False}
    raw = decrypt(enc)
    return {"set": True, **(json.loads(raw) if raw else {})}


@router.put("/bank")
def set_bank(data: BankIn, db: Session = Depends(get_db), user: User = Depends(owner_only)):
    import json

    set_setting(db, "bank_details_encrypted", encrypt(json.dumps(data.model_dump())))
    audit(db, user.email, "bank_details_change", "setting", "bank_details", "(hidden)",
          {"bank_name": data.bank_name, "account_number": "******" + data.account_number[-4:]})
    db.commit()
    return {"set": True}


def bank_details_text(db: Session) -> str | None:
    import json

    enc = get_setting(db, "bank_details_encrypted")
    raw = decrypt(enc) if enc else None
    if not raw:
        return None
    b = json.loads(raw)
    return f"Bank: {b['bank_name']}\nAccount name: {b['account_name']}\nAccount number: {b['account_number']}"
