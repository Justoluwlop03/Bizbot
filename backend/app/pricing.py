"""Pricing engine — the single source of truth used by the website preview, the bot and orders."""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import date
from decimal import ROUND_HALF_UP, Decimal

from sqlalchemy.orm import Session

from .models import GoldRate, PricingMode, Product
from .settings_store import get_setting
from .timeutil import today


@dataclass
class PriceQuote:
    product_id: int | None
    mode: str
    available: bool
    total: int | None = None
    regular_price: int | None = None
    sale_active: bool = False
    sale_price: int | None = None
    sale_ends: str | None = None
    weight_g: float | None = None
    karat: str | None = None
    rate_per_gram: int | None = None
    gold_value: int | None = None
    workmanship: int | None = None
    rounding: int = 500
    reason: str | None = None  # rate_missing | price_on_request | missing_weight | missing_fixed_price
    explanation: str = ""
    currency: str = "NGN"
    extra: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        return asdict(self)


def round_to(amount: Decimal | int | float, step: int) -> int:
    if step <= 1:
        return int(Decimal(str(amount)).quantize(Decimal(1), rounding=ROUND_HALF_UP))
    q = (Decimal(str(amount)) / Decimal(step)).quantize(Decimal(1), rounding=ROUND_HALF_UP)
    return int(q * step)


def naira(n: int | None) -> str:
    return "—" if n is None else f"₦{n:,.0f}"


def get_rate(db: Session, karat: str, on_date: date) -> GoldRate | None:
    return db.query(GoldRate).filter(GoldRate.date == on_date, GoldRate.karat == karat).one_or_none()


def sale_is_active(p: Product, on_date: date) -> bool:
    if not p.sale_price:
        return False
    if p.sale_start and on_date < p.sale_start:
        return False
    if p.sale_end and on_date > p.sale_end:
        return False
    return True


def get_price(db: Session, product: Product | int, on_date: date | None = None) -> PriceQuote:
    """Return today's selling price and a customer-safe breakdown.

    Never includes the floor price. ``product`` may be an id or an unsaved Product
    (used by the live preview on the product form).
    """
    if isinstance(product, int):
        p = db.get(Product, product)
        if p is None:
            raise ValueError(f"Product {product} not found")
    else:
        p = product
    on_date = on_date or today()
    step = int(get_setting(db, "price_rounding") or 1)
    mode = p.pricing_mode
    q = PriceQuote(product_id=p.id, mode=mode, available=False, karat=p.karat, weight_g=p.weight_g, rounding=step)

    if mode == PricingMode.on_request.value:
        q.reason = "price_on_request"
        q.explanation = "Price on request — the owner will confirm the price."
        return q

    if mode == PricingMode.calculated.value:
        if not p.weight_g or p.weight_g <= 0:
            q.reason = "missing_weight"
            q.explanation = "Weight not set for this item."
            return q
        rate = get_rate(db, p.karat, on_date)
        if rate is None:
            q.reason = "rate_missing"
            q.explanation = f"Today's {p.karat} gold rate has not been set yet."
            return q
        weight = Decimal(str(p.weight_g))
        gold_value = weight * Decimal(rate.price_per_gram)
        workmanship = int(p.workmanship_fee or 0)
        regular = round_to(gold_value + workmanship, step)
        q.rate_per_gram = rate.price_per_gram
        q.gold_value = round_to(gold_value, 1)
        q.workmanship = workmanship
        q.regular_price = regular
        q.explanation = (
            f"{p.weight_g:g}g × {naira(rate.price_per_gram)}/g ({p.karat} rate today) = {naira(q.gold_value)}"
            f" + workmanship {naira(workmanship)} = {naira(regular)}"
            + (f" (rounded to the nearest ₦{step:,})" if step > 1 else "")
        )
    elif mode == PricingMode.fixed.value:
        if not p.fixed_price:
            q.reason = "missing_fixed_price"
            q.explanation = "Fixed price not set."
            return q
        q.regular_price = round_to(p.fixed_price, step)
        q.explanation = f"Fixed price tag: {naira(q.regular_price)}"
    else:
        raise ValueError(f"Unknown pricing mode {mode!r}")

    q.available = True
    q.total = q.regular_price
    if sale_is_active(p, on_date):
        sale = round_to(p.sale_price, step)
        if sale < (q.regular_price or 0):
            q.sale_active = True
            q.sale_price = sale
            q.total = sale
            q.sale_ends = p.sale_end.isoformat() if p.sale_end else None
            q.explanation += f". On sale now: {naira(sale)} (was {naira(q.regular_price)})" + (
                f", sale ends {p.sale_end:%d %b}" if p.sale_end else ""
            )
    return q
