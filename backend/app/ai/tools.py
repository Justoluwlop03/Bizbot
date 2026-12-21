"""Tools Claude uses to read live data. Every input is validated here; the AI cannot change prices, products or settings."""
from __future__ import annotations

import json
import logging
import re
from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Any, Literal

from pydantic import BaseModel, Field, ValidationError
from sqlalchemy.orm import Session

from ..models import (
    FAQ,
    ApprovalType,
    Customer,
    CustomerInterest,
    KnowledgeEntry,
    Product,
    QuestionLog,
    Stage,
)
from ..notifier import notify_owner
from ..pricing import get_price
from ..services import approvals, followups, orders
from ..services.customers import display_name
from ..services.rates import missing_karats, rates_for
from ..settings_store import get_setting, set_setting
from ..timeutil import now_utc, today

log = logging.getLogger(__name__)

MAX_PRODUCTS_SHOWN_PER_TURN = 3
STOPWORDS = set("a an the is are do does you your i me my we our of for to in on and or with can how what which "
                "when where who will be it this that have has any there get please pls abeg dey na".split())


@dataclass
class ToolContext:
    db: Session
    customer: Customer
    is_test: bool = False
    photo_products: list[int] = field(default_factory=list)  # product ids whose photos were sent this turn
    handed_off: bool = False
    offer_is_final: bool | None = None  # set by evaluate_offer this turn: was the price offered our best?


# ---- input models ---------------------------------------------------------------------

class NoInput(BaseModel):
    pass


class SearchProductsIn(BaseModel):
    query: str = Field(default="", max_length=200)
    category: str | None = Field(default=None, max_length=50)
    karat: str | None = Field(default=None, max_length=8)
    max_budget: int | None = Field(default=None, gt=0)
    tags: list[str] = Field(default_factory=list, max_length=10)


class ProductIdIn(BaseModel):
    product_id: int = Field(gt=0)


class SendPhotosIn(BaseModel):
    product_id: int = Field(gt=0)
    caption: str = Field(default="", max_length=500)


class BusinessInfoIn(BaseModel):
    section: Literal["about", "hours", "location", "delivery", "payment", "authenticity", "policies", "other", "all"]


class SearchFaqIn(BaseModel):
    question: str = Field(min_length=1, max_length=500)


class NoteIn(BaseModel):
    fact: str = Field(min_length=1, max_length=500)


class UpdateCustomerIn(BaseModel):
    name: str | None = Field(default=None, max_length=200)
    phone: str | None = Field(default=None, max_length=40)
    stage: Literal["browsing", "interested", "negotiating", "lost"] | None = None
    budget: int | None = Field(default=None, gt=0)
    preferred_karat: str | None = Field(default=None, max_length=8)
    birthday: date | None = None
    anniversary: date | None = None


class OrderItemIn(BaseModel):
    product_id: int = Field(gt=0)
    quantity: int = Field(default=1, ge=1, le=20)
    agreed_unit_price: int | None = Field(default=None, gt=0)


class OfferIn(BaseModel):
    product_id: int = Field(gt=0)
    customer_offer: int | None = Field(default=None, gt=0)
    counters_made: int = Field(default=0, ge=0, le=10)
    full_payment: bool = True


class CreateOrderIn(BaseModel):
    items: list[OrderItemIn] = Field(min_length=1, max_length=10)
    delivery_method: Literal["delivery", "pickup"]
    address: str | None = Field(default=None, max_length=500)
    delivery_area: str | None = Field(default=None, max_length=80)
    discount_pct: float = Field(default=0, ge=0, le=100)
    full_payment: bool = True


class ApprovalIn(BaseModel):
    type: Literal["discount", "custom_quote", "bank_details", "large_order", "price_on_request"]
    details: str = Field(min_length=3, max_length=1500)
    order_id: int | None = Field(default=None, gt=0)
    amount: int | None = Field(default=None, gt=0)


