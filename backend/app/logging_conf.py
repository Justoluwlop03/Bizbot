"""Structured JSON logs to stdout, and errors saved to the database for the owner's error page."""
import json
import logging
import sys
import threading
import traceback

_local = threading.local()


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        data = {"ts": self.formatTime(record, "%Y-%m-%dT%H:%M:%S"), "level": record.levelname,
                "logger": record.name, "msg": record.getMessage()}
        if record.exc_info:
            data["exc"] = "".join(traceback.format_exception(*record.exc_info))[-4000:]
        return json.dumps(data, ensure_ascii=False)


class DBErrorHandler(logging.Handler):
    def emit(self, record: logging.LogRecord) -> None:
        if getattr(_local, "busy", False) or record.name.startswith("sqlalchemy"):
            return
        _local.busy = True
        try:
            from .db import SessionLocal
            from .models import ErrorLog

            db = SessionLocal()
            try:
                tb = "".join(traceback.format_exception(*record.exc_info))[-8000:] if record.exc_info else None
                db.add(ErrorLog(level=record.levelname, logger=record.name[:100], message=record.getMessage()[:4000],
                                traceback=tb))
                db.commit()
            finally:
                db.close()
        except Exception:  # noqa: BLE001 - never let logging crash the app
            pass
        finally:
            _local.busy = False


def setup_logging(level: str = "INFO") -> None:
    root = logging.getLogger()
    root.setLevel(level)
    for h in list(root.handlers):
        root.removeHandler(h)
    out = logging.StreamHandler(sys.stdout)
    out.setFormatter(JsonFormatter())
    root.addHandler(out)
    dbh = DBErrorHandler(level=logging.ERROR)
    root.addHandler(dbh)
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("apscheduler").setLevel(logging.WARNING)
