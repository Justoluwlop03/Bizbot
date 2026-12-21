"""Conversations, customers, approvals, orders, follow-ups, reports, audit and error logs, test chat."""
from datetime import date, timedelta

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from ..audit import audit
from ..db import get_db
from ..deps import current_user, owner_only
from ..models import (
    Approval,
    ApprovalStatus,
    AuditLog,
    Customer,
    ErrorLog,
    FollowUp,
    Message,
    Order,
    OrderStatus,
    Stage,
    User,
)
from ..services import approvals, messaging, orders, reports
from ..services.conversation import Incoming, handle_incoming
from ..services.customers import display_name
from ..settings_store import get_setting, set_setting
from ..timeutil import now_utc

router = APIRouter(prefix="/api", tags=["operations"])


def iso(dt):
    return dt.isoformat() if dt else None


def customer_out(c: Customer, full: bool = False) -> dict:
    d = {"id": c.id, "telegram_id": c.telegram_id, "name": c.name, "username": c.username, "phone": c.phone,
         "stage": c.stage, "budget": c.budget, "preferred_karat": c.preferred_karat, "birthday": iso(c.birthday),
         "anniversary": iso(c.anniversary), "ai_paused": c.ai_paused, "opted_out": c.opted_out,
         "is_test": c.is_test, "last_message_at": iso(c.last_message_at), "created_at": iso(c.created_at),
         "display_name": display_name(c), "business": bool(c.business_connection_id)}
    if full:
        d["notes"] = c.notes or []
    return d


def message_out(m: Message) -> dict:
    return {"id": m.id, "direction": m.direction, "sender": m.sender, "text": m.text, "photo_urls": m.photo_urls or [],
            "audio_url": m.audio_url, "created_at": iso(m.created_at)}


def order_out(o: Order) -> dict:
    return {"id": o.id, "customer_id": o.customer_id, "customer": display_name(o.customer), "status": o.status,
            "subtotal": o.subtotal, "discount": o.discount, "delivery_fee": o.delivery_fee, "total": o.total,
            "full_payment": o.full_payment, "delivery_method": o.delivery_method, "address": o.address,
            "notes": o.notes, "bank_details_sent": o.bank_details_sent, "paid_at": iso(o.paid_at),
            "delivered_at": iso(o.delivered_at), "created_at": iso(o.created_at),
            "items": [{"id": i.id, "product_id": i.product_id, "name": i.name, "quantity": i.quantity,
                       "unit_price": i.unit_price, "breakdown": i.breakdown} for i in o.items]}


def approval_out(a: Approval) -> dict:
    return {"id": a.id, "type": a.type, "type_label": approvals.TYPE_LABELS.get(a.type, a.type),
            "customer_id": a.customer_id, "customer": display_name(a.customer), "is_test": a.customer.is_test,
            "order_id": a.order_id, "order_total": a.order.total if a.order else None, "details": a.details,
            "amount": a.amount, "status": a.status, "decided_by": a.decided_by, "decided_at": iso(a.decided_at),
            "created_at": iso(a.created_at)}


def followup_out(f: FollowUp) -> dict:
    return {"id": f.id, "customer_id": f.customer_id, "customer": display_name(f.customer), "send_at": iso(f.send_at),
            "reason": f.reason, "message": f.message, "sent": f.sent, "cancelled": f.cancelled,
            "sent_at": iso(f.sent_at)}


# ---- dashboard & reports ------------------------------------------------------------

@router.get("/dashboard")
def dashboard(db: Session = Depends(get_db), _: User = Depends(current_user)):
    return reports.dashboard(db)


@router.get("/reports")
def get_reports(days: int = Query(30, ge=1, le=730), period: str = Query("day", pattern="^(day|week|month)$"),
                db: Session = Depends(get_db), _: User = Depends(current_user)):
    return reports.report(db, days, period)


# ---- conversations ------------------------------------------------------------------