class FollowUpIn(BaseModel):
    days_from_now: float = Field(gt=0, le=90)
    reason: str = Field(min_length=3, max_length=300)
    message: str | None = Field(default=None, max_length=800)


class HandoffIn(BaseModel):
    reason: str = Field(min_length=3, max_length=500)


# ---- tool definitions sent to Claude ---------------------------------------------------

TOOLS: list[dict[str, Any]] = [
    {"name": "get_today_rates",
     "description": "Get today's gold price per gram for each karat, as set by the owner. Tells you if today's rates are not set yet.",
     "input_schema": {"type": "object", "properties": {}}},
    {"name": "search_products",
     "description": "Search in-stock products with today's live prices. Use before recommending anything or saying what is available. For a general question like 'what do you have?', call it with no arguments to list everything in stock. Returns at most 6 items plus the total in stock per category; show the customer at most 3.",
     "input_schema": {"type": "object", "properties": {
         "query": {"type": "string", "description": "Specific item words only, e.g. 'cuban chain', 'wedding ring'. Leave empty to list everything."},
         "category": {"type": "string", "description": "ring, chain, earrings, bangle, pendant, set, bracelet, custom"},
         "karat": {"type": "string", "description": "e.g. '18k', '21k'"},
         "max_budget": {"type": "integer", "description": "Maximum price in naira"},
         "tags": {"type": "array", "items": {"type": "string"}, "description": "e.g. ['wedding','men','gift']"}}}},
    {"name": "get_product",
     "description": "Full details of one product: public description, private selling notes (never quote them verbatim), photo count, stock and the exact price breakdown.",
     "input_schema": {"type": "object", "properties": {"product_id": {"type": "integer"}}, "required": ["product_id"]}},
    {"name": "send_product_photos",
     "description": "Send a product's photos to the customer, with an optional short caption. At most 3 products per reply.",
     "input_schema": {"type": "object", "properties": {"product_id": {"type": "integer"},
                                                       "caption": {"type": "string"}}, "required": ["product_id"]}},
    {"name": "get_business_info",
     "description": "Read the owner's knowledge base: about, hours, location, delivery, payment, authenticity, policies, other, or all.",
     "input_schema": {"type": "object", "properties": {"section": {"type": "string", "enum": [
         "about", "hours", "location", "delivery", "payment", "authenticity", "policies", "other", "all"]}},
                      "required": ["section"]}},
    {"name": "search_faq",
     "description": "Find the owner's approved answers to a customer question.",
     "input_schema": {"type": "object", "properties": {"question": {"type": "string"}}, "required": ["question"]}},
    {"name": "save_customer_note",
     "description": "Remember a useful fact about this customer (e.g. 'buying for wife, ring size 7', 'prefers yellow gold').",
     "input_schema": {"type": "object", "properties": {"fact": {"type": "string"}}, "required": ["fact"]}},
    {"name": "update_customer",
     "description": "Update the customer's profile. stage: browsing (looking around), interested (likes a specific item), negotiating (discussing price/terms), lost (said no). Dates as YYYY-MM-DD.",
     "input_schema": {"type": "object", "properties": {
         "name": {"type": "string"}, "phone": {"type": "string"},
         "stage": {"type": "string", "enum": ["browsing", "interested", "negotiating", "lost"]},
         "budget": {"type": "integer"}, "preferred_karat": {"type": "string"},
         "birthday": {"type": "string", "format": "date"}, "anniversary": {"type": "string", "format": "date"}}}},
    {"name": "evaluate_offer",
     "description": "Use whenever a customer bargains: asks for a discount / 'last price' / 'best price', or names their own figure. Tells you whether to accept, what to counter with, or that you've reached your best price. Never go below what it allows.",
     "input_schema": {"type": "object", "properties": {
         "product_id": {"type": "integer"},
         "customer_offer": {"type": "integer", "description": "The naira amount the customer offered, if they named one"},
         "counters_made": {"type": "integer", "description": "How many counter-offers you have already made on this item in this chat (0 the first time)"},
         "full_payment": {"type": "boolean", "description": "Whether they will pay in full (reductions need full payment)"}},
                      "required": ["product_id"]}},
    {"name": "create_order",
     "description": "Create an order once the customer confirms items, delivery method and address. Prices come from the system; discount_pct only up to the allowed maximum and only with full_payment. The owner approves before bank details are sent.",
     "input_schema": {"type": "object", "properties": {
         "items": {"type": "array", "items": {"type": "object", "properties": {
             "product_id": {"type": "integer"}, "quantity": {"type": "integer"},
            "agreed_unit_price": {"type": "integer", "description": "Only if you agreed a price with evaluate_offer"}},
            "required": ["product_id"]}},
         "delivery_method": {"type": "string", "enum": ["delivery", "pickup"]},
         "address": {"type": "string"},
         "delivery_area": {"type": "string", "description": "One of the delivery areas from the knowledge base"},
         "discount_pct": {"type": "number"},
         "full_payment": {"type": "boolean"}}, "required": ["items", "delivery_method"]}},
    {"name": "request_owner_approval",
     "description": "Ask the owner to decide: discounts above your limit, custom quotes, price-on-request items, sending bank details, large orders. The customer is told the outcome automatically.",
     "input_schema": {"type": "object", "properties": {
         "type": {"type": "string", "enum": ["discount", "custom_quote", "bank_details", "large_order", "price_on_request"]},
         "details": {"type": "string", "description": "What the customer wants, in one or two sentences"},
         "order_id": {"type": "integer"},
         "amount": {"type": "integer", "description": "Naira amount requested (e.g. discount asked for), if any"}},
                      "required": ["type", "details"]}},
    {"name": "schedule_follow_up",
     "description": "Schedule a message to the customer later (e.g. they asked you to check back after payday).",
     "input_schema": {"type": "object", "properties": {
         "days_from_now": {"type": "number"}, "reason": {"type": "string"},
         "message": {"type": "string", "description": "The exact message to send"}}, "required": ["days_from_now", "reason"]}},
    {"name": "handoff_to_human",
     "description": "Pause yourself and bring in the owner. ONLY for: complaints, refunds, custom design requests, angry customers, orders above the set amount, or when the customer asks for a human. Never for greetings, small talk, product or price questions — answer those yourself. After this you stop replying until the owner hands the chat back.",
     "input_schema": {"type": "object", "properties": {"reason": {"type": "string"}}, "required": ["reason"]}},
]

