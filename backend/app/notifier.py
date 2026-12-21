"""Thread-safe outbound messaging.

Services, the scheduler and the website are synchronous and run in worker threads.
They call the active notifier, which hands the coroutine to the bot's event loop.
Tests and the website test-chat use ``RecordingNotifier`` instead.
"""
from __future__ import annotations

import asyncio
import logging
import threading
from dataclasses import dataclass, field
from pathlib import Path

from .config import get_settings

log = logging.getLogger(__name__)

Buttons = list[list[tuple[str, str]]]  # rows of (label, callback_data | url)


@dataclass
class PhotoRef:
    url: str
    telegram_file_id: str | None = None
    photo_id: int | None = None


@dataclass
class Sent:
    kind: str
    chat_id: int
    text: str = ""
    photos: list[str] = field(default_factory=list)
    buttons: Buttons | None = None
    message_id: int = 0


def _public_url(url: str) -> bool:
    from urllib.parse import urlparse

    host = (urlparse(url).hostname or "").lower()
    return bool(host) and "." in host and host not in ("localhost", "127.0.0.1", "0.0.0.0") \
        and not host.startswith(("192.168.", "10.", "127."))


class Notifier:
    def send_text(self, chat_id: int, text: str, buttons: Buttons | None = None,
                  business_connection_id: str | None = None) -> int | None:
        raise NotImplementedError

    def send_photos(self, chat_id: int, photos: list[PhotoRef], caption: str = "",
                    business_connection_id: str | None = None) -> dict[int, str]:
        """Returns {photo_id: telegram_file_id} for caching, or None if sending failed."""
        raise NotImplementedError

    def edit_text(self, chat_id: int, message_id: int, text: str) -> None:
        raise NotImplementedError

    def send_voice(self, chat_id: int, audio: bytes, business_connection_id: str | None = None) -> int | None:
        raise NotImplementedError

    def send_chat_action(self, chat_id: int, business_connection_id: str | None = None,
                         action: str = "typing") -> None:
        return None


class RecordingNotifier(Notifier):
    def __init__(self) -> None:
        self.sent: list[Sent] = []
        self._next = 1
        self._lock = threading.Lock()

    def _id(self) -> int:
        with self._lock:
            self._next += 1
            return self._next

    def send_text(self, chat_id, text, buttons=None, business_connection_id=None):
        mid = self._id()
        self.sent.append(Sent("text", chat_id, text, buttons=buttons, message_id=mid))
        log.info("[recorded] to %s: %s", chat_id, text[:120])
        return mid

    def send_photos(self, chat_id, photos, caption="", business_connection_id=None):
        self.sent.append(Sent("photos", chat_id, caption, photos=[p.url for p in photos], message_id=self._id()))
        return {}

    def edit_text(self, chat_id, message_id, text):
        self.sent.append(Sent("edit", chat_id, text, message_id=message_id))

    def send_voice(self, chat_id, audio, business_connection_id=None):
        mid = self._id()
        self.sent.append(Sent("voice", chat_id, f"[voice {len(audio)} bytes]", message_id=mid))
        return mid

    def to(self, chat_id: int) -> list[Sent]:
        return [s for s in self.sent if s.chat_id == chat_id]


class TelegramNotifier(Notifier):
    def __init__(self, bot, loop: asyncio.AbstractEventLoop) -> None:
        self.bot = bot
        self.loop = loop

    def _run(self, coro, timeout: float = 60):
        try:
            running = asyncio.get_running_loop()
        except RuntimeError:
            running = None
        if running is self.loop:
            # Called on the loop thread: schedule without waiting to avoid a deadlock.
            asyncio.ensure_future(coro)
            return None
        return asyncio.run_coroutine_threadsafe(coro, self.loop).result(timeout=timeout)

    @staticmethod
    def _markup(buttons: Buttons | None):
        if not buttons:
            return None
        from telegram import InlineKeyboardButton, InlineKeyboardMarkup

        rows = []
        for row in buttons:
            r = []
            for label, data in row:
                if data.startswith("http"):
                    if not _public_url(data):
                        continue  # Telegram rejects localhost links and would drop the whole message
                    r.append(InlineKeyboardButton(label, url=data))
                else:
                    r.append(InlineKeyboardButton(label, callback_data=data))
            if r:
                rows.append(r)
        return InlineKeyboardMarkup(rows) if rows else None

    def send_text(self, chat_id, text, buttons=None, business_connection_id=None):
        async def go():
            kwargs = {"business_connection_id": business_connection_id} if business_connection_id else {}
            m = await self.bot.send_message(chat_id=chat_id, text=text[:4096], reply_markup=self._markup(buttons), **kwargs)
            return m.message_id

        try:
            return self._run(go())
        except Exception:
            log.exception("Telegram send_text failed (chat %s)", chat_id)
            return None

    @staticmethod
    def _media_source(p: PhotoRef):
        if p.telegram_file_id:
            return p.telegram_file_id
        if p.url.startswith("/media/"):
            path = Path(get_settings().media_dir) / p.url.removeprefix("/media/")
            return path.read_bytes()
        return p.url

    def send_photos(self, chat_id, photos, caption="", business_connection_id=None):
        from telegram import InputMediaPhoto

        async def go():
            kwargs = {"business_connection_id": business_connection_id} if business_connection_id else {}
            cache: dict[int, str] = {}
            if len(photos) == 1:
                m = await self.bot.send_photo(chat_id=chat_id, photo=self._media_source(photos[0]),
                                              caption=caption[:1024] or None, **kwargs)
                msgs = [m]
            else:
                media = [InputMediaPhoto(self._media_source(p), caption=(caption[:1024] if i == 0 and caption else None))
                         for i, p in enumerate(photos[:10])]
                msgs = await self.bot.send_media_group(chat_id=chat_id, media=media, **kwargs)
            for p, m in zip(photos, msgs):
                if p.photo_id and m.photo and not p.telegram_file_id:
                    cache[p.photo_id] = m.photo[-1].file_id
            return cache

        try:
            return self._run(go()) or {}
        except Exception:
            log.exception("Telegram send_photos failed (chat %s)", chat_id)
            return None

    def edit_text(self, chat_id, message_id, text):
        async def go():
            await self.bot.edit_message_text(chat_id=chat_id, message_id=message_id, text=text[:4096])

        try:
            self._run(go())
        except Exception:
            log.warning("Telegram edit failed (chat %s, msg %s)", chat_id, message_id)

    def send_voice(self, chat_id, audio, business_connection_id=None):
        async def go():
            kwargs = {"business_connection_id": business_connection_id} if business_connection_id else {}
            m = await self.bot.send_voice(chat_id=chat_id, voice=audio, **kwargs)
            return m.message_id

        try:
            return self._run(go())
        except Exception:
            log.exception("Telegram send_voice failed (chat %s)", chat_id)
            return None

    def send_chat_action(self, chat_id, business_connection_id=None, action="typing"):
        async def go():
            kwargs = {"business_connection_id": business_connection_id} if business_connection_id else {}
            await self.bot.send_chat_action(chat_id=chat_id, action=action, **kwargs)

        try:
            self._run(go(), timeout=10)
        except Exception:
            pass


_active: Notifier = RecordingNotifier()


def set_notifier(n: Notifier) -> None:
    global _active
    _active = n


def get_notifier() -> Notifier:
    return _active


def notify_owner(text: str, buttons: Buttons | None = None) -> int | None:
    chat = get_settings().owner_telegram_chat_id
    if not chat:
        log.info("Owner alert (no OWNER_TELEGRAM_CHAT_ID set): %s", text)
        return None
    return get_notifier().send_text(chat, text, buttons)
