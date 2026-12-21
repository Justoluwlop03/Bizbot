"""Generate the customer PDF catalogue from the products in the dashboard.

Usage (from the backend folder):
    python -m scripts.catalogue                  # -> ../catalogues/catalogue-YYYY-MM-DD.pdf
    python -m scripts.catalogue --sold-out       # also list items that are out of stock
    python -m scripts.catalogue --out my.pdf
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.catalogue import build_catalogue  # noqa: E402
from app.db import SessionLocal  # noqa: E402
from app.timeutil import today  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", type=Path, help="where to save the PDF")
    ap.add_argument("--sold-out", action="store_true", help="include out-of-stock products (marked 'Sold out')")
    args = ap.parse_args()
    out = args.out or ROOT / "catalogues" / f"catalogue-{today().isoformat()}.pdf"
    out.parent.mkdir(parents=True, exist_ok=True)
    with SessionLocal() as db:
        out.write_bytes(build_catalogue(db, include_sold_out=args.sold_out))
    print(f"Catalogue saved: {out}")


if __name__ == "__main__":
    main()