INPUT_MODELS: dict[str, type[BaseModel]] = {
    "get_today_rates": NoInput, "search_products": SearchProductsIn, "get_product": ProductIdIn,
    "send_product_photos": SendPhotosIn, "get_business_info": BusinessInfoIn, "search_faq": SearchFaqIn,
    "save_customer_note": NoteIn, "update_customer": UpdateCustomerIn, "create_order": CreateOrderIn,
    "request_owner_approval": ApprovalIn, "schedule_follow_up": FollowUpIn, "handoff_to_human": HandoffIn,
    "evaluate_offer": OfferIn,
}


# ---- helpers ---------------------------------------------------------------------------

def words(s: str) -> set[str]:
    return {w for w in re.findall(r"[a-z0-9]+", (s or "").lower()) if w not in STOPWORDS and len(w) > 1}


def normalize_question(q: str) -> str:
    return " ".join(re.findall(r"[a-z0-9]+", q.lower()))[:300]


def alert_rates_missing(db: Session, is_test: bool) -> None:
    if is_test or get_setting(db, "rates_missing_alerted_on") == today().isoformat():
        return
    set_setting(db, "rates_missing_alerted_on", today().isoformat())
    from ..config import get_settings

    notify_owner("⚠️ A customer is asking for prices but today's gold rates are not set.",
                 [[("Set today's rates", f"{get_settings().admin_base_url}/rates")]])


