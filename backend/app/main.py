"""FastAPI app: JSON API for the Next.js admin, Telegram webhook, scheduler."""
from __future__ import annotations

import asyncio
import hmac
import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from . import notifier
from .config import get_settings
from .logging_conf import setup_logging
from .routers import auth, knowledge, ops, products, rates, settings, ai_keys

log = logging.getLogger("app")
_tg_app = None
_tasks: set[asyncio.Task] = set()


async def _start_telegram(app_state) -> None:
    global _tg_app
    s = get_settings()
    if not s.telegram_bot_token or s.telegram_mode == "off":
        log.warning("Telegram is off (no TELEGRAM_BOT_TOKEN or TELEGRAM_MODE=off). Owner alerts are logged only.")
        return
    from .bot.telegram import build_application

    _tg_app = build_application()
    await _tg_app.initialize()
    await _tg_app.start()
    notifier.set_notifier(notifier.TelegramNotifier(_tg_app.bot, asyncio.get_running_loop()))
    allowed = ["message", "callback_query", "business_connection", "business_message"]
    if s.telegram_mode == "polling":
        await _tg_app.bot.delete_webhook()
        await _tg_app.updater.start_polling(allowed_updates=allowed)
        log.info("Telegram bot polling for updates")
    else:
        url = f"{s.public_base_url.rstrip('/')}/telegram/webhook"
        await _tg_app.bot.set_webhook(url, secret_token=s.telegram_webhook_secret or None, allowed_updates=allowed)
        log.info("Telegram webhook set to %s", url)


async def _start_telegram_with_retry(app_state) -> None:
    """No internet at startup must not take the dashboard down: keep retrying Telegram in the background."""
    global _tg_app
    delay = 10
    while True:
        try:
            await _start_telegram(app_state)
            if delay > 10:
                log.info("Telegram connected after retrying")
            return
        except Exception as e:  # noqa: BLE001 - network errors come in many types
            if _tg_app is not None:
                try:
                    await _tg_app.shutdown()
                except Exception:  # noqa: BLE001
                    pass
                _tg_app = None
            log.warning("Can't reach Telegram (%s). The dashboard is up; retrying in %ss…", e, delay)
            await asyncio.sleep(delay)
            delay = min(delay * 2, 120)


async def _stop_telegram() -> None:
    if _tg_app is None:
        return
    if _tg_app.updater and _tg_app.updater.running:
        await _tg_app.updater.stop()
    await _tg_app.stop()
    await _tg_app.shutdown()


def run_migrations() -> None:
    from alembic import command
    from alembic.config import Config

    from .config import BASE_DIR

    cfg = Config(str(BASE_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(BASE_DIR / "alembic"))
    command.upgrade(cfg, "head")
    setup_logging()  # alembic's fileConfig resets logging


@asynccontextmanager
async def lifespan(app: FastAPI):
    s = get_settings()
    setup_logging()
    if s.secret_key.startswith("dev-only") and s.is_production:
        raise RuntimeError("Set a strong SECRET_KEY in production")
    if s.environment != "test":
        run_migrations()
    Path(s.media_dir).mkdir(parents=True, exist_ok=True)
    try:
        await asyncio.wait_for(_start_telegram(app.state), timeout=30)
    except Exception as e:  # noqa: BLE001
        global _tg_app
        if _tg_app is not None:
            try:
                await _tg_app.shutdown()
            except Exception:  # noqa: BLE001
                pass
            _tg_app = None
        log.warning("Telegram unavailable at startup (%s); starting without it and retrying in the background", e)
        task = asyncio.create_task(_start_telegram_with_retry(app.state))
        _tasks.add(task)
        task.add_done_callback(_tasks.discard)
    from . import scheduler

    if s.environment != "test":
        scheduler.start()
    log.info("Gold Seller API started (%s)", s.environment)
    yield
    scheduler.stop()
    for t in list(_tasks):
        t.cancel()
    await _stop_telegram()


app = FastAPI(title="Gold Seller AI", lifespan=lifespan, docs_url="/api/docs", openapi_url="/api/openapi.json")
app.add_middleware(CORSMiddleware, allow_origins=[o.strip() for o in get_settings().cors_origins.split(",") if o.strip()],
                   allow_credentials=True, allow_methods=["*"], allow_headers=["*"])

for r in (auth.router, auth.users_router, rates.router, products.router, knowledge.router, settings.router, ops.router,
          ai_keys.router):
    app.include_router(r)

Path(get_settings().media_dir).mkdir(parents=True, exist_ok=True)
app.mount("/media", StaticFiles(directory=get_settings().media_dir), name="media")


@app.exception_handler(Exception)
async def unhandled(request: Request, exc: Exception):
    log.exception("Unhandled error on %s %s", request.method, request.url.path)
    return JSONResponse({"detail": "Something went wrong. The error has been logged."}, status_code=500)


@app.api_route("/api/health", methods=["GET", "HEAD"])
def health():
    return {"ok": True, "telegram": _tg_app is not None}


@app.post("/telegram/webhook")
async def telegram_webhook(request: Request):
    s = get_settings()
    if _tg_app is None:
        raise HTTPException(503, "Bot not running")
    if s.telegram_webhook_secret:
        sent = request.headers.get("X-Telegram-Bot-Api-Secret-Token", "")
        if not hmac.compare_digest(sent, s.telegram_webhook_secret):
            raise HTTPException(403, "Bad secret")
    from telegram import Update

    data = await request.json()
    update = Update.de_json(data, _tg_app.bot)
    # Process in the background so Telegram gets a fast 200 even while Claude is thinking.
    task = asyncio.create_task(_tg_app.process_update(update))
    _tasks.add(task)
    task.add_done_callback(_tasks.discard)
    return {"ok": True}
