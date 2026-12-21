"""Dashboard numbers, reports and Telegram summaries."""
from __future__ import annotations

from collections import Counter, defaultdict
from datetime import date, datetime, time, timedelta, timezone

from sqlalchemy import func
from sqlalchemy.orm import Session

from ..db import SessionLocal
from ..models import (
    ACTIVE_LEAD_STAGES,
    OPEN_ORDER_STATUSES,
    FAQ,
    Approval,
    ApprovalStatus,
    Customer,
    Message,
    Order,
    OrderItem,
    Product,
    QuestionLog,
)
from ..pricing import naira
from ..services.rates import missing_karats, rates_for
from ..settings_store import get_setting
from ..timeutil import today
from ..config import get_settings

PAID_STATUSES = ("paid", "ready", "delivered", "completed")


def day_start(d: date) -> datetime:
    # Always compare in UTC (SQLite drops tz info; Postgres doesn't mind).
    return datetime.combine(d, time.min, tzinfo=get_settings().tz).astimezone(timezone.utc)


def dashboard(db: Session) -> dict:
    d = today()
    start = day_start(d)
    week_start = day_start(d - timedelta(days=d.weekday()))
    new_chats = (db.query(func.count(func.distinct(Message.customer_id)))
                 .join(Customer, Customer.id == Message.customer_id)
                 .filter(Message.created_at >= start, Message.direction == "in", Customer.is_test.is_(False)).scalar())
    new_customers = db.query(Customer).filter(Customer.created_at >= start, Customer.is_test.is_(False)).count()
    leads = db.query(Customer).filter(Customer.stage.in_(ACTIVE_LEAD_STAGES), Customer.is_test.is_(False)).count()
    pending = db.query(Approval).filter(Approval.status == ApprovalStatus.pending.value).count()
    open_orders = db.query(Order).filter(Order.status.in_(OPEN_ORDER_STATUSES)).count()
    revenue_week = (db.query(func.coalesce(func.sum(Order.total), 0))
                    .filter(Order.paid_at >= week_start, Order.status.in_(PAID_STATUSES)).scalar())
    rates = rates_for(db, d)
    spark = []
    for i in range(6, -1, -1):
        day = d - timedelta(days=i)
        rev = (db.query(func.coalesce(func.sum(Order.total), 0))
               .filter(Order.paid_at >= day_start(day), Order.paid_at < day_start(day + timedelta(days=1)),
                       Order.status.in_(PAID_STATUSES)).scalar())
        chats = (db.query(func.count(func.distinct(Message.customer_id)))
                 .filter(Message.created_at >= day_start(day), Message.created_at < day_start(day + timedelta(days=1)),
                         Message.direction == "in").scalar())
        spark.append({"date": day.isoformat(), "revenue": int(rev or 0), "chats": int(chats or 0)})
    recent = (db.query(Customer).filter(Customer.is_test.is_(False), Customer.last_message_at.isnot(None))
              .order_by(Customer.last_message_at.desc()).limit(6).all())
    return {
        "date": d.isoformat(),
        "rates": [{"karat": k, "price_per_gram": rates[k].price_per_gram if k in rates else None}
                  for k in get_setting(db, "karats")],
        "rates_missing": missing_karats(db, d),
        "cards": {"new_chats_today": int(new_chats or 0), "new_customers_today": new_customers, "active_leads": leads,
                  "pending_approvals": pending, "open_orders": open_orders, "revenue_week": int(revenue_week or 0)},
        "last7": spark,
        "recent_chats": [{"id": c.id, "name": c.name or c.username or f"Customer #{c.id}", "stage": c.stage,
                          "ai_paused": c.ai_paused,
                          "last_message_at": c.last_message_at.isoformat() if c.last_message_at else None}
                         for c in recent],
    }


def _bucket(dt: datetime, period: str) -> str:
    local = (dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)).astimezone(get_settings().tz)
    d = local.date()
    if period == "week":
        return (d - timedelta(days=d.weekday())).isoformat()
    if period == "month":
        return d.strftime("%Y-%m")
    return d.isoformat()


