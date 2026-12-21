"""Telegram bot (python-telegram-bot v21+): customer chats, owner tools and Telegram Business mode."""
from __future__ import annotations

import asyncio
import logging
import re

from telegram import Update
from telegram.constants import ChatType
from telegram.ext import (
    Application,
    BusinessConnectionHandler,
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

from ..config import get_settings
from ..db import SessionLocal
from ..models import Customer
from ..services import approvals, messaging, reports
from ..services.conversation import Incoming, handle_incoming
from ..services.rates import save_rates
from ..settings_store import get_setting, set_setting
from ..timeutil import today

log = logging.getLogger(__name__)
RATE_CMD = re.compile(r"^(\d{1,2})\s*k?$", re.I)


def _is_owner(update: Update) -> bool:
    owner = get_settings().owner_telegram_chat_id
    return bool(owner and update.effective_chat and update.effective_chat.id == owner)


def _text_of(update: Update) -> str:
    m = update.effective_message
    if m is None:
        return ""
    if m.text:
        return m.text
    if m.caption:
        return m.caption
    if m.photo:
        return "[The customer sent a photo]"
    if m.voice or m.audio:
        return "[The customer sent a voice note — ask them to type it, please]"
    if m.sticker:
        return m.sticker.emoji or "[sticker]"
    return "[unsupported message]"


def _voice_settings() -> tuple[bool, int]:
    db = SessionLocal()
    try:
        return bool(get_setting(db, "voice_notes")), int(get_setting(db, "voice_max_seconds") or 120)
    finally:
        db.close()


async def _incoming_content(update: Update, context: ContextTypes.DEFAULT_TYPE) -> tuple[str, str | None]:
    """The message text, or for a voice note its transcript and saved audio URL."""
    m = update.effective_message
    media = (m.voice or m.audio or m.video_note) if m else None
    if media is None:
        return _text_of(update), None
    enabled, max_seconds = await asyncio.to_thread(_voice_settings)
    if not enabled:
        return "[The customer sent a voice note — ask them to type it, please]", None
    duration = int(getattr(media, "duration", 0) or 0)
    if duration > max_seconds:
        return (f"[The customer sent a {duration // 60}m{duration % 60:02d}s voice note, which is too long to listen to. "
                f"Ask them to send a shorter one (under {max(1, max_seconds // 60)} min) or type it.]"), None

    from .. import voice

    try:
        await context.bot.send_chat_action(chat_id=m.chat.id, action="typing",
                                           **({"business_connection_id": m.business_connection_id}
                                              if getattr(m, "business_connection_id", None) else {}))
    except Exception:
        pass
    try:
        tg_file = await context.bot.get_file(media.file_id)
        data = bytes(await tg_file.download_as_bytearray())
        ext = "ogg" if m.voice else (tg_file.file_path or "audio.mp3").rsplit(".", 1)[-1][:5]
        url = await asyncio.to_thread(voice.save_audio, data, ext)
        transcript = await asyncio.to_thread(voice.transcribe, data)
    except Exception:
        log.exception("Could not process a voice note")
        return "[The customer sent a voice note but it couldn't be processed — ask them to type it, please]", None
    if not transcript:
        return "[The customer sent a voice note but nothing could be heard — ask them to repeat it or type it]", url
    return f"🎤 {transcript}", url


async def on_customer_message(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if _is_owner(update):
        await on_owner_text(update, context)
        return
    user = update.effective_user
    chat = update.effective_chat
    if user is None or chat is None or chat.type != ChatType.PRIVATE:
        return
    name = " ".join(x for x in [user.first_name, user.last_name] if x) or None
    text, audio_url = await _incoming_content(update, context)
    await asyncio.to_thread(handle_incoming, Incoming(telegram_id=chat.id, text=text, name=name,
                                                      username=user.username, audio_url=audio_url))


async def on_business_message(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    m = update.business_message
    if m is None or m.chat.type != ChatType.PRIVATE:
        return
    conns = await asyncio.to_thread(_business_connections)
    owner_user_id = conns.get(m.business_connection_id)
    if owner_user_id is None:
        return  # connection disabled or unknown
    if m.from_user and m.from_user.id == owner_user_id:
        # The owner typed in their own business chat: pause the AI for that customer.
        await asyncio.to_thread(_pause_for_owner_reply, m.chat.id, m.text or "")
        return
    user = m.from_user
    name = " ".join(x for x in [user.first_name, user.last_name] if x) if user else None
    text, audio_url = await _incoming_content(update, context)
    await asyncio.to_thread(handle_incoming, Incoming(telegram_id=m.chat.id, text=text, name=name,
                                                      username=user.username if user else None,
                                                      business_connection_id=m.business_connection_id,
                                                      audio_url=audio_url))


def _business_connections() -> dict[str, int]:
    db = SessionLocal()
    try:
        return {k: int(v) for k, v in (get_setting(db, "business_connections") or {}).items()}
    finally:
        db.close()


def _pause_for_owner_reply(chat_id: int, text: str) -> None:
    db = SessionLocal()
    try:
        c = db.query(Customer).filter(Customer.telegram_id == chat_id).one_or_none()
        if c:
            c.ai_paused = True
            messaging.record(db, c, "out", "human", text)
            db.commit()
    finally:
        db.close()


async def on_business_connection(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    bc = update.business_connection

    def save():
        db = SessionLocal()
        try:
            conns = dict(get_setting(db, "business_connections") or {})
            if bc.is_enabled:
                conns[bc.id] = bc.user.id
            else:
                conns.pop(bc.id, None)
            set_setting(db, "business_connections", conns)
            db.commit()
        finally:
            db.close()

    await asyncio.to_thread(save)
    log.info("Business connection %s %s", bc.id, "enabled" if bc.is_enabled else "disabled")


# ---- owner ---------------------------------------------------------------------------

HELP = ("Owner commands:\n"
        "/rate 21k 95000 — set today's rate for a karat\n"
        "/rates — today's rates\n"
        "/summary — today's summary\n"
        "/customer — chat with the bot as if you were a customer (to test it)\n"
        "/owner — leave customer test mode\n"
        "/done — stop relaying your messages to a customer\n\n"
        "This chat is your owner chat, so normal messages here aren't answered by the AI. "
        "Send /customer to try the bot like a customer would.")


def _owner_test_mode() -> bool:
    db = SessionLocal()
    try:
        return bool(get_setting(db, "owner_test_mode"))
    finally:
        db.close()


def _set_owner_test_mode(on: bool) -> None:
    db = SessionLocal()
    try:
        set_setting(db, "owner_test_mode", on)
        db.commit()
    finally:
        db.close()


async def _as_test_customer(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """The owner chatting as a customer: real AI replies in Telegram, kept out of reports and follow-ups."""
    user = update.effective_user
    name = " ".join(x for x in [user.first_name, user.last_name] if x) if user else "Owner"
    text, audio_url = await _incoming_content(update, context)
    await asyncio.to_thread(handle_incoming, Incoming(telegram_id=update.effective_chat.id, text=text,
                                                      name=f"{name} (test)", is_test=True, audio_url=audio_url))


def _resume_owner_test_chat(chat_id: int) -> None:
    db = SessionLocal()
    try:
        c = db.query(Customer).filter(Customer.telegram_id == chat_id).one_or_none()
        if c is not None and c.ai_paused:
            c.ai_paused = False
            db.commit()
    finally:
        db.close()


async def cmd_customer(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not _is_owner(update):
        await on_customer_message(update, context)
        return
    await asyncio.to_thread(_set_owner_test_mode, True)
    await asyncio.to_thread(_resume_owner_test_chat, update.effective_chat.id)
    await update.effective_message.reply_text(
        "🧪 Customer test mode is on. Talk to me like a customer would and the AI will reply using your "
        "dashboard info. Approvals still appear on the website. Send /owner to switch back.")


async def cmd_owner(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not _is_owner(update):
        return
    await asyncio.to_thread(_set_owner_test_mode, False)
    await update.effective_message.reply_text(f"👔 Back in owner mode.\n\n{HELP}")


async def cmd_start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if _is_owner(update):
        await update.effective_message.reply_text(f"Hi boss 👋\n\n{HELP}")
        return
    await on_customer_message(update, context)


async def cmd_rate(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not _is_owner(update):
        return
    args = context.args or []
    if len(args) != 2 or not RATE_CMD.match(args[0]) or not args[1].replace(",", "").isdigit():
        await update.effective_message.reply_text("Usage: /rate 21k 95000")
        return
    karat = f"{RATE_CMD.match(args[0]).group(1)}k"
    price = int(args[1].replace(",", ""))

    def save():
        db = SessionLocal()
        try:
            if karat not in get_setting(db, "karats"):
                return f"Unknown karat {karat}. Karats: {', '.join(get_setting(db, 'karats'))}"
            res = save_rates(db, today(), [{"karat": karat, "price_per_gram": price}], actor="owner (Telegram)",
                             confirm_big_changes=True)
            db.commit()
            warn = ""
            if res["warnings"]:
                w = res["warnings"][0]
                warn = f"\n⚠️ That's a {w['change_pct']:+.1f}% change from ₦{w['previous']:,}. Double-check it."
            return f"✅ {karat} set to ₦{price:,}/g for today.{warn}"
        finally:
            db.close()

    await update.effective_message.reply_text(await asyncio.to_thread(save))


async def cmd_rates(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not _is_owner(update):
        return
    await update.effective_message.reply_text(await asyncio.to_thread(reports.rates_text))


async def cmd_summary(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not _is_owner(update):
        return
    await update.effective_message.reply_text(await asyncio.to_thread(reports.daily_summary_text))


async def cmd_done(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not _is_owner(update):
        return

    def clear():
        db = SessionLocal()
        try:
            set_setting(db, "owner_reply_target", None)
            db.commit()
        finally:
            db.close()

    await asyncio.to_thread(clear)
    await update.effective_message.reply_text("Relay stopped. Use the website to hand the chat back to the AI.")


async def on_owner_text(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """When the owner chose 'Reply myself', their messages are relayed to that customer."""
    text = update.effective_message.text or ""

    def relay():
        db = SessionLocal()
        try:
            target = get_setting(db, "owner_reply_target")
            if not target:
                return None
            c = db.get(Customer, int(target))
            if c is None:
                return None
            messaging.send_text(db, c, text, sender="human")
            db.commit()
            return c.name or f"customer #{c.id}"
        finally:
            db.close()

    who = await asyncio.to_thread(relay)
    if who:
        await update.effective_message.reply_text(f"↪️ Sent to {who}. Send /done when finished.")
    elif await asyncio.to_thread(_owner_test_mode):
        await _as_test_customer(update, context)
    else:
        await update.effective_message.reply_text(HELP)


async def on_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    q = update.callback_query
    if not _is_owner(update):
        await q.answer("Not allowed", show_alert=True)
        return
    m = re.match(r"^appr:(\d+):(approve|decline|reply)$", q.data or "")
    if not m:
        await q.answer()
        return
    aid, action = int(m.group(1)), m.group(2)

    def decide():
        db = SessionLocal()
        try:
            if action == "reply":
                a = approvals.reply_myself(db, aid, "owner (Telegram)")
                db.commit()
                return f"AI paused. Type your reply here and I'll send it to {a.customer.name or 'the customer'}."
            approvals.decide(db, aid, action == "approve", "owner (Telegram)")
            db.commit()
            return "Done ✅" if action == "approve" else "Declined"
        except approvals.ApprovalError as e:
            db.rollback()
            return str(e)
        finally:
            db.close()

    result = await asyncio.to_thread(decide)
    await q.answer(result[:200], show_alert=len(result) > 40)


def build_application() -> Application:
    s = get_settings()
    builder = Application.builder().token(s.telegram_bot_token).concurrent_updates(True)
    if s.telegram_mode != "polling":
        builder = builder.updater(None)
    app = builder.build()
    app.add_handler(CommandHandler("start", cmd_start))
    app.add_handler(CommandHandler("rate", cmd_rate))
    app.add_handler(CommandHandler("rates", cmd_rates))
    app.add_handler(CommandHandler("summary", cmd_summary))
    app.add_handler(CommandHandler("done", cmd_done))
    app.add_handler(CommandHandler("customer", cmd_customer))
    app.add_handler(CommandHandler("owner", cmd_owner))
    app.add_handler(CallbackQueryHandler(on_callback))
    app.add_handler(BusinessConnectionHandler(on_business_connection))
    app.add_handler(MessageHandler(filters.UpdateType.BUSINESS_MESSAGES, on_business_message))
    app.add_handler(MessageHandler(filters.UpdateType.MESSAGE & ~filters.COMMAND, on_customer_message))
    return app