@router.get("/conversations")
def inbox(q: str = "", stage: str = "", paused: bool | None = None, include_test: bool = False,
          db: Session = Depends(get_db), _: User = Depends(current_user)):
    query = db.query(Customer)
    if not include_test:
        query = query.filter(Customer.is_test.is_(False))
    if stage:
        query = query.filter(Customer.stage == stage)
    if paused is not None:
        query = query.filter(Customer.ai_paused.is_(paused))
    if q:
        like = f"%{q}%"
        ids = db.query(Message.customer_id).filter(Message.text.ilike(like)).distinct()
        query = query.filter(or_(Customer.name.ilike(like), Customer.username.ilike(like), Customer.phone.ilike(like),
                                 Customer.id.in_(ids)))
    customers = query.order_by(Customer.last_message_at.desc().nullslast()).limit(200).all()
    last_ids = dict(db.query(Message.customer_id, func.max(Message.id))
                    .filter(Message.customer_id.in_([c.id for c in customers])).group_by(Message.customer_id).all())
    last = {m.customer_id: m for m in db.query(Message).filter(Message.id.in_(list(last_ids.values()))).all()}
    out = []
    for c in customers:
        d = customer_out(c)
        m = last.get(c.id)
        d["last_message"] = {"text": m.text[:140], "sender": m.sender} if m else None
        out.append(d)
    return {"items": out, "stages": [s.value for s in Stage]}


@router.get("/conversations/{cid}")
def conversation(cid: int, after_id: int = 0, db: Session = Depends(get_db), _: User = Depends(current_user)):
    c = db.get(Customer, cid)
    if c is None:
        raise HTTPException(404, "Customer not found")
    msgs = (db.query(Message).filter(Message.customer_id == cid, Message.id > after_id).order_by(Message.id)
            .limit(500).all())
    return {"customer": customer_out(c, full=True), "messages": [message_out(m) for m in msgs],
            "orders": [order_out(o) for o in db.query(Order).filter(Order.customer_id == cid).order_by(Order.id.desc())],
            "followups": [followup_out(f) for f in db.query(FollowUp).filter(FollowUp.customer_id == cid)
                          .order_by(FollowUp.send_at.desc()).limit(30)]}


class SendIn(BaseModel):
    text: str = Field(min_length=1, max_length=4000)


@router.post("/conversations/{cid}/messages")
def send_message(cid: int, data: SendIn, db: Session = Depends(get_db), user: User = Depends(current_user)):
    c = db.get(Customer, cid)
    if c is None:
        raise HTTPException(404, "Customer not found")
    if c.opted_out:
        raise HTTPException(409, "This customer opted out of messages")
    if not c.ai_paused:
        c.ai_paused = True
        audit(db, user.email, "takeover", "customer", c.id, {"ai_paused": False}, {"ai_paused": True})
    m = messaging.send_text(db, c, data.text, sender="human")
    db.commit()
    return message_out(m)


@router.post("/conversations/{cid}/takeover")
def takeover(cid: int, paused: bool = Query(True), db: Session = Depends(get_db), user: User = Depends(current_user)):
    c = db.get(Customer, cid)
    if c is None:
        raise HTTPException(404, "Customer not found")
    audit(db, user.email, "takeover" if paused else "handback", "customer", c.id, {"ai_paused": c.ai_paused},
          {"ai_paused": paused})
    c.ai_paused = paused
    if not paused and get_setting(db, "owner_reply_target") == c.id:
        set_setting(db, "owner_reply_target", None)
    db.commit()
    return customer_out(c, full=True)


class CustomerPatch(BaseModel):
    name: str | None = None
    phone: str | None = None
    stage: Stage | None = None
    budget: int | None = Field(default=None, ge=0)
    preferred_karat: str | None = None
    birthday: date | None = None
    anniversary: date | None = None
    notes: list[dict] | None = None
    opted_out: bool | None = None


