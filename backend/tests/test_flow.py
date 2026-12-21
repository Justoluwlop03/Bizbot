"""Approval flow and a simulated customer chat from enquiry to approved payment, with a scripted Claude."""
import json
from types import SimpleNamespace as NS

import pytest

from app.ai import agent
from app.db import SessionLocal
from app.models import Approval, Customer, FollowUp, GoldRate, Order, Product
from app.services import approvals
from app.services.conversation import Incoming, handle_incoming
from app.timeutil import today
from tests.helpers import owner_client

CUSTOMER_TG = 5551234
OWNER_CHAT = 999


def tool_use(name, inp, i):
    return NS(type="tool_use", id=f"tu_{name}_{i}", name=name, input=inp)


def text(t):
    return NS(type="text", text=t)


class ScriptedClaude:
    """Stands in for anthropic.Anthropic. Each step is a function(messages) -> (stop_reason, blocks)."""

    def __init__(self):
        self.steps = []
        self.requests = []
        self.beta = NS(messages=NS(create=self._create))
        self.messages = NS(create=self._create)

    def _create(self, **kw):
        self.requests.append({**kw, "messages": list(kw["messages"])})
        stop, blocks = self.steps.pop(0)(kw["messages"])
        return NS(stop_reason=stop, content=blocks, stop_details=None)

    def last_tool_results(self):
        msgs = self.requests[-1]["messages"]
        return {r["tool_use_id"]: (json.loads(r["content"]), r["is_error"]) for r in msgs[-1]["content"]}


@pytest.fixture
def claude():
    fake = ScriptedClaude()
    agent.set_client(fake)
    agent._calls.clear()
    yield fake
    agent.set_client(None)


@pytest.fixture
def shop(db):
    db.add(GoldRate(date=today(), karat="21k", price_per_gram=95_000))
    p = Product(name="Cuban Link Chain", category="chain", karat="21k", weight_g=4.2, pricing_mode="calculated",
                workmanship_fee=25_000, floor_price=405_000, stock_qty=2, in_stock=True,
                public_description="Solid Cuban link chain, 50cm", ai_notes="Best seller for gifts", tags=["gift", "cuban link"])
    db.add(p)
    db.commit()
    from app.settings_store import set_setting
    # Keep the test independent of the clock: always open.
    set_setting(db, "delivery_fees", {"Lagos Mainland": 2500})
    set_setting(db, "business_hours", {"open": "00:00", "close": "23:59", "days": [0, 1, 2, 3, 4, 5, 6]})
    db.commit()
    return p


def say(t):
    handle_incoming(Incoming(telegram_id=CUSTOMER_TG, text=t, name="Chioma Obi", username="chioma"))


