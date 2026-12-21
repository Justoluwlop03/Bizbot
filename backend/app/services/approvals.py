"""Owner approvals. The same approval can be decided on the website or with Telegram inline buttons."""
from __future__ import annotations

import logging

from sqlalchemy.orm import Session

from ..audit import audit
from ..models import Approval, ApprovalStatus, ApprovalType, Customer, Order, OrderStatus, Stage
from ..notifier import get_notifier, notify_owner
from ..pricing import naira
from ..settings_store import set_setting
from ..timeutil import now_utc
from . import messaging
from .customers import display_name

log = logging.getLogger(__name__)

TYPE_LABELS = {
    ApprovalType.discount.value: "Discount above limit",
    ApprovalType.custom_quote.value: "Custom quote",
    ApprovalType.bank_details.value: "Send bank details",
    ApprovalType.large_order.value: "Large order",
    ApprovalType.price_on_request.value: "Price on request",
}


class ApprovalError(Exception):
    pass


def approval_text(a: Approval) -> str:
    lines = [f"🔔 Approval #{a.id}: {TYPE_LABELS.get(a.type, a.type)}", f"Customer: {display_name(a.customer)}"]
    if a.order:
        lines.append(f"Order #{a.order.id}: {naira(a.order.total)} ({len(a.order.items)} item(s))")
    if a.amount:
        lines.append(f"Amount: {naira(a.amount)}")
    if a.details:
        lines.append(f"Details: {a.details}")
    return "\n".join(lines)


def approval_buttons(a: Approval):
    return [[("✅ Approve", f"appr:{a.id}:approve"), ("❌ Decline", f"appr:{a.id}:decline")],
            [("💬 Reply myself", f"appr:{a.id}:reply")]]


def create(db: Session, customer: Customer, type_: str, details: str, order_id: int | None = None,
           amount: int | None = None) -> Approval:
    existing = (db.query(Approval).filter(Approval.customer_id == customer.id, Approval.type == type_,
                                          Approval.order_id == order_id,
                                          Approval.status == ApprovalStatus.pending.value).first())
    if existing:
        existing.details = details or existing.details
        if amount:
            existing.amount = amount
        return existing
    a = Approval(type=type_, customer_id=customer.id, order_id=order_id, details=details, amount=amount)
    db.add(a)
    db.flush()
    db.refresh(a)
    if not customer.is_test:
        a.telegram_message_id = notify_owner(approval_text(a), approval_buttons(a))
    return a


def _sync_telegram(a: Approval, outcome: str) -> None:
    from ..config import get_settings

    chat = get_settings().owner_telegram_chat_id
    if chat and a.telegram_message_id:
        get_notifier().edit_text(chat, a.telegram_message_id, f"{approval_text(a)}\n\n{outcome}")


def decide(db: Session, approval_id: int, approve: bool, actor: str, amount: int | None = None) -> Approval:
    a = db.get(Approval, approval_id)
    if a is None:
        raise ApprovalError("Approval not found")
    if a.status != ApprovalStatus.pending.value:
        raise ApprovalError(f"Already {a.status} by {a.decided_by}")
    old_amount = a.amount
    if amount is not None:
        if amount < 0:
            raise ApprovalError("Amount cannot be negative")
        a.amount = amount
    c = a.customer
    if approve:
        _apply_approval(db, a, c)
        a.status = ApprovalStatus.approved.value
    else:
        _apply_decline(db, a, c)
        a.status = ApprovalStatus.declined.value
    a.decided_by = actor
    a.decided_at = now_utc()
    audit(db, actor, f"approval_{a.status}", "approval", a.id, {"amount": old_amount},
          {"type": a.type, "amount": a.amount, "status": a.status})
    _sync_telegram(a, f"{'✅ Approved' if approve else '❌ Declined'} by {actor}"
                      + (f" — amount {naira(a.amount)}" if a.amount else ""))
    return a