@router.patch("/customers/{cid}")
def update_customer(cid: int, data: CustomerPatch, db: Session = Depends(get_db), user: User = Depends(current_user)):
    c = db.get(Customer, cid)
    if c is None:
        raise HTTPException(404, "Customer not found")
    old = customer_out(c, full=True)
    for k, v in data.model_dump(exclude_unset=True).items():
        if k == "stage" and v is not None:
            v = v.value
        if k == "notes":
            v = [{"text": str(n.get("text", ""))[:500], "at": n.get("at") or now_utc().isoformat(),
                  "by": n.get("by") or user.email} for n in (v or []) if str(n.get("text", "")).strip()]
        setattr(c, k, v)
    new = customer_out(c, full=True)
    changed = {k: new[k] for k in new if old.get(k) != new.get(k)}
    if changed:
        audit(db, user.email, "customer_update", "customer", c.id, {k: old.get(k) for k in changed}, changed)
    db.commit()
    return new


# ---- approvals ----------------------------------------------------------------------

@router.get("/approvals")
def list_approvals(status: str = "pending", db: Session = Depends(get_db), _: User = Depends(owner_only)):
    q = db.query(Approval)
    if status != "all":
        q = q.filter(Approval.status == status)
    return [approval_out(a) for a in q.order_by(Approval.created_at.desc()).limit(200)]


class DecideIn(BaseModel):
    decision: str = Field(pattern="^(approve|decline)$")
    amount: int | None = Field(default=None, ge=0)


@router.post("/approvals/{aid}/decide")
def decide(aid: int, data: DecideIn, db: Session = Depends(get_db), user: User = Depends(owner_only)):
    try:
        a = approvals.decide(db, aid, data.decision == "approve", user.email, data.amount)
    except approvals.ApprovalError as e:
        db.rollback()
        raise HTTPException(409, str(e)) from e
    db.commit()
    return approval_out(a)


@router.patch("/approvals/{aid}")
def edit_amount(aid: int, data: DecideIn, db: Session = Depends(get_db), user: User = Depends(owner_only)):
    a = db.get(Approval, aid)
    if a is None or a.status != ApprovalStatus.pending.value:
        raise HTTPException(409, "Approval is not pending")
    audit(db, user.email, "approval_amount_edit", "approval", a.id, {"amount": a.amount}, {"amount": data.amount})
    a.amount = data.amount
    db.commit()
    return approval_out(a)


# ---- orders -------------------------------------------------------------------------

@router.get("/orders")
def list_orders(status: str = "", db: Session = Depends(get_db), _: User = Depends(current_user)):
    q = db.query(Order)
    if status == "open":
        q = q.filter(Order.status.notin_([OrderStatus.completed.value, OrderStatus.cancelled.value]))
    elif status:
        q = q.filter(Order.status == status)
    return {"items": [order_out(o) for o in q.order_by(Order.created_at.desc()).limit(300)],
            "statuses": [s.value for s in OrderStatus]}


@router.get("/orders/{oid}")
def get_order(oid: int, db: Session = Depends(get_db), _: User = Depends(current_user)):
    o = db.get(Order, oid)
    if o is None:
        raise HTTPException(404, "Order not found")
    return order_out(o)


class StatusIn(BaseModel):
    status: OrderStatus


@router.post("/orders/{oid}/status")
def order_status(oid: int, data: StatusIn, db: Session = Depends(get_db), user: User = Depends(current_user)):
    o = db.get(Order, oid)
    if o is None:
        raise HTTPException(404, "Order not found")
    try:
        orders.set_status(db, o, data.status.value, user.email)
    except orders.OrderError as e:
        db.rollback()
        raise HTTPException(409, str(e)) from e
    db.commit()
    return order_out(o)