def test_enquiry_to_approved_payment(claude, outbox, shop, db):
    c = owner_client()
    c.put("/api/settings/bank", json={"bank_name": "GTBank", "account_name": "Golden Touch Ltd",
                                      "account_number": "0123456789"})
    pid = shop.id

    # 1) Enquiry: search, look at the product, update the profile, then reply.
    claude.steps = [
        lambda m: ("tool_use", [tool_use("search_products", {"query": "chain", "max_budget": 500000}, 1)]),
        lambda m: ("tool_use", [tool_use("get_product", {"product_id": pid}, 2),
                                tool_use("update_customer", {"stage": "interested", "budget": 500000}, 3)]),
        lambda m: ("end_turn", [text("Our Cuban Link Chain is ₦424,000 today 😍")]),
    ]
    say("Hi, I want a gold chain for my wife, budget 500k")
    first = claude.requests[1]["messages"][-1]["content"][0]
    found = json.loads(first["content"])["results"]
    assert found[0]["id"] == pid and found[0]["price"] == 424_000
    product = claude.last_tool_results()[f"tu_get_product_2"][0]
    assert product["price"]["total"] == 424_000 and "floor" not in json.dumps(product).lower()
    assert outbox.to(CUSTOMER_TG)[-1].text == "Our Cuban Link Chain is ₦424,000 today 😍"

    # 2) Asking for 10% is refused by the server; 3% with full payment is accepted.
    claude.steps = [
        lambda m: ("tool_use", [tool_use("create_order", {"items": [{"product_id": pid}], "delivery_method": "delivery",
                                                          "address": "12 Allen Avenue, Ikeja", "delivery_area": "Lagos Mainland",
                                                          "discount_pct": 10, "full_payment": True}, 4)]),
        lambda m: ("tool_use", [tool_use("create_order", {"items": [{"product_id": pid}], "delivery_method": "delivery",
                                                          "address": "12 Allen Avenue, Ikeja", "delivery_area": "Lagos Mainland",
                                                          "discount_pct": 3, "full_payment": True}, 5)]),
        lambda m: ("end_turn", [text("Done! I've sent your order to the team for confirmation.")]),
    ]
    say("Ok I'll take it. Full payment. Can you do 10% off? Deliver to 12 Allen Avenue Ikeja")
    r0 = claude.requests[-2]["messages"][-1]["content"][0]
    err, is_err = r0["content"], r0["is_error"]
    assert is_err and "3%" in err
    res, is_err = claude.last_tool_results()["tu_create_order_5"]
    assert not is_err
    assert res["total"] == 424_000 - 12_720 + 2_500

    db.expire_all()
    cust = db.query(Customer).filter_by(telegram_id=CUSTOMER_TG).one()
    order = db.query(Order).filter_by(customer_id=cust.id).one()
    assert order.status == "pending" and cust.stage == "ordered"
    appr = db.query(Approval).filter_by(order_id=order.id).one()
    assert appr.type == "bank_details" and appr.status == "pending"
    owner_msgs = outbox.to(OWNER_CHAT)
    assert any(f"appr:{appr.id}:approve" in str(m.buttons) for m in owner_msgs)
    assert not any("0123456789" in m.text for m in outbox.to(CUSTOMER_TG)), "bank details must wait for approval"

    # 3) Owner approves on the website; the customer gets the stored bank details.
    r = c.post(f"/api/approvals/{appr.id}/decide", json={"decision": "approve"})
    assert r.status_code == 200 and r.json()["status"] == "approved"
    assert "0123456789" in outbox.to(CUSTOMER_TG)[-1].text
    assert any(m.kind == "edit" and "Approved" in m.text for m in outbox.to(OWNER_CHAT)), "Telegram copy updated"
    assert c.get(f"/api/orders/{order.id}").json()["status"] == "awaiting_payment"

    # 4) Mark as paid: receipt, stock, stage and thank-you follow-up.
    r = c.post(f"/api/orders/{order.id}/mark-paid")
    assert r.status_code == 200 and r.json()["status"] == "paid"
    assert "Payment received" in outbox.to(CUSTOMER_TG)[-1].text
    db.expire_all()
    assert db.get(Product, pid).stock_qty == 1
    assert db.query(Customer).filter_by(telegram_id=CUSTOMER_TG).one().stage == "paid"
    assert db.query(FollowUp).filter_by(customer_id=cust.id, reason="thank_you", sent=False).count() == 1
    assert c.get("/api/dashboard").json()["cards"]["revenue_week"] == order.total


def test_approval_twice_and_telegram_sync(claude, outbox, shop, db):
    c = owner_client()
    cust = Customer(telegram_id=42, name="Bayo", notes=[])
    db.add(cust)
    db.commit()
    a = approvals.create(db, cust, "discount", "Wants ₦30,000 off the Cuban chain", amount=30_000)
    db.commit()
    # Decided from Telegram ...
    approvals.decide(db, a.id, True, "owner (Telegram)")
    db.commit()
    assert "₦30,000" in outbox.to(42)[-1].text
    # ... the website sees it and cannot decide it again.
    assert c.get("/api/approvals?status=all").json()[0]["status"] == "approved"
    r = c.post(f"/api/approvals/{a.id}/decide", json={"decision": "decline"})
    assert r.status_code == 409


