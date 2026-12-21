"""Entry point for every incoming customer message (Telegram, Telegram Business and the website test chat)."""
from __future__ import annotations

import logging
import re
import threading
from collections import defaultdict
from dataclasses import dataclass

from ..config import get_settings
from ..db import SessionLocal
from ..models import Customer
from ..notifier import get_notifier, notify_owner
from ..settings_store import get_setting
from ..timeutil import now_local, today
from . import followups, messaging
from .customers import display_name, get_or_create

log = logging.getLogger(__name__)

STOP_RE = re.compile(r"^\s*/?(stop|unsubscribe|opt[\s-]?out|stop messaging me|no more messages)\s*[.!]*\s*$", re.I)
START_RE = re.compile(r"^\s*/?start\b", re.I)

_locks: dict[int, threading.Lock] = defaultdict(threading.Lock)
_locks_guard = threading.Lock()
_rl_warned: dict[int, float] = {}


def _lock_for(telegram_id: int) -> threading.Lock:
    with _locks_guard:
        return _locks[telegram_id]


@dataclass
class Incoming:
    telegram_id: int
    text: str
    name: str | None = None
    username: str | None = None
    business_connection_id: str | None = None
    is_test: bool = False
    audio_url: str | None = None  # set when the customer sent a voice note (text is then the transcript)


def handle_incoming(msg: Incoming) -> int | None:
    """Process one customer message end-to-end. Returns the customer id. Safe to call from any thread."""
    from ..ai import agent

    with _lock_for(msg.telegram_id):
        db = SessionLocal()
        replied = False  # once the customer has an answer, a later failure must not send the "trouble" message
        try:
            c = get_or_create(db, msg.telegram_id, msg.name, msg.username, is_test=msg.is_test)
            if msg.business_connection_id:
                c.business_connection_id = msg.business_connection_id
            messaging.record(db, c, "in", "customer", msg.text, audio_url=msg.audio_url)
            db.commit()

            if STOP_RE.match(msg.text):
                if not c.opted_out:
                    messaging.send_text(db, c, "No problem — you won't receive any more messages from us. "
                                               "If you ever want to chat again, just send /start. 💛", sender="system",
                                        force=True)
                    c.opted_out = True
                    followups.on_customer_message(db, c)
                    db.commit()
                return c.id
            if START_RE.match(msg.text) and c.opted_out:
                c.opted_out = False
            if c.opted_out:
                db.commit()
                return c.id

            followups.on_customer_message(db, c)
            db.commit()

            if c.ai_paused:
                if c.is_test:
                    messaging.send_text(db, c, "⚠️ Only you can see this: the AI is paused for this chat because it was "
                                               "handed to a person. Send /customer again (Telegram) or press Reset / "
                                               "Hand back to AI on the website to resume.", sender="system")
                    db.commit()
                if not c.is_test:
                    notify_owner(f"💬 {display_name(c)} (AI paused): {msg.text[:500]}",
                                 [[("Open chat", f"{get_settings().admin_base_url}/conversations/{c.id}")]])
                return c.id

            if not agent.allow_call(c.id):
                import time

                if time.monotonic() - _rl_warned.get(c.id, 0) > 60:
                    _rl_warned[c.id] = time.monotonic()
                    messaging.send_text(db, c, "Got your messages! Give me a moment to catch up 🙏", sender="system")
                    db.commit()
                return c.id

            if not agent._is_open(db, now_local()) and c.after_hours_notified_on != today():
                c.after_hours_notified_on = today()
                messaging.send_text(db, c, get_setting(db, "after_hours_message"), sender="system")
                db.commit()

            if messaging.delivers(c):
                get_notifier().send_chat_action(c.telegram_id, c.business_connection_id)

            result = agent.run_agent(db, c, is_test=c.is_test)
            if result.text:
                sent = None
                if msg.audio_url and result.ok and get_setting(db, "voice_replies"):
                    # A voice note gets a voice note straight back (no text first).
                    sent = messaging.send_voice_message(db, c, result.text, get_setting(db, "voice_name"))
                if sent is None:
                    sent = messaging.send_text(db, c, result.text, sender="ai")
                replied = sent is not None
                db.commit()  # save the reply now, before any slower follow-up work
            if result.problem and c.is_test:
                # Only the owner's test chat shows the real reason; customers just see the holding message.
                messaging.send_text(db, c, f"⚠️ Only you can see this: {result.problem}", sender="system")
            if not result.ok and not c.is_test:
                notify_owner(f"⚠️ The AI could not answer {display_name(c)}. They got a holding message — please check the chat.",
                             [[("Open chat", f"{get_settings().admin_base_url}/conversations/{c.id}")]])
            if c.stage in ("new",):
                c.stage = "browsing"
            _, refusals = agent.conversation_signals(db, c)
            if refusals >= 2 and agent.REFUSAL_RE.search(msg.text) and c.stage in ("browsing", "interested",
                                                                                    "negotiating"):
                c.stage = "lost"  # said no twice: stop selling and stop automatic nudges
            followups.after_ai_reply(db, c)
            db.commit()
            return c.id
        except Exception:
            db.rollback()
            log.exception("Failed to handle message from %s", msg.telegram_id)
            try:
                c = db.query(Customer).filter(Customer.telegram_id == msg.telegram_id).one_or_none()
                if replied:
                    log.warning("Reply to %s was delivered; skipped the fallback message", msg.telegram_id)
                elif c and not c.opted_out:
                    messaging.send_text(db, c, agent.FALLBACK_TEXT, sender="system")
                    db.commit()
            except Exception:
                log.exception("Failed to send fallback message")
            return None
        finally:
            db.close()
