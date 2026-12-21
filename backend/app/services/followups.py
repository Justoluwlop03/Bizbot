"""Follow-ups: nudges, thank-yous, birthdays/anniversaries, back-in-stock and sale alerts."""
from __future__ import annotations

import logging
from datetime import date, datetime, timedelta

from sqlalchemy.orm import Session

from ..models import Customer, CustomerInterest, FollowUp, Order, Product, Stage
from ..pricing import get_price, naira, sale_is_active
from ..settings_store import business_name, get_setting
from ..timeutil import as_utc, now_utc, today
from . import messaging

log = logging.getLogger(__name__)

NUDGE_STAGES = (Stage.interested.value, Stage.negotiating.value)


def schedule(db: Session, customer: Customer, send_at: datetime, reason: str, message: str,
             order_id: int | None = None) -> FollowUp | None:
    if customer.opted_out:
        return None
    f = FollowUp(customer_id=customer.id, send_at=send_at, reason=reason, message=message, order_id=order_id)
    db.add(f)
    return f


def _first_name(c: Customer) -> str:
    return (c.name or "").split(" ")[0] or "there"


def _last_interest(db: Session, c: Customer) -> Product | None:
    i = (db.query(CustomerInterest).filter(CustomerInterest.customer_id == c.id)
         .order_by(CustomerInterest.created_at.desc()).first())
    return db.get(Product, i.product_id) if i else None


def nudge_text(db: Session, c: Customer, n: int) -> str:
    p = _last_interest(db, c)
    item = f" the {p.name}" if p and p.in_stock and not p.archived else " the pieces we talked about"
    if n == 1:
        return f"Hi {_first_name(c)} 👋 Just checking in — are you still interested in{item}? I'm happy to answer any questions."
    return f"Hi {_first_name(c)}, last reminder from me 😊 If you'd still like{item}, just reply here and I'll sort it out for you."


def thank_you_text(db: Session, c: Customer) -> str:
    biz = business_name(db)
    return (f"Hi {_first_name(c)}! Thank you for shopping with {biz} 💛 We hope you're enjoying your piece. "
            "If you have a moment, we'd really appreciate a short review — and we're always here if you need anything.")


def pending(db: Session, customer_id: int, reasons: tuple[str, ...]) -> list[FollowUp]:
    return (db.query(FollowUp).filter(FollowUp.customer_id == customer_id, FollowUp.sent.is_(False),
                                      FollowUp.cancelled.is_(False), FollowUp.reason.in_(reasons)).all())


def on_customer_message(db: Session, c: Customer) -> None:
    for f in pending(db, c.id, ("nudge_1", "nudge_2")):
        f.cancelled = True


def after_ai_reply(db: Session, c: Customer) -> None:
    """Interested customer: schedule the first nudge (cancelled automatically if they reply)."""
    if c.opted_out or c.is_test or c.stage not in NUDGE_STAGES:
        return
    if int(get_setting(db, "max_followups") or 0) < 1:
        return
    for f in pending(db, c.id, ("nudge_1", "nudge_2")):
        f.cancelled = True
    days = (get_setting(db, "followup_nudge_days") or [1, 3])[0]
    schedule(db, c, now_utc() + timedelta(days=float(days)), "nudge_1", nudge_text(db, c, 1))


def reschedule_thank_you(db: Session, order: Order) -> None:
    days = int(get_setting(db, "thank_you_days") or 2)
    items = pending(db, order.customer_id, ("thank_you",))
    send_at = now_utc() + timedelta(days=days)
    if items:
        for f in items:
            f.send_at = send_at
    else:
        schedule(db, order.customer, send_at, "thank_you", thank_you_text(db, order.customer), order_id=order.id)