@router.post("/orders/{oid}/mark-paid")
def mark_paid(oid: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    o = db.get(Order, oid)
    if o is None:
        raise HTTPException(404, "Order not found")
    try:
        orders.mark_paid(db, o, user.email)
    except orders.OrderError as e:
        db.rollback()
        raise HTTPException(409, str(e)) from e
    db.commit()
    return order_out(o)


# ---- follow-ups ---------------------------------------------------------------------

@router.get("/followups")
def list_followups(show: str = "upcoming", db: Session = Depends(get_db), _: User = Depends(current_user)):
    q = db.query(FollowUp).join(Customer).filter(Customer.is_test.is_(False))
    if show == "upcoming":
        q = q.filter(FollowUp.sent.is_(False), FollowUp.cancelled.is_(False)).order_by(FollowUp.send_at)
    else:
        q = q.filter(or_(FollowUp.sent.is_(True), FollowUp.cancelled.is_(True))).order_by(FollowUp.send_at.desc())
    return [followup_out(f) for f in q.limit(300)]


@router.post("/followups/{fid}/cancel")
def cancel_followup(fid: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    f = db.get(FollowUp, fid)
    if f is None or f.sent:
        raise HTTPException(409, "Follow-up not found or already sent")
    f.cancelled = True
    audit(db, user.email, "followup_cancel", "followup", f.id, None, {"reason": f.reason})
    db.commit()
    return followup_out(f)


# ---- logs ---------------------------------------------------------------------------

@router.get("/audit")
def audit_log(limit: int = Query(200, le=1000), entity: str = "", db: Session = Depends(get_db),
              _: User = Depends(owner_only)):
    q = db.query(AuditLog)
    if entity:
        q = q.filter(AuditLog.entity == entity)
    return [{"id": a.id, "actor": a.actor, "action": a.action, "entity": a.entity, "entity_id": a.entity_id,
             "old": a.old_value, "new": a.new_value, "created_at": iso(a.created_at)}
            for a in q.order_by(AuditLog.id.desc()).limit(limit)]


@router.get("/errors")
def errors(db: Session = Depends(get_db), _: User = Depends(owner_only)):
    return [{"id": e.id, "level": e.level, "logger": e.logger, "message": e.message, "traceback": e.traceback,
             "created_at": iso(e.created_at)} for e in db.query(ErrorLog).order_by(ErrorLog.id.desc()).limit(200)]


@router.delete("/errors")
def clear_errors(db: Session = Depends(get_db), user: User = Depends(owner_only)):
    n = db.query(ErrorLog).delete()
    audit(db, user.email, "errors_clear", "error_log", None, None, {"deleted": n})
    db.commit()
    return {"deleted": n}


# ---- website test chat --------------------------------------------------------------

def _test_customer_tg(user: User) -> int:
    return -1_000_000 - user.id


class TestChatIn(BaseModel):
    text: str = Field(min_length=1, max_length=2000)


@router.get("/test-chat")
def test_chat_history(db: Session = Depends(get_db), user: User = Depends(current_user)):
    c = db.query(Customer).filter(Customer.telegram_id == _test_customer_tg(user)).one_or_none()
    if c is None:
        return {"customer": None, "messages": []}
    msgs = db.query(Message).filter(Message.customer_id == c.id).order_by(Message.id).limit(300).all()
    return {"customer": customer_out(c, full=True), "messages": [message_out(m) for m in msgs]}


@router.post("/test-chat")
def test_chat(data: TestChatIn, db: Session = Depends(get_db), user: User = Depends(current_user)):
    """Chat with the bot using live data. Nothing is sent to Telegram or to real customers."""
    tg = _test_customer_tg(user)
    last = db.query(func.max(Message.id)).join(Customer).filter(Customer.telegram_id == tg).scalar() or 0
    handle_incoming(Incoming(telegram_id=tg, text=data.text, name=f"{user.name} (test)", is_test=True))
    db.expire_all()
    c = db.query(Customer).filter(Customer.telegram_id == tg).one()
    msgs = db.query(Message).filter(Message.customer_id == c.id, Message.id > last).order_by(Message.id).all()
    return {"customer": customer_out(c, full=True), "messages": [message_out(m) for m in msgs]}


@router.delete("/test-chat")
def reset_test_chat(db: Session = Depends(get_db), user: User = Depends(current_user)):
    c = db.query(Customer).filter(Customer.telegram_id == _test_customer_tg(user)).one_or_none()
    if c:
        db.query(Approval).filter(Approval.customer_id == c.id).delete()
        db.query(FollowUp).filter(FollowUp.customer_id == c.id).delete()
        for o in db.query(Order).filter(Order.customer_id == c.id).all():
            db.delete(o)
        db.delete(c)
        db.commit()
    return {"ok": True}
