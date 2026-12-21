"""Background jobs: follow-ups, 8am rates reminder, 9pm summary, birthdays, backups and keep-awake."""
import logging

from apscheduler.schedulers.background import BackgroundScheduler

from .backup import run_backup
from .config import get_settings
from .db import SessionLocal
from .notifier import notify_owner
from .services import followups, reports
from .services.rates import missing_karats
from .settings_store import get_setting
from .timeutil import now_local, today

log = logging.getLogger(__name__)
_scheduler: BackgroundScheduler | None = None


def job_followups() -> None:
    db = SessionLocal()
    try:
        n = followups.run_due(db)
        if n:
            log.info("Sent %s follow-ups", n)
    except Exception:
        log.exception("Follow-up job failed")
    finally:
        db.close()


def job_hourly() -> None:
    """Checks every hour so changing the reminder/summary hour on the website takes effect without a restart."""
    db = SessionLocal()
    try:
        hour = now_local().hour
        if hour == int(get_setting(db, "rates_reminder_hour") or 8):
            missing = missing_karats(db, today())
            if missing:
                notify_owner(f"⏰ Good morning! Today's gold rates are not set yet ({', '.join(missing)}).\n"
                             "Customers can't get calculated prices until you update them.",
                             [[("Update today's rates", f"{get_settings().admin_base_url}/rates")]])
        if hour == int(get_setting(db, "daily_summary_hour") or 21):
            notify_owner(reports.daily_summary_text())
    except Exception:
        log.exception("Hourly job failed")
    finally:
        db.close()


def job_birthdays() -> None:
    db = SessionLocal()
    try:
        followups.birthdays_job(db)
    except Exception:
        log.exception("Birthday job failed")
    finally:
        db.close()


def job_keep_awake() -> None:
    """Visit our own public address so the host sees traffic and doesn't put the server to sleep."""
    import urllib.request

    url = get_settings().keep_awake_url
    if not url:
        return
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "keep-awake"}), timeout=30) as r:
            log.debug("Keep-awake ping %s -> %s", url, r.status)
    except Exception as e:  # never crash the scheduler over a missed ping
        log.warning("Keep-awake ping to %s failed: %s", url, e)


def start() -> BackgroundScheduler:
    global _scheduler
    tz = get_settings().tz
    s = BackgroundScheduler(timezone=tz)
    s.add_job(job_followups, "interval", minutes=2, id="followups", max_instances=1, coalesce=True)
    s.add_job(job_hourly, "cron", minute=0, id="hourly", max_instances=1, coalesce=True)
    s.add_job(job_birthdays, "cron", hour=10, minute=5, id="birthdays", coalesce=True)
    s.add_job(run_backup, "cron", hour=2, minute=30, id="backup", coalesce=True)
    if get_settings().keep_awake_url:
        minutes = max(1, min(get_settings().keep_awake_minutes, 14))  # Render sleeps at 15 min
        s.add_job(job_keep_awake, "interval", minutes=minutes, id="keep_awake", max_instances=1, coalesce=True)
        log.info("Keep-awake on: pinging %s every %s min", get_settings().keep_awake_url, minutes)
    s.start()
    _scheduler = s
    return s


def stop() -> None:
    if _scheduler:
        _scheduler.shutdown(wait=False)