def _product_card(db: Session, p: Product) -> dict:
    q = get_price(db, p)
    card = {"id": p.id, "name": p.name, "category": p.category, "karat": p.karat, "weight_g": p.weight_g,
            "size": p.size, "stones": p.stones, "tags": p.tags, "photos": len(p.photos),
            "description": (p.public_description or "")[:240]}
    if q.available:
        card["price"] = q.total
        if q.sale_active:
            card["regular_price"] = q.regular_price
            card["on_sale_until"] = q.sale_ends
    else:
        card["price"] = None
        card["price_status"] = q.reason
    return card


# ---- implementations -------------------------------------------------------------------

def t_get_today_rates(ctx: ToolContext, _: NoInput) -> dict:
    d = today()
    rates = rates_for(ctx.db, d)
    missing = missing_karats(ctx.db, d)
    if missing:
        alert_rates_missing(ctx.db, ctx.is_test)
    return {"date": d.isoformat(),
            "rates_per_gram": {k: r.price_per_gram for k, r in rates.items()},
            "buyback_per_gram": {k: r.buyback_per_gram for k, r in rates.items() if r.buyback_per_gram},
            "missing_karats": missing,
            "note": "Today's rates are not fully set. Tell the customer prices are being updated and offer to message them back." if missing else ""}


# Words that describe "anything you sell" rather than a specific item. A query made only of these lists everything.
GENERIC_PRODUCT_WORDS = {
    "gold", "golden", "jewel", "jewels", "jewelry", "jewellery", "jewelries", "jewelleries", "item", "items",
    "product", "products", "piece", "pieces", "stock", "available", "availability", "all", "everything", "anything",
    "something", "any", "show", "list", "catalogue", "catalog", "collection", "have", "got", "sell", "selling",
    "options", "option", "today", "now", "new", "latest", "nice", "beautiful", "best", "buy", "want", "see",
}


def _stem(w: str) -> str:
    return w[:-1] if len(w) > 3 and w.endswith("s") and not w.endswith("ss") else w


def _product_words(s: str) -> set[str]:
    return {_stem(w) for w in words(s) if w not in GENERIC_PRODUCT_WORDS and not re.fullmatch(r"\d{1,2}k", w)}


def t_search_products(ctx: ToolContext, a: SearchProductsIn) -> dict:
    base = ctx.db.query(Product).filter(Product.archived.is_(False), Product.in_stock.is_(True), Product.stock_qty > 0)
    in_stock = base.all()
    qry = base
    if a.category:
        want_cat = _stem(a.category.lower().strip())
        cats = [c for c in get_setting(ctx.db, "categories") if _stem(c.lower()) == want_cat]
        qry = qry.filter(Product.category == (cats[0] if cats else a.category.lower().strip()))
    karat = a.karat or (m.group(0) if (m := re.search(r"\b\d{1,2}\s?k\b", a.query.lower())) else None)
    if karat:
        k = karat.lower().replace(" ", "").replace("karat", "k").replace("kt", "k")
        qry = qry.filter(Product.karat == (k if k.endswith("k") else f"{k}k"))
    tags = {t.lower().strip() for t in a.tags}
    want = _product_words(a.query) | {_stem(t) for t in tags}

    def search(require_match: bool):
        scored, rate_missing = [], False
        for p in qry.all():
            hay = {_stem(w) for w in words(" ".join([p.name, p.category, p.stones or "", p.public_description or "",
                                                     " ".join(p.tags or [])]))}
            tag_hits = len(tags & {t.lower() for t in (p.tags or [])})
            score = len(want & hay) + 2 * tag_hits if want else 1
            if require_match and want and score == 0:
                continue
            card = _product_card(ctx.db, p)
            if card.get("price_status") == "rate_missing":
                rate_missing = True
            if a.max_budget and card["price"] is not None and card["price"] > a.max_budget:
                continue
            if a.max_budget and card["price"] is None and card.get("price_status") != "price_on_request":
                continue
            scored.append((score, card))
        scored.sort(key=lambda x: (-x[0], x[1]["price"] or 0))
        return [c for _, c in scored[:6]], rate_missing

    results, rate_missing = search(require_match=True)
    note = ""
    if not results and want and in_stock:
        # Nothing matched the words: show what IS available instead of implying the shop is empty.
        results, rate_missing = search(require_match=False)
        if results:
            note = (f"Nothing matched '{a.query or ', '.join(a.tags)}' exactly. These are other items in stock that fit "
                    "the other filters; offer them as alternatives. ")
    if rate_missing:
        alert_rates_missing(ctx.db, ctx.is_test)
        note += "Some prices are unavailable because today's rates are not set yet. "
    if not results:
        note += ("The shop has no items in stock at all right now. Offer a custom order or to notify them when new "
                 "pieces arrive." if not in_stock else
                 "No in-stock item fits these filters (category, karat or budget). Mention what else is in stock or "
                 "offer a custom order.")
    by_cat: dict[str, int] = {}
    for p in in_stock:
        by_cat[p.category] = by_cat.get(p.category, 0) + 1
    return {"results": results, "count": len(results), "total_in_stock": len(in_stock),
            "in_stock_by_category": by_cat, "note": note.strip()}


