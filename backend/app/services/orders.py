"""Order creation (validated server-side), status changes and payments."""
from __future__ import annotations

from datetime import timedelta

from sqlalchemy.orm import Session

from ..audit import audit
from ..models import ApprovalType, Customer, Order, OrderItem, OrderStatus, Product, Stage
from ..pricing import get_price, naira, round_to
from ..settings_store import get_setting
from ..timeutil import now_utc
from . import approvals, followups, messaging


class OrderError(Exception):
    """Message is safe to show to the AI (never contains private data such as floor prices)."""


def create_order(db: Session, customer: Customer, items: list[dict], delivery_method: str, address: str | None,
                 delivery_area: str | None = None, discount_pct: float = 0.0, full_payment: bool = True,
                 notes: str | None = None) -> Order:
    if not items:
        raise OrderError("An order needs at least one item.")
    if delivery_method not in ("delivery", "pickup"):
        raise OrderError("delivery_method must be 'delivery' or 'pickup'.")
    if delivery_method == "pickup" and not get_setting(db, "pickup_available"):
        raise OrderError("Pickup is not available; delivery only.")
    if delivery_method == "delivery" and not (address and address.strip()):
        raise OrderError("A delivery address is required. Ask the customer for it.")
    max_disc = float(get_setting(db, "max_discount_pct") or 0)
    if discount_pct < 0:
        raise OrderError("Discount cannot be negative.")
    if discount_pct > 0 and not full_payment:
        raise OrderError("Automatic discounts are only for full payment. Use request_owner_approval for anything else.")
    if discount_pct > max_disc + 1e-9:
        raise OrderError(f"The most you can offer is {max_disc:g}%. For more, call request_owner_approval with type 'discount'.")

    order_items: list[OrderItem] = []
    subtotal = 0
    negotiated = 0  # discount from prices agreed with evaluate_offer
    for it in items:
        p = db.get(Product, int(it["product_id"]))
        qty = int(it.get("quantity", 1))
        if p is None or p.archived:
            raise OrderError(f"Product {it['product_id']} does not exist.")
        if qty < 1:
            raise OrderError("Quantity must be at least 1.")
        if not p.in_stock or p.stock_qty < qty:
            raise OrderError(f"'{p.name}' is not available in that quantity (sold out or low stock).")
        q = get_price(db, p)
        if not q.available:
            if q.reason == "price_on_request":
                raise OrderError(f"'{p.name}' is price on request. Use request_owner_approval with type 'price_on_request'.")
            raise OrderError(f"'{p.name}' can't be priced right now ({q.reason}). Tell the customer prices are being updated.")
        unit = q.total
        agreed = it.get("agreed_unit_price")
        if agreed:
            from . import negotiation

            lim = negotiation.limits(db, p, full_payment)
            if lim is None or int(agreed) < lim[1]:
                raise OrderError(f"₦{int(agreed):,} is below what you're allowed for '{p.name}'"
                                 + ("" if full_payment else " (reductions need full payment)")
                                 + ". Use evaluate_offer, or request_owner_approval with type 'discount'.")
            if int(agreed) < unit:
                negotiated += (unit - int(agreed)) * qty
        if discount_pct > 0:
            discounted = unit * (1 - discount_pct / 100)
            if p.floor_price and discounted < p.floor_price:
                raise OrderError(f"That discount is not allowed on '{p.name}'. Use request_owner_approval with type 'discount'.")
        order_items.append(OrderItem(product_id=p.id, name=p.name, quantity=qty, unit_price=unit, breakdown=q.to_dict()))
        subtotal += unit * qty

    discount = negotiated + (round_to(subtotal * discount_pct / 100, 1) if discount_pct else 0)
    fee = 0
    if delivery_method == "delivery":
        fees = get_setting(db, "delivery_fees") or {}
        if not fees:
            raise OrderError("Delivery fees haven't been set by the owner yet. Offer pickup, "
                             "or hand off to the owner to confirm a delivery fee.")
        if not delivery_area or delivery_area not in fees:
            raise OrderError(f"Choose a delivery area: {', '.join(fees)}.")
        fee = int(fees[delivery_area])
    order = Order(customer_id=customer.id, status=OrderStatus.pending.value, subtotal=subtotal, discount=discount,
                  delivery_fee=fee, total=subtotal - discount + fee, full_payment=full_payment,
                  delivery_method=delivery_method, address=address,
                  notes="; ".join(x for x in [f"Area: {delivery_area}" if delivery_area else "", notes or ""] if x) or None,
                  items=order_items)
    db.add(order)
    db.flush()
    customer.stage = Stage.ordered.value

    threshold = int(get_setting(db, "human_order_threshold") or 0)
    summary = ", ".join(f"{i.quantity}× {i.name} @ {naira(i.unit_price)}" for i in order_items)
    if threshold and order.total >= threshold:
        approvals.create(db, customer, ApprovalType.large_order.value,
                         f"Large order: {summary}. Total {naira(order.total)}.", order_id=order.id, amount=order.total)
    else:
        approvals.create(db, customer, ApprovalType.bank_details.value,
                         f"Send bank details for: {summary}. Total {naira(order.total)}.", order_id=order.id,
                         amount=order.total)
    audit(db, "ai" if not customer.is_test else "ai-test", "order_create", "order", order.id, None,
          {"total": order.total, "items": summary})
    return order


