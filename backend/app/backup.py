"""Daily database backup (pg_dump for PostgreSQL, file copy for SQLite)."""
import logging
import subprocess
from datetime import datetime
from pathlib import Path

from sqlalchemy.engine import make_url

from .config import get_settings

log = logging.getLogger(__name__)


def run_backup() -> Path | None:
    s = get_settings()
    folder = Path(s.backup_dir)
    folder.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    url = make_url(s.database_url)
    try:
        if url.get_backend_name() == "sqlite":
            src = Path(url.database)
            if not src.exists():
                return None
            dest = folder / f"backup-{stamp}.db"
            # SQLite's online backup: consistent even while the bot writes (WAL mode keeps recent
            # changes in a side file, which a plain file copy would miss).
            import sqlite3

            with sqlite3.connect(src) as live, sqlite3.connect(dest) as out:
                live.backup(out)
        else:
            dest = folder / f"backup-{stamp}.dump"
            env = {"PGPASSWORD": url.password or ""}
            cmd = ["pg_dump", "-Fc", "-h", url.host or "localhost", "-p", str(url.port or 5432),
                   "-U", url.username or "postgres", "-d", url.database or "", "-f", str(dest)]
            subprocess.run(cmd, check=True, env={**__import__("os").environ, **env}, timeout=600)
        backups = sorted(folder.glob("backup-*"))
        for old in backups[:-s.backup_keep]:
            old.unlink(missing_ok=True)
        log.info("Backup written to %s", dest)
        return dest
    except Exception:
        log.exception("Database backup failed")
        return None