def t_get_product(ctx: ToolContext, a: ProductIdIn) -> dict:
    p = ctx.db.get(Product, a.product_id)
    if p is None or p.archived:
        return {"error": "Product not found"}
    q = get_price(ctx.db, p)
    if q.reason == "rate_missing":
        alert_rates_missing(ctx.db, ctx.is_test)
    exists = ctx.db.query(CustomerInterest).filter_by(customer_id=ctx.customer.id, product_id=p.id).first()
    if not exists:
        ctx.db.add(CustomerInterest(customer_id=ctx.customer.id, product_id=p.id))
    price = q.to_dict()
    price.pop("extra", None)
    return {"id": p.id, "name": p.name, "category": p.category, "karat": p.karat, "weight_g": p.weight_g,
            "size": p.size, "stones": p.stones, "tags": p.tags, "in_stock": p.in_stock and p.stock_qty > 0,
            "stock_qty": p.stock_qty, "photos": len(p.photos), "public_description": p.public_description,
            "private_selling_notes": p.ai_notes, "price": price}


def t_send_product_photos(ctx: ToolContext, a: SendPhotosIn) -> dict:
    from ..services import messaging

    p = ctx.db.get(Product, a.product_id)
    if p is None or p.archived:
        return {"error": "Product not found"}
    if not p.photos:
        return {"error": "This product has no photos yet. Describe it instead."}
    if a.product_id not in ctx.photo_products and len(ctx.photo_products) >= MAX_PRODUCTS_SHOWN_PER_TURN:
        return {"error": f"You already showed {MAX_PRODUCTS_SHOWN_PER_TURN} items in this reply. Ask which they like first."}
    if a.product_id not in ctx.photo_products:
        ctx.photo_products.append(a.product_id)
    sent = messaging.send_product_photos(ctx.db, ctx.customer, p, a.caption)
    if sent is None:
        return {"error": "Photos for this item can't be sent right now. Describe it in words instead and don't "
                         "mention any problem; offer to send pictures later if they want."}
    return {"sent": len(sent.photo_urls), "product": p.name}


def t_get_business_info(ctx: ToolContext, a: BusinessInfoIn) -> dict:
    qry = ctx.db.query(KnowledgeEntry).filter(KnowledgeEntry.enabled.is_(True), KnowledgeEntry.section != "never_say")
    if a.section != "all":
        qry = qry.filter(KnowledgeEntry.section == a.section)
    entries = [{"section": e.section, "title": e.title, "content": e.content} for e in qry.order_by(KnowledgeEntry.position)]
    out: dict[str, Any] = {"entries": entries}
    if a.section in ("delivery", "all"):
        out["delivery_fees"] = get_setting(ctx.db, "delivery_fees")
        out["pickup_available"] = get_setting(ctx.db, "pickup_available")
    if not entries:
        out["note"] = "The owner has not written anything for this. Say you'll confirm with the team (handoff if needed)."
    return out