def _send_bank_details(db: Session, a: Approval, c: Customer) -> None:
    from ..routers.settings import bank_details_text

    bank = bank_details_text(db)
    if not bank:
        raise ApprovalError("Bank details are not set. Add them in Settings → Bank details first.")
    order = a.order
    total = f" of {naira(order.total)}" if order else ""
    ref = f" Please use 'Order {order.id}' as the payment reference." if order else ""
    messaging.send_text(db, c, f"Here are our payment details for your order{total}:\n\n{bank}\n\n"
                               f"Once you've paid, send a screenshot of the receipt here.{ref}", sender="system")
    if order:
        order.bank_details_sent = True
        if order.status == OrderStatus.pending.value:
            order.status = OrderStatus.awaiting_payment.value


def _apply_approval(db: Session, a: Approval, c: Customer) -> None:
    t = a.type
    if t in (ApprovalType.bank_details.value, ApprovalType.large_order.value):
        _send_bank_details(db, a, c)
    elif t == ApprovalType.discount.value:
        if not a.amount:
            raise ApprovalError("Enter the approved discount amount (₦) before approving")
        if a.order:
            o = a.order
            if a.amount >= o.subtotal:
                raise ApprovalError("Discount cannot be more than the order subtotal")
            o.discount = a.amount
            o.total = o.subtotal - o.discount + o.delivery_fee
            messaging.send_text(db, c, f"Good news! 🎉 We've approved a discount of {naira(a.amount)} on your order. "
                                       f"Your new total is {naira(o.total)}.", sender="system")
            if not o.bank_details_sent:
                _send_bank_details(db, a, c)
        else:
            messaging.send_text(db, c, f"Good news! 🎉 We've approved a special discount of {naira(a.amount)} for you. "
                                       "Shall I go ahead and place the order?", sender="system")
            c.notes = list(c.notes or []) + [{"text": f"Owner approved discount of {naira(a.amount)} (approval #{a.id})",
                                              "at": now_utc().isoformat(), "by": "system"}]
    elif t in (ApprovalType.custom_quote.value, ApprovalType.price_on_request.value):
        if not a.amount:
            raise ApprovalError("Enter the quoted price (₦) before approving")
        messaging.send_text(db, c, f"Thanks for your patience! The price for your request is {naira(a.amount)}. "
                                   "Would you like to go ahead?", sender="system")
        c.notes = list(c.notes or []) + [{"text": f"Owner quoted {naira(a.amount)} for: {a.details} (approval #{a.id})",
                                          "at": now_utc().isoformat(), "by": "system"}]
        c.stage = Stage.negotiating.value


def _apply_decline(db: Session, a: Approval, c: Customer) -> None:
    t = a.type
    if t == ApprovalType.discount.value:
        text = "I checked with the team — we can't go lower on this one, but it's still great value. Would you like to proceed at the current price?"
    elif t in (ApprovalType.custom_quote.value, ApprovalType.price_on_request.value):
        text = "Thanks for your patience. Unfortunately we can't take on that request right now. Can I show you something similar from our collection?"
    else:
        text = "Thanks for your patience! A member of our team will message you shortly to finalise your order."
        if a.order and a.order.status == OrderStatus.pending.value:
            a.order.status = OrderStatus.cancelled.value
    messaging.send_text(db, c, text, sender="system")


def reply_myself(db: Session, approval_id: int, actor: str) -> Approval:
    a = db.get(Approval, approval_id)
    if a is None:
        raise ApprovalError("Approval not found")
    a.customer.ai_paused = True
    set_setting(db, "owner_reply_target", a.customer_id)
    audit(db, actor, "takeover", "customer", a.customer_id, {"ai_paused": False}, {"ai_paused": True})
    _sync_telegram(a, f"💬 {actor} is replying personally (AI paused for this customer)")
    return a


def pending_for_order(db: Session, order: Order) -> list[Approval]:
    return db.query(Approval).filter(Approval.order_id == order.id, Approval.status == ApprovalStatus.pending.value).all()
