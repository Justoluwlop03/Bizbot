"""Move product photos and voice-note recordings from backend/media/ to Supabase Storage.

Usage (from backend/, with STORAGE_BACKEND=supabase, SUPABASE_URL and SUPABASE_SECRET_KEY in .env):
    python -m scripts.move_media_to_supabase

Uploads each file the database points to, then switches that record to the Supabase URL.
Local files are left in place as a backup. Safe to run again: records already on Supabase are skipped.
"""
import mimetypes
import sys
from pathlib import Path

from app.config import get_settings
from app.db import SessionLocal
from app.models import Message, ProductPhoto
from app.storage import ensure_bucket, save_file


def _local(url: str) -> Path:
    return Path(get_settings().media_dir) / url.removeprefix("/media/")


def main() -> int:
    s = get_settings()
    if s.storage_backend != "supabase":
        print("Set STORAGE_BACKEND=supabase in .env first.")
        return 1
    ensure_bucket()
    print(f"Bucket '{s.supabase_bucket}' ready.")
    db = SessionLocal()
    moved = missing = 0
    try:
        for ph in db.query(ProductPhoto).filter(ProductPhoto.url.like("/media/%")).all():
            f = _local(ph.url)
            if not f.is_file():
                print(f"   photo #{ph.id}: file not found ({ph.url}), left as is")
                missing += 1
                continue
            key = ph.url.removeprefix("/media/")
            ph.url = save_file(f.read_bytes(), key, mimetypes.guess_type(f.name)[0] or "image/jpeg")
            ph.storage_key = key
            moved += 1
            db.commit()
        for m in db.query(Message).filter(Message.audio_url.like("/media/%")).all():
            f = _local(m.audio_url)
            if not f.is_file():
                print(f"   voice message #{m.id}: file not found, left as is")
                missing += 1
                continue
            m.audio_url = save_file(f.read_bytes(), m.audio_url.removeprefix("/media/"), "audio/ogg")
            moved += 1
            db.commit()
    finally:
        db.close()
    print(f"Done. {moved} files moved to Supabase, {missing} missing on disk.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