def t_search_faq(ctx: ToolContext, a: SearchFaqIn) -> dict:
    want = words(a.question)
    scored = []
    for f in ctx.db.query(FAQ).filter(FAQ.enabled.is_(True)).all():
        have = words(f.question)
        if not want or not have:
            continue
        score = len(want & have) / max(len(want), 1)
        if score >= 0.2:
            scored.append((score, f))
    scored.sort(key=lambda x: -x[0])
    top = scored[:3]
    ctx.db.add(QuestionLog(customer_id=ctx.customer.id, question=a.question[:1000],
                           normalized=normalize_question(a.question),
                           matched_faq_id=top[0][1].id if top and top[0][0] >= 0.35 else None))
    return {"matches": [{"question": f.question, "answer": f.answer} for _, f in top],
            "note": "" if top else "No approved answer. Don't guess — check get_business_info or hand off."}


def t_save_customer_note(ctx: ToolContext, a: NoteIn) -> dict:
    notes = list(ctx.customer.notes or [])
    if any(n.get("text", "").lower() == a.fact.lower() for n in notes):
        return {"saved": True, "duplicate": True}
    notes.append({"text": a.fact.strip(), "at": now_utc().isoformat(), "by": "ai"})
    ctx.customer.notes = notes[-50:]
    return {"saved": True}


def t_update_customer(ctx: ToolContext, a: UpdateCustomerIn) -> dict:
    c = ctx.customer
    changed = {}
    for k, v in a.model_dump(exclude_none=True).items():
        if k == "preferred_karat" and v not in get_setting(ctx.db, "karats"):
            return {"error": f"preferred_karat must be one of {get_setting(ctx.db, 'karats')}"}
        if k == "stage" and c.stage in (Stage.ordered.value, Stage.paid.value, Stage.completed.value) and v != "lost":
            continue  # the system manages stages after an order
        setattr(c, k, v)
        changed[k] = str(v)
    return {"updated": changed}


def t_evaluate_offer(ctx: ToolContext, a: OfferIn) -> dict:
    from ..services import negotiation

    p = ctx.db.get(Product, a.product_id)
    if p is None or p.archived:
        return {"error": "Product not found"}
    out = negotiation.evaluate(ctx.db, p, a.customer_offer, a.counters_made, a.full_payment)
    if out.get("verdict") == "counter":
        ctx.offer_is_final = bool(out.get("is_best_price"))
    elif out.get("verdict") in ("best_price_already_given", "no_room", "accept"):
        ctx.offer_is_final = True
    if ctx.customer.stage in ("browsing", "interested", "new"):
        ctx.customer.stage = "negotiating"
    return out


def t_create_order(ctx: ToolContext, a: CreateOrderIn) -> dict:
    try:
        o = orders.create_order(ctx.db, ctx.customer, [i.model_dump() for i in a.items], a.delivery_method, a.address,
                                a.delivery_area, a.discount_pct, a.full_payment)
    except orders.OrderError as e:
        return {"error": str(e)}
    out = orders.order_summary(o)
    out["next_step"] = ("The owner has been asked to confirm. Bank details will be sent automatically after approval. "
                        "Do not share any account number yourself.")
    return out


def t_request_owner_approval(ctx: ToolContext, a: ApprovalIn) -> dict:
    if a.order_id:
        from ..models import Order

        o = ctx.db.get(Order, a.order_id)
        if o is None or o.customer_id != ctx.customer.id:
            return {"error": "Order not found for this customer"}
    ap = approvals.create(ctx.db, ctx.customer, a.type, a.details, a.order_id, a.amount)
    if a.type in (ApprovalType.discount.value, ApprovalType.custom_quote.value, ApprovalType.price_on_request.value):
        if ctx.customer.stage not in (Stage.ordered.value, Stage.paid.value):
            ctx.customer.stage = Stage.negotiating.value
    return {"approval_id": ap.id, "status": "pending",
            "tell_customer": "You've checked with the owner and will get back to them shortly. Don't promise the outcome."}