def report(db: Session, days: int = 30, period: str = "day") -> dict:
    since = day_start(today() - timedelta(days=days - 1))
    leads = db.query(Customer).filter(Customer.created_at >= since, Customer.is_test.is_(False)).all()
    lead_ids = {c.id for c in leads}
    paid_orders = (db.query(Order).filter(Order.paid_at >= since, Order.status.in_(PAID_STATUSES)).all())
    buyers = {o.customer_id for o in paid_orders}
    converted = len(lead_ids & buyers)
    revenue: dict[str, int] = defaultdict(int)
    for o in paid_orders:
        revenue[_bucket(o.paid_at, period)] += o.total
    product_sales: Counter = Counter()
    product_rev: Counter = Counter()
    cat_rev: Counter = Counter()
    order_ids = [o.id for o in paid_orders]
    if order_ids:
        for it in db.query(OrderItem).filter(OrderItem.order_id.in_(order_ids)).all():
            product_sales[it.name] += it.quantity
            product_rev[it.name] += it.unit_price * it.quantity
            cat = it.product.category if it.product else "other"
            cat_rev[cat] += it.unit_price * it.quantity
    qs = (db.query(QuestionLog.normalized, func.count(QuestionLog.id), func.max(QuestionLog.question),
                   func.max(QuestionLog.matched_faq_id))
          .filter(QuestionLog.created_at >= since).group_by(QuestionLog.normalized)
          .order_by(func.count(QuestionLog.id).desc()).limit(15).all())
    faq_ids = {f.id for f in db.query(FAQ.id).all()}
    stage_counts = dict(db.query(Customer.stage, func.count(Customer.id)).filter(Customer.is_test.is_(False))
                        .group_by(Customer.stage).all())
    return {
        "days": days, "period": period,
        "leads": len(leads), "buyers": len(buyers), "converted": converted,
        "conversion_rate": round(converted / len(leads) * 100, 1) if leads else 0.0,
        "revenue_total": sum(o.total for o in paid_orders), "orders_paid": len(paid_orders),
        "revenue": [{"period": k, "revenue": v} for k, v in sorted(revenue.items())],
        "best_products": [{"name": n, "quantity": q, "revenue": product_rev[n]} for n, q in product_sales.most_common(10)],
        "categories": [{"category": c, "revenue": r} for c, r in cat_rev.most_common()],
        "questions": [{"question": q, "count": n, "has_faq": bool(m and m in faq_ids)} for _, n, q, m in qs],
        "stages": stage_counts,
    }


def rates_text() -> str:
    db = SessionLocal()
    try:
        d = today()
        rates = rates_for(db, d)
        lines = [f"Gold rates for {d:%a %d %b}:"]
        for k in get_setting(db, "karats"):
            lines.append(f"• {k}: {naira(rates[k].price_per_gram)}/g" if k in rates else f"• {k}: NOT SET")
        return "\n".join(lines)
    finally:
        db.close()


def daily_summary_text() -> str:
    db = SessionLocal()
    try:
        d = today()
        start = day_start(d)
        new_leads = db.query(Customer).filter(Customer.created_at >= start, Customer.is_test.is_(False)).count()
        chats = (db.query(func.count(func.distinct(Message.customer_id)))
                 .filter(Message.created_at >= start, Message.direction == "in").scalar()) or 0
        orders_today = db.query(Order).filter(Order.created_at >= start).count()
        paid = db.query(Order).filter(Order.paid_at >= start, Order.status.in_(PAID_STATUSES)).all()
        pending = db.query(Approval).filter(Approval.status == ApprovalStatus.pending.value).count()
        low_stock = db.query(Product).filter(Product.archived.is_(False), Product.in_stock.is_(True),
                                             Product.stock_qty <= 1).count()
        return (f"📊 Daily summary — {d:%a %d %b}\n\n"
                f"💬 Chats: {chats}\n🆕 New leads: {new_leads}\n🛒 Orders created: {orders_today}\n"
                f"💰 Paid today: {len(paid)} ({naira(sum(o.total for o in paid))})\n"
                f"⏳ Pending approvals: {pending}\n📦 Items with 1 or fewer left: {low_stock}")
    finally:
        db.close()
