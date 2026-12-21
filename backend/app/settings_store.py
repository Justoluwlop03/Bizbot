"""Key/value settings with typed defaults. Read on every bot reply, so changes apply instantly."""
from typing import Any

from sqlalchemy.orm import Session

from .models import Setting

DEFAULTS: dict[str, Any] = {
    "business_name": "",  # set by the owner in Settings → Business
    "karats": ["18k", "21k", "22k", "24k"],
    "categories": ["ring", "chain", "earrings", "bangle", "pendant", "set", "bracelet", "custom"],
    "bot_name": "Ada",
    "tone": "friendly",  # friendly | formal
    "reply_in_pidgin": True,
    "max_discount_pct": 3.0,
    "human_order_threshold": 2_000_000,
    "rate_change_warn_pct": 10.0,
    "price_rounding": 500,
    "followup_nudge_days": [1, 3],
    "max_followups": 2,
    "thank_you_days": 2,
    "birthday_days_before": 7,
    "open_24_7": False,  # when on, business hours are ignored and the shop is always open
    "business_hours": {"open": "09:00", "close": "19:00", "days": [0, 1, 2, 3, 4, 5]},  # Mon=0
    "after_hours_message": "Thanks for reaching out! We're closed right now but I can still help you browse. "
    "Orders, approvals and special requests will be confirmed when we open by 9am.",
    "currency_symbol": "₦",
    "max_photos": 6,
    "delivery_fees": {},  # area -> fee; empty until the owner sets them
    "pickup_available": True,
    "rates_reminder_hour": 8,
    "daily_summary_hour": 21,
    "voice_notes": True,  # understand customers' voice notes
    "voice_replies": True,  # answer a voice note with a voice note (plus the text)
    "voice_name": "af_heart",
    "voice_max_seconds": 120,
    "owner_reply_target": None,
    "owner_test_mode": False,
}

# Settings only the owner may edit (AI rules); staff can read nothing sensitive from here.
OWNER_ONLY_KEYS = set(DEFAULTS) - {"owner_reply_target", "owner_test_mode"}
# Never returned by the generic settings API
HIDDEN_KEYS = {"bank_details_encrypted", "owner_reply_target", "owner_test_mode", "ai_keys_encrypted"}


def business_name(db: Session) -> str:
    """The shop's name, or a neutral phrase until the owner sets one."""
    return (get_setting(db, "business_name") or "").strip() or "our shop"


def get_setting(db: Session, key: str) -> Any:
    row = db.get(Setting, key)
    if row is None:
        return DEFAULTS.get(key)
    return row.value


def get_all(db: Session) -> dict[str, Any]:
    out = dict(DEFAULTS)
    for row in db.query(Setting).all():
        out[row.key] = row.value
    for k in HIDDEN_KEYS:
        out.pop(k, None)
    return out


def set_setting(db: Session, key: str, value: Any) -> Any:
    row = db.get(Setting, key)
    old = row.value if row else DEFAULTS.get(key)
    if row is None:
        db.add(Setting(key=key, value=value))
    else:
        row.value = value
    return old