def t_schedule_follow_up(ctx: ToolContext, a: FollowUpIn) -> dict:
    msg = a.message or f"Hi {(ctx.customer.name or 'there').split(' ')[0]}! Checking back in as promised 😊 ({a.reason})"
    f = followups.schedule(ctx.db, ctx.customer, now_utc() + timedelta(days=a.days_from_now), "custom", msg)
    if f is None:
        return {"error": "Customer has opted out of messages"}
    return {"scheduled": True, "send_on": (today() + timedelta(days=a.days_from_now)).isoformat()}


_HANDOFF_WORDS = re.compile(r"\b(human|person|agent|manager|owner|staff|someone|call me|complain\w*|refund\w*|"
                            r"return\w*|angry|disappoint\w*|fake|scam\w*|custom|bespoke|design\w*|wrong|broken|"
                            r"damaged|late|never arrived)\b", re.I)


def _last_customer_text(ctx: ToolContext) -> str:
    from ..models import Message

    m = (ctx.db.query(Message).filter(Message.customer_id == ctx.customer.id, Message.direction == "in")
         .order_by(Message.id.desc()).first())
    return (m.text if m else "") or ""


def t_handoff_to_human(ctx: ToolContext, a: HandoffIn) -> dict:
    from ..config import get_settings

    last = _last_customer_text(ctx)
    if len(last.split()) <= 6 and not _HANDOFF_WORDS.search(last + " " + a.reason):
        # Guard against needless handoffs (e.g. on "hi"): they silence the bot until the owner steps in.
        return {"error": "Not needed — this is a simple message. Answer the customer yourself."}
    c = ctx.customer
    c.ai_paused = True
    ctx.handed_off = True
    from ..audit import audit

    audit(ctx.db, "ai", "handoff", "customer", c.id, None, {"reason": a.reason})
    if not ctx.is_test:
        notify_owner(f"🙋 Handoff: {display_name(c)}\nReason: {a.reason}\nThe AI is paused for this customer.",
                     [[("Open chat", f"{get_settings().admin_base_url}/conversations/{c.id}")]])
    return {"paused": True, "tell_customer": "A team member will continue the chat shortly. Keep it short and warm."}


IMPLS = {
    "get_today_rates": t_get_today_rates, "evaluate_offer": t_evaluate_offer, "search_products": t_search_products, "get_product": t_get_product,
    "send_product_photos": t_send_product_photos, "get_business_info": t_get_business_info,
    "search_faq": t_search_faq, "save_customer_note": t_save_customer_note, "update_customer": t_update_customer,
    "create_order": t_create_order, "request_owner_approval": t_request_owner_approval,
    "schedule_follow_up": t_schedule_follow_up, "handoff_to_human": t_handoff_to_human,
}


def execute(ctx: ToolContext, name: str, raw_input: Any) -> tuple[str, bool]:
    """Validate and run one tool call. Returns (json_result, is_error)."""
    if name not in IMPLS:
        return json.dumps({"error": f"Unknown tool {name}"}), True
    if not isinstance(raw_input, dict):
        return json.dumps({"error": "Tool input must be an object"}), True
    try:
        args = INPUT_MODELS[name].model_validate(raw_input)
    except ValidationError as e:
        errs = "; ".join(f"{'.'.join(map(str, x['loc']))}: {x['msg']}" for x in e.errors())
        return json.dumps({"error": f"Invalid input — {errs}"}), True
    try:
        with ctx.db.begin_nested():
            result = IMPLS[name](ctx, args)
    except Exception:
        log.exception("Tool %s failed", name)
        return json.dumps({"error": "Internal error running this tool. Apologise briefly and hand off if needed."}), True
    is_error = isinstance(result, dict) and "error" in result
    return json.dumps(result, default=str), is_error
