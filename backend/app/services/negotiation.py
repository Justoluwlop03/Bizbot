"""Price negotiation inside the owner's limits.

The lowest the bot may go on an item ("best price"):
  * the product's floor price, if the owner set one ("the lowest you will ever accept"), else
  * today's price minus the maximum automatic discount (AI settings).
Reductions are only for full payment (the owner's rule). The bot concedes in steps (a ladder), never
jumps straight to the best price, and never goes below it; anything lower goes to the owner.
The floor price itself is never shown to the customer: the AI only ever sees the next price to offer.
"""
from __future__ import annotations

import math

from sqlalchemy.orm import Session

from ..models import Product
from ..pricing import get_price
from ..settings_store import get_setting

LADDER = (0.4, 0.75, 1.0)  # share of the negotiable room given away at each counter-offer


def _round_up(x: float, step: int) -> int:
    step = max(int(step or 1), 1)
    return int(math.ceil(x / step) * step)


def limits(db: Session, p: Product, full_payment: bool = True) -> tuple[int, int] | None:
    """(today's price, lowest allowed price), or None when the item can't be priced."""
    q = get_price(db, p)
    if not q.available or q.total is None:
        return None
    price = int(q.total)
    if not full_payment:
        return price, price
    rounding = int(get_setting(db, "price_rounding") or 500)
    if p.floor_price:
        lowest = int(p.floor_price)
    else:
        lowest = price * (1 - float(get_setting(db, "max_discount_pct") or 0) / 100)
    lowest = min(_round_up(lowest, rounding), price)
    return price, lowest


def ladder(price: int, lowest: int, rounding: int) -> list[int]:
    steps: list[int] = []
    for share in LADDER:
        v = max(_round_up(price - (price - lowest) * share, rounding), lowest)
        if v < price and v not in steps:
            steps.append(v)
    return steps


def evaluate(db: Session, p: Product, offer: int | None, counters_made: int, full_payment: bool = True) -> dict:
    lim = limits(db, p, full_payment)
    if lim is None:
        return {"error": f"'{p.name}' can't be priced right now; don't negotiate. Use get_product to see why."}
    price, lowest = lim
    rounding = int(get_setting(db, "price_rounding") or 500)
    steps = ladder(price, lowest, rounding)
    base = {"item": p.name, "todays_price": price}

    if not full_payment:
        return {**base, "verdict": "full_payment_needed",
                "say": "Price reductions are only for full payment. Offer this price if they pay in full: "
                       f"₦{(steps[0] if steps else price):,}."}
    if not steps:
        return {**base, "verdict": "no_room",
                "say": "This item's price can't be reduced. Explain it's already a fair price (gold rate × weight "
                       "+ workmanship), then offer value instead: a lighter or lower-karat alternative in their "
                       "budget, or ask the owner (request_owner_approval type 'discount' with their figure)."}

    nxt = steps[min(counters_made, len(steps) - 1)]
    final = nxt == steps[-1]
    if offer is not None and offer >= price:
        return {**base, "verdict": "accept", "agreed_price": price, "say": "Their offer covers today's price. Agree."}
    if offer is not None and (offer >= nxt or (final and counters_made >= len(steps) - 1 and offer >= lowest)):
        agreed = min(_round_up(offer, rounding), price)
        return {**base, "verdict": "accept", "agreed_price": agreed,
                "say": f"Accept ₦{agreed:,} warmly (full payment), confirm it, then move to the order with "
                       "agreed_unit_price."}
    if counters_made >= len(steps):
        return {**base, "verdict": "best_price_already_given", "best_price": steps[-1],
                "say": f"You already gave your best price (₦{steps[-1]:,}). Don't go lower. Hold firm kindly and "
                       "offer value instead: an alternative in their budget, or ask the owner with their figure "
                       "(request_owner_approval type 'discount', amount = their offer)."}
    return {**base, "verdict": "counter", "counter_price": nxt, "is_best_price": final,
            "counters_made_after_this": counters_made + 1,
            "say": (f"Counter with ₦{nxt:,} for full payment and make clear this is your best price." if final else
                    f"Counter with ₦{nxt:,} for full payment and give a reason (paying in full, buying today). "
                    "This is NOT your best price: do not say 'best', 'last', 'lowest' or 'final'.")}