def test_decline_and_missing_bank_details(claude, outbox, shop, db):
    c = owner_client()
    cust = Customer(telegram_id=43, name="Tolu", notes=[])
    db.add(cust)
    db.commit()
    d = approvals.create(db, cust, "custom_quote", "Custom name pendant")
    b = approvals.create(db, cust, "bank_details", "Send account details")
    db.commit()
    r = c.post(f"/api/approvals/{d.id}/decide", json={"decision": "approve"})
    assert r.status_code == 409 and "quoted price" in r.json()["detail"]
    r = c.post(f"/api/approvals/{d.id}/decide", json={"decision": "approve", "amount": 250_000})
    assert r.status_code == 200 and "₦250,000" in outbox.to(43)[-1].text
    r = c.post(f"/api/approvals/{b.id}/decide", json={"decision": "approve"})
    assert r.status_code == 409 and "Bank details are not set" in r.json()["detail"]
    r = c.post(f"/api/approvals/{b.id}/decide", json={"decision": "decline"})
    assert r.status_code == 200


def test_missing_rates_handoff_and_opt_out(claude, outbox, shop, db):
    db.query(GoldRate).delete()
    db.commit()
    claude.steps = [
        lambda m: ("tool_use", [tool_use("get_product", {"product_id": shop.id}, 1)]),
        lambda m: ("tool_use", [tool_use("handoff_to_human", {"reason": "Customer angry about price"}, 2)]),
        lambda m: ("end_turn", [text("A team member will continue shortly.")]),
    ]
    say("How much is the cuban chain?? Why so slow!")
    res, _ = claude.requests[1]["messages"][-1]["content"][0]["content"], None
    assert json.loads(res)["price"]["reason"] == "rate_missing"
    assert any("gold rates are not set" in m.text for m in outbox.to(OWNER_CHAT))
    assert any("Handoff" in m.text for m in outbox.to(OWNER_CHAT))
    db.expire_all()
    cust = db.query(Customer).filter_by(telegram_id=CUSTOMER_TG).one()
    assert cust.ai_paused
    # Paused: no AI call, owner gets the message instead.
    n = len(claude.requests)
    say("hello?")
    assert len(claude.requests) == n
    # Stop: opted out, confirmation sent, then silence.
    say("STOP")
    assert "won't receive any more messages" in outbox.to(CUSTOMER_TG)[-1].text
    sent_before = len(outbox.to(CUSTOMER_TG))
    say("hi again")
    assert len(outbox.to(CUSTOMER_TG)) == sent_before


def test_ai_down_sends_fallback(outbox, shop, db):
    import anthropic
    import httpx2

    class Down:
        def __init__(self):
            self.beta = NS(messages=NS(create=self.fail))
            self.messages = self.beta.messages

        def fail(self, **kw):
            raise anthropic.APIConnectionError(request=httpx2.Request("POST", "https://api.anthropic.com/v1/messages"))

    agent.set_client(Down())
    agent._calls.clear()
    try:
        say("hello")
    finally:
        agent.set_client(None)
    assert outbox.to(CUSTOMER_TG)[-1].text == agent.FALLBACK_TEXT
    assert any("could not answer" in m.text for m in outbox.to(OWNER_CHAT))


def test_tool_input_validation(db, shop):
    from app.ai.tools import ToolContext, execute

    cust = Customer(telegram_id=77, notes=[])
    db.add(cust)
    db.commit()
    ctx = ToolContext(db=db, customer=cust)
    out, err = execute(ctx, "create_order", {"items": [], "delivery_method": "teleport"})
    assert err and "Invalid input" in out
    out, err = execute(ctx, "update_customer", {"stage": "paid"})
    assert err
    out, err = execute(ctx, "set_price", {"product_id": 1, "price": 1})
    assert err and "Unknown tool" in out


