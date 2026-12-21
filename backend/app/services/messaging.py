"""Recording and sending customer messages. Every outbound message goes through here."""
from __future__ import annotations

import logging

from sqlalchemy.orm import Session

from ..models import Customer, Message, Product
from ..notifier import Buttons, PhotoRef, get_notifier
from ..timeutil import now_utc

log = logging.getLogger(__name__)


def record(db: Session, customer: Customer, direction: str, sender: str, text: str,
           photos: list[str] | None = None, audio_url: str | None = None) -> Message:
    m = Message(customer_id=customer.id, direction=direction, sender=sender, text=text or "", photo_urls=photos or [],
                audio_url=audio_url)
    db.add(m)
    customer.last_message_at = now_utc()
    if direction == "in":
        customer.last_customer_message_at = customer.last_message_at
    return m


def delivers(customer: Customer) -> bool:
    """Real customers, and the owner testing from their own Telegram, get real messages.
    The website test chat (negative fake chat ids) never touches Telegram."""
    return not customer.is_test or customer.telegram_id > 0


def send_text(db: Session, customer: Customer, text: str, sender: str = "ai", buttons: Buttons | None = None,
              force: bool = False) -> Message | None:
    """Send a message to a customer. Opted-out customers are never messaged unless ``force`` (opt-out confirmation)."""
    if customer.opted_out and not force:
        return None
    if delivers(customer):
        get_notifier().send_text(customer.telegram_id, text, buttons, customer.business_connection_id)
    return record(db, customer, "out", sender, text)


def send_voice_message(db: Session, customer: Customer, text: str, voice_name: str) -> Message | None:
    """Answer with a voice note instead of text. Returns the recorded message, or None if it could not be made
    or sent, in which case the caller sends ``text`` as a normal message so the customer still gets an answer.
    If the reply is too long to speak in full, the voice note covers the start and the full text follows it."""
    from .. import voice

    if customer.opted_out:
        return None
    try:
        if delivers(customer):
            get_notifier().send_chat_action(customer.telegram_id, customer.business_connection_id, "record_voice")
        audio = voice.synthesize(text, voice_name)
        if delivers(customer):
            if get_notifier().send_voice(customer.telegram_id, audio, customer.business_connection_id) is None:
                return None
        url = voice.save_audio(audio)
    except Exception:
        log.exception("Voice reply failed for customer %s; sending text instead", customer.id)
        return None
    m = record(db, customer, "out", "ai", text, audio_url=url)
    if voice.speakable(text) != voice.speakable(text, limit=10**6) and delivers(customer):
        get_notifier().send_text(customer.telegram_id, text, None, customer.business_connection_id)
    return m


def _photo_available(p) -> bool:
    if p.telegram_file_id or not p.url.startswith("/media/"):
        return True
    from pathlib import Path

    from ..config import get_settings

    return (Path(get_settings().media_dir) / p.url.removeprefix("/media/")).is_file()


def send_product_photos(db: Session, customer: Customer, product: Product, caption: str = "",
                        sender: str = "ai") -> Message | None:
    """Returns None (and records nothing) when no photo could be sent, so the AI describes the item instead."""
    if customer.opted_out or not product.photos:
        return None
    photos = [p for p in sorted(product.photos, key=lambda p: p.position) if _photo_available(p)][:4]
    if not photos:
        log.warning("Product %s has photos on record but none of the files exist", product.id)
        return None
    if delivers(customer):
        refs = [PhotoRef(url=p.url, telegram_file_id=p.telegram_file_id, photo_id=p.id) for p in photos]
        cache = get_notifier().send_photos(customer.telegram_id, refs, caption, customer.business_connection_id)
        if cache is None:  # Telegram refused or failed
            return None
        for p in photos:
            if p.id in cache:
                p.telegram_file_id = cache[p.id]
    return record(db, customer, "out", sender, caption or f"[Photos: {product.name}]", [p.url for p in photos])
