from datetime import date

from sqlalchemy.orm import Session

from ..audit import audit
from ..models import GoldRate
from ..settings_store import get_setting


def rates_for(db: Session, d: date) -> dict[str, GoldRate]:
    return {r.karat: r for r in db.query(GoldRate).filter(GoldRate.date == d).all()}


def missing_karats(db: Session, d: date) -> list[str]:
    have = rates_for(db, d)
    return [k for k in get_setting(db, "karats") if k not in have]


def previous_rate(db: Session, karat: str, before: date) -> GoldRate | None:
    return (db.query(GoldRate).filter(GoldRate.karat == karat, GoldRate.date < before)
            .order_by(GoldRate.date.desc()).first())


def save_rates(db: Session, d: date, rates: list[dict], actor: str, confirm_big_changes: bool = False) -> dict:
    """Upsert rates for a date. Returns warnings for moves above the configured % unless confirmed."""
    warn_pct = float(get_setting(db, "rate_change_warn_pct") or 10)
    warnings = []
    for r in rates:
        prev = previous_rate(db, r["karat"], d)
        if prev:
            pct = (r["price_per_gram"] - prev.price_per_gram) / prev.price_per_gram * 100
            if abs(pct) > warn_pct:
                warnings.append({"karat": r["karat"], "previous": prev.price_per_gram, "new": r["price_per_gram"],
                                 "change_pct": round(pct, 2)})
    if warnings and not confirm_big_changes:
        return {"needs_confirmation": True, "warnings": warnings}
    existing = rates_for(db, d)
    for r in rates:
        row = existing.get(r["karat"])
        old = {"price_per_gram": row.price_per_gram, "buyback_per_gram": row.buyback_per_gram} if row else None
        if row is None:
            row = GoldRate(date=d, karat=r["karat"])
            db.add(row)
        row.price_per_gram = int(r["price_per_gram"])
        row.buyback_per_gram = r.get("buyback_per_gram")
        row.set_by = actor
        new = {"price_per_gram": row.price_per_gram, "buyback_per_gram": row.buyback_per_gram}
        if old != new:
            audit(db, actor, "rate_set", "gold_rate", f"{d.isoformat()} {r['karat']}", old, new)
    return {"needs_confirmation": False, "warnings": warnings, "saved": len(rates), "date": d.isoformat()}