def test_delivery_needs_configured_fee_and_area(shop, db):
    """No silent free delivery: fees must be set and the area must be one of them."""
    from app.services.orders import OrderError, create_order
    from app.settings_store import set_setting

    cust = Customer(telegram_id=4242, name="Bisi")
    db.add(cust)
    db.flush()
    item = [{"product_id": shop.id, "quantity": 1}]
    with pytest.raises(OrderError, match="area"):
        create_order(db, cust, item, "delivery", "1 Road", delivery_area=None)
    set_setting(db, "delivery_fees", {})
    with pytest.raises(OrderError, match="haven't been set"):
        create_order(db, cust, item, "delivery", "1 Road", delivery_area="Lagos Mainland")
    order = create_order(db, cust, item, "pickup", None)
    assert order.delivery_fee == 0


def test_after_hours_customer_still_gets_an_answer(claude, outbox, shop, db):
    """Regression: the after-hours notice used to end the history, so the AI never replied."""
    from app.settings_store import set_setting

    set_setting(db, "business_hours", {"open": "09:00", "close": "09:01", "days": []})  # closed every day
    db.commit()
    claude.steps = [lambda m: ("end_turn", [text("Yes! Our Cuban Link Chain is ₦424,000 today.")])]
    say("Do you have chains?")

    sent = [m.text for m in outbox.to(CUSTOMER_TG)]
    assert any("closed" in t for t in sent)  # the after-hours notice
    assert sent[-1].startswith("Yes! Our Cuban Link Chain")  # and the AI's actual answer
    assert claude.requests[0]["messages"][-1] == {"role": "user", "content": "Do you have chains?"}


def test_out_of_credit_is_explained_to_owner(outbox, shop, db):
    """A 402 from the AI provider: customer gets the holding message, owner learns the real reason (once)."""
    import anthropic
    import httpx2

    class Broke:
        def __init__(self):
            self.beta = NS(messages=NS(create=self.fail))
            self.messages = self.beta.messages

        def fail(self, **kw):
            req = httpx2.Request("POST", "https://openrouter.ai/api/v1/messages")
            raise anthropic.APIStatusError("insufficient credits", response=httpx2.Response(402, request=req), body=None)

    agent.set_client(Broke())
    agent._calls.clear()
    agent._alerted.clear()
    try:
        say("hello")
        say("anyone there?")
    finally:
        agent.set_client(None)
    assert outbox.to(CUSTOMER_TG)[-1].text == agent.FALLBACK_TEXT
    assert not any("credit" in m.text for m in outbox.to(CUSTOMER_TG))  # customers never see billing details
    credit_alerts = [m for m in outbox.to(OWNER_CHAT) if "out of credit" in m.text]
    assert len(credit_alerts) == 1  # throttled: one alert, not one per message


def test_owner_testing_from_telegram_gets_real_replies(monkeypatch):
    """The owner's own Telegram chat (positive id) is delivered; the website test chat (negative id) never is."""
    from app.services import messaging

    class C:  # minimal stand-in
        def __init__(self, tg, test):
            self.telegram_id, self.is_test = tg, test

    assert messaging.delivers(C(6182310813, True))
    assert messaging.delivers(C(555, False))
    assert not messaging.delivers(C(-1_000_001, True))


def test_markdown_is_stripped_and_ids_hidden(claude, outbox, shop):
    claude.steps = [lambda m: ("end_turn", [text("**Rope Chain** (ID 3)\n- 18k gold\n- Now **₦650,000**")])]
    say("Show me chains")
    last = outbox.to(CUSTOMER_TG)[-1].text
    assert "*" not in last and "ID 3" not in last
    assert last == "Rope Chain\n• 18k gold\n• Now ₦650,000"


