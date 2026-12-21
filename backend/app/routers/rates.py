"""Daily gold rates."""
import datetime as dt
from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from ..db import get_db
from ..deps import current_user, owner_only
from ..models import GoldRate, User
from ..services.rates import missing_karats, rates_for, save_rates
from ..settings_store import get_setting
from ..timeutil import today

router = APIRouter(prefix="/api/rates", tags=["rates"])


class RateIn(BaseModel):
    karat: str
    price_per_gram: int = Field(gt=0, lt=100_000_000)
    buyback_per_gram: int | None = Field(default=None, ge=0, lt=100_000_000)


class RatesIn(BaseModel):
    date: dt.date | None = None
    rates: list[RateIn]
    confirm_big_changes: bool = False


@router.get("/today")
def get_today(db: Session = Depends(get_db), _: User = Depends(current_user)):
    d = today()
    karats = get_setting(db, "karats")
    current = rates_for(db, d)
    prev_date = db.query(GoldRate.date).filter(GoldRate.date < d).order_by(GoldRate.date.desc()).limit(1).scalar()
    previous = rates_for(db, prev_date) if prev_date else {}
    rows = []
    for k in karats:
        cur, prev = current.get(k), previous.get(k)
        row = {"karat": k, "price_per_gram": cur.price_per_gram if cur else None,
               "buyback_per_gram": cur.buyback_per_gram if cur else None,
               "previous": prev.price_per_gram if prev else None,
               "previous_buyback": prev.buyback_per_gram if prev else None,
               "set_by": cur.set_by if cur else None,
               "updated_at": cur.updated_at.isoformat() if cur else None}
        if cur and prev:
            row["change"] = cur.price_per_gram - prev.price_per_gram
            row["change_pct"] = round((cur.price_per_gram - prev.price_per_gram) / prev.price_per_gram * 100, 2)
        rows.append(row)
    return {"date": d.isoformat(), "previous_date": prev_date.isoformat() if prev_date else None,
            "all_set": not missing_karats(db, d), "missing": missing_karats(db, d), "rates": rows,
            "warn_pct": get_setting(db, "rate_change_warn_pct")}


@router.post("")
def set_rates(data: RatesIn, db: Session = Depends(get_db), user: User = Depends(owner_only)):
    d = data.date or today()
    karats = get_setting(db, "karats")
    for r in data.rates:
        if r.karat not in karats:
            raise HTTPException(422, f"Unknown karat {r.karat}")
    result = save_rates(db, d, [r.model_dump() for r in data.rates], actor=user.email,
                        confirm_big_changes=data.confirm_big_changes)
    if result["needs_confirmation"]:
        db.rollback()
        return result
    db.commit()
    return result


@router.get("/history")
def history(days: int = 60, db: Session = Depends(get_db), _: User = Depends(current_user)):
    since = today() - timedelta(days=min(max(days, 1), 730))
    rows = db.query(GoldRate).filter(GoldRate.date >= since).order_by(GoldRate.date.desc(), GoldRate.karat).all()
    by_date: dict[str, dict] = {}
    for r in rows:
        d = by_date.setdefault(r.date.isoformat(), {"date": r.date.isoformat()})
        d[r.karat] = r.price_per_gram
        if r.buyback_per_gram:
            d[f"{r.karat}_buyback"] = r.buyback_per_gram
        d["set_by"] = r.set_by
    return {"karats": get_setting(db, "karats"), "rows": list(by_date.values())}