def order_summary(o: Order) -> dict:
    return {"order_id": o.id, "status": o.status, "items": [{"name": i.name, "quantity": i.quantity,
                                                            "unit_price": i.unit_price} for i in o.items],
            "subtotal": o.subtotal, "discount": o.discount, "delivery_fee": o.delivery_fee, "total": o.total,
            "delivery_method": o.delivery_method}


def mark_paid(db: Session, order: Order, actor: str) -> Order:
    if order.status not in (OrderStatus.pending.value, OrderStatus.awaiting_payment.value):
        raise OrderError(f"Order is already {order.status}")
    old = order.status
    order.status = OrderStatus.paid.value
    order.paid_at = now_utc()
    for it in order.items:
        if it.product:
            it.product.stock_qty = max(0, it.product.stock_qty - it.quantity)
            if it.product.stock_qty == 0:
                it.product.in_stock = False
    for a in approvals.pending_for_order(db, order):
        a.status = "approved"
        a.decided_by = actor
        a.decided_at = now_utc()
    c = order.customer
    c.stage = Stage.paid.value
    lines = "\n".join(f"• {i.quantity}× {i.name} — {naira(i.unit_price * i.quantity)}" for i in order.items)
    receipt = (f"🧾 Payment received — thank you!\n\nOrder #{order.id}\n{lines}\n"
               + (f"Discount: −{naira(order.discount)}\n" if order.discount else "")
               + (f"Delivery: {naira(order.delivery_fee)}\n" if order.delivery_fee else "")
               + f"Total paid: {naira(order.total)}\n\n"
               + ("We'll let you know as soon as it's ready for pickup." if order.delivery_method == "pickup"
                  else "We'll update you as soon as it's on the way."))
    messaging.send_text(db, c, receipt, sender="system")
    days = int(get_setting(db, "thank_you_days") or 2)
    followups.schedule(db, c, now_utc() + timedelta(days=days), "thank_you", followups.thank_you_text(db, c),
                       order_id=order.id)
    audit(db, actor, "order_paid", "order", order.id, {"status": old}, {"status": order.status})
    return order


STATUS_MESSAGES = {
    OrderStatus.ready.value: "Great news — your order #{id} is ready! ✨",
    OrderStatus.delivered.value: "Your order #{id} has been delivered. We hope you love it! 💛",
}


def set_status(db: Session, order: Order, status: str, actor: str) -> Order:
    if status not in [s.value for s in OrderStatus]:
        raise OrderError("Unknown status")
    if status == OrderStatus.paid.value:
        return mark_paid(db, order, actor)
    old = order.status
    order.status = status
    c = order.customer
    if status == OrderStatus.delivered.value:
        order.delivered_at = now_utc()
        followups.reschedule_thank_you(db, order)
    if status == OrderStatus.completed.value:
        c.stage = Stage.completed.value
    if status in STATUS_MESSAGES:
        messaging.send_text(db, c, STATUS_MESSAGES[status].format(id=order.id), sender="system")
    audit(db, actor, "order_status", "order", order.id, {"status": old}, {"status": status})
    return order