def test_no_trouble_message_after_a_delivered_reply(claude, outbox, shop, monkeypatch):
    """Regression: a failure after the answer was sent used to add 'Sorry, I'm having a little trouble'."""
    from app.services import followups

    def boom(*a, **k):
        raise RuntimeError("database is locked")

    monkeypatch.setattr(followups, "after_ai_reply", boom)
    claude.steps = [lambda m: ("end_turn", [text("We have lovely chains!")])]
    say("hi")
    sent = [m.text for m in outbox.to(CUSTOMER_TG)]
    assert sent[-1] == "We have lovely chains!"
    assert agent.FALLBACK_TEXT not in sent


def test_missing_photo_files_are_not_sent(claude, outbox, shop, db):
    from app.models import ProductPhoto

    db.add(ProductPhoto(product_id=shop.id, url="/media/products/does-not-exist.jpg", storage_key="x", position=0))
    db.commit()
    seen = {}

    def show(m):
        return ("tool_use", [tool_use("send_product_photos", {"product_id": shop.id}, 1)])

    def after(m):
        seen["result"] = m[-1]["content"][0]["content"]
        return ("end_turn", [text("It's a solid 21k Cuban chain.")])

    claude.steps = [show, after]
    say("Show me the chain")
    assert not [s for s in outbox.to(CUSTOMER_TG) if s.kind == "photos"]
    assert "describe it in words" in seen["result"].lower()


def test_open_24_7_ignores_business_hours(claude, outbox, shop, db):
    from app.settings_store import set_setting

    set_setting(db, "business_hours", {"open": "09:00", "close": "09:01", "days": []})  # would be closed
    set_setting(db, "open_24_7", True)
    db.commit()
    claude.steps = [lambda m: ("end_turn", [text("Hi! How can I help?")])]
    say("hello")
    sent = [m.text for m in outbox.to(CUSTOMER_TG)]
    assert sent == ["Hi! How can I help?"]  # no after-hours notice
    assert "OPEN 24/7" in str(claude.requests[0]["system"])


def test_localhost_buttons_are_dropped_not_the_message():
    """Telegram rejects localhost links; the owner alert must still go out (without the button)."""
    from app.notifier import TelegramNotifier

    assert TelegramNotifier._markup([[("Open chat", "http://localhost:3000/conversations/4")]]) is None
    kb = TelegramNotifier._markup([[("Open chat", "https://admin.example.com/c/4"), ("Approve", "appr:1:approve")]])
    assert len(kb.inline_keyboard[0]) == 2


def test_rate_limit_explains_how_to_add_a_key(monkeypatch):
    from app.ai import agent as ag

    ag._alerted.clear()
    msg = ag._account_problem(429)
    assert "usage limits" in msg and "Settings → AI keys" in msg

def test_no_handoff_on_a_greeting(claude, outbox, shop, db):
    """Regression: a model handed the chat to a human on 'Hi', silencing the bot."""
    from app.models import Customer

    claude.steps = [lambda m: ("tool_use", [tool_use("handoff_to_human", {"reason": "customer greeted"}, 1)]),
                    lambda m: ("end_turn", [text("Hi! How can I help you today?")])]
    say("Hi")
    c = db.query(Customer).filter_by(telegram_id=CUSTOMER_TG).one()
    db.refresh(c)
    assert not c.ai_paused
    assert outbox.to(CUSTOMER_TG)[-1].text == "Hi! How can I help you today?"


def test_handoff_still_works_for_complaints(claude, outbox, shop, db):
    from app.models import Customer

    claude.steps = [lambda m: ("tool_use", [tool_use("handoff_to_human", {"reason": "complaint"}, 1)]),
                    lambda m: ("end_turn", [text("Sorry about that — a team member will continue shortly.")])]
    say("My chain arrived broken and I want a refund")
    c = db.query(Customer).filter_by(telegram_id=CUSTOMER_TG).one()
    db.refresh(c)
    assert c.ai_paused