def run_due(db: Session) -> int:
    """Send every follow-up that is due. Returns the number sent."""
    now = now_utc()
    due = (db.query(FollowUp).filter(FollowUp.sent.is_(False), FollowUp.cancelled.is_(False), FollowUp.send_at <= now)
           .order_by(FollowUp.send_at).limit(100).all())
    sent = 0
    max_nudges = int(get_setting(db, "max_followups") or 0)
    nudge_days = get_setting(db, "followup_nudge_days") or [1, 3]
    for f in due:
        c = f.customer
        if c.opted_out or c.is_test:
            f.cancelled = True
            continue
        if f.reason.startswith("nudge"):
            replied = c.last_customer_message_at and as_utc(c.last_customer_message_at) > as_utc(f.created_at)
            if replied or c.stage not in NUDGE_STAGES or c.ai_paused:
                f.cancelled = True
                continue
        messaging.send_text(db, c, f.message, sender="ai")
        f.sent = True
        f.sent_at = now
        sent += 1
        if f.reason == "nudge_1" and max_nudges >= 2 and len(nudge_days) > 1:
            schedule(db, c, now + timedelta(days=float(nudge_days[1])), "nudge_2", nudge_text(db, c, 2))
        db.commit()
    db.commit()
    return sent


def _next_occurrence(d: date, ref: date) -> date:
    try:
        nxt = d.replace(year=ref.year)
    except ValueError:  # 29 Feb
        nxt = date(ref.year, 3, 1)
    if nxt < ref:
        try:
            nxt = d.replace(year=ref.year + 1)
        except ValueError:
            nxt = date(ref.year + 1, 3, 1)
    return nxt


def gift_suggestion(db: Session) -> Product | None:
    candidates = (db.query(Product).filter(Product.archived.is_(False), Product.in_stock.is_(True)).all())
    tagged = [p for p in candidates if {"gift", "birthday", "anniversary"} & set(p.tags or [])]
    for p in tagged or candidates:
        if get_price(db, p).available:
            return p
    return None


def birthdays_job(db: Session) -> int:
    days_before = int(get_setting(db, "birthday_days_before") or 7)
    target = today() + timedelta(days=days_before)
    count = 0
    for c in db.query(Customer).filter(Customer.opted_out.is_(False), Customer.is_test.is_(False)).all():
        for kind, d in (("birthday", c.birthday), ("anniversary", c.anniversary)):
            if not d or _next_occurrence(d, today()) != target:
                continue
            already = (db.query(FollowUp).filter(FollowUp.customer_id == c.id, FollowUp.reason == kind,
                                                 FollowUp.created_at >= now_utc() - timedelta(days=300)).count())
            if already:
                continue
            p = gift_suggestion(db)
            idea = ""
            if p:
                q = get_price(db, p)
                idea = f" How about our {p.name} ({naira(q.total)})? It makes a lovely gift."
            label = "birthday" if kind == "birthday" else "anniversary"
            schedule(db, c, now_utc(), kind,
                     f"Hi {_first_name(c)}! 🎉 Your {label} is coming up next week.{idea} Reply here and I'll help you pick something special.")
            count += 1
    db.commit()
    return count


def on_product_changed(db: Session, p: Product, was_in_stock: bool, old_sale: int | None) -> None:
    """Notify customers who asked about a product when it is back in stock or goes on sale."""
    reason = None
    if not was_in_stock and p.in_stock and not p.archived:
        reason = "back_in_stock"
    elif p.sale_price and p.sale_price != old_sale and sale_is_active(p, today()) and p.in_stock:
        reason = "on_sale"
    if reason is None:
        return
    q = get_price(db, p)
    price = f" for {naira(q.total)}" if q.available else ""
    interests = db.query(CustomerInterest).filter(CustomerInterest.product_id == p.id).all()
    for i in interests:
        c = db.get(Customer, i.customer_id)
        if c is None or c.opted_out or c.is_test:
            continue
        recent = (db.query(FollowUp).filter(FollowUp.customer_id == c.id, FollowUp.reason == reason,
                                            FollowUp.created_at >= now_utc() - timedelta(days=7)).count())
        if recent:
            continue
        msg = (f"Good news {_first_name(c)}! The {p.name} you asked about is back in stock{price}. Want me to reserve it?"
               if reason == "back_in_stock" else
               f"Hi {_first_name(c)}! The {p.name} you liked is now on sale{price} 🎉 Shall I reserve one for you?")
        schedule(db, c, now_utc(), reason, msg)
