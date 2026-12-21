"""Copy everything from the local SQLite database into Postgres (e.g. Supabase).

Usage (from backend/, with DATABASE_URL set in .env to the Supabase connection string):
    python -m scripts.copy_to_postgres            # refuses if the target already has data
    python -m scripts.copy_to_postgres --replace  # wipes the target tables first

The target schema is created with Alembic first, then rows are copied table by
table in foreign-key order, then the id sequences are moved past the copied ids.
The SQLite file is only read, never changed.
"""
import argparse
import sys
from pathlib import Path

from sqlalchemy import create_engine, func, select, text

from alembic import command
from alembic.config import Config
from app.config import BASE_DIR, get_settings
from app.db import Base, make_engine, normalize_url
import app.models  # noqa: F401  (registers tables)

SQLITE_DEFAULT = f"sqlite:///{BASE_DIR / 'goldseller.db'}"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--source", default=SQLITE_DEFAULT)
    ap.add_argument("--replace", action="store_true", help="delete existing rows in the target first")
    args = ap.parse_args()

    target_url = normalize_url(get_settings().database_url)
    if not target_url.startswith("postgresql"):
        print("DATABASE_URL in .env is not a Postgres URL. Paste the Supabase connection string first.")
        return 1

    src = create_engine(args.source)
    dst = make_engine(target_url)

    print("1/4 Creating tables on the target (alembic upgrade head)…")
    cfg = Config(str(Path(BASE_DIR) / "alembic.ini"))
    cfg.set_main_option("script_location", str(Path(BASE_DIR) / "alembic"))
    command.upgrade(cfg, "head")

    tables = Base.metadata.sorted_tables  # parents before children
    with dst.begin() as conn:
        existing = sum(conn.execute(select(func.count()).select_from(t)).scalar_one() for t in tables)
        if existing and not args.replace:
            print(f"Target already has {existing} rows. Re-run with --replace to overwrite them.")
            return 1
        if existing:
            print("2/4 Clearing target tables…")
            names = ", ".join(f'"{t.name}"' for t in tables)
            conn.execute(text(f"TRUNCATE {names} RESTART IDENTITY CASCADE"))

    print("3/4 Copying rows…")
    total = 0
    with src.connect() as s, dst.begin() as d:
        src_tables = set(src.dialect.get_table_names(s))
        for t in tables:
            if t.name not in src_tables:
                print(f"   {t.name:22} (not in source, skipped)")
                continue
            src_cols = {c["name"] for c in src.dialect.get_columns(s, t.name)}
            cols = [c for c in t.columns if c.name in src_cols]
            rows = [dict(r._mapping) for r in s.execute(select(*cols))]
            for i in range(0, len(rows), 500):
                d.execute(t.insert(), rows[i : i + 500])
            total += len(rows)
            print(f"   {t.name:22} {len(rows)}")

        print("4/4 Fixing id counters…")
        for t in tables:
            pk = list(t.primary_key.columns)
            if len(pk) == 1 and pk[0].autoincrement in (True, "auto") and pk[0].type.python_type is int:
                d.execute(text(
                    f"SELECT setval(pg_get_serial_sequence('\"{t.name}\"', '{pk[0].name}'), "
                    f"COALESCE((SELECT MAX(\"{pk[0].name}\") FROM \"{t.name}\"), 0) + 1, false)"
                ))

    with src.connect() as s, dst.connect() as d:
        bad = []
        for t in tables:
            if t.name not in src.dialect.get_table_names(s):
                continue
            a = s.execute(select(func.count()).select_from(t)).scalar_one()
            b = d.execute(select(func.count()).select_from(t)).scalar_one()
            if a != b:
                bad.append(f"{t.name}: {a} vs {b}")
    if bad:
        print("Row counts differ:", *bad, sep="\n   ")
        return 1
    print(f"Done. {total} rows copied and verified.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
