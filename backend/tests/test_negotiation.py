"""Negotiation: concede in steps, never below the floor, reductions only for full payment."""
from app.models import Customer
from app.services import negotiation, orders
from tests.test_flow import claude, shop  # noqa: F401  (Cuban chain: ₦424,000 today, floor ₦405,000)


def ev(db, p, offer=None, counters=0, full=True):
    return negotiation.evaluate(db, p, offer, counters, full)


def test_concedes_in_steps_down_to_floor(db, shop):  # noqa: F811
    r1 = ev(db, shop)
    assert r1["verdict"] == "counter" and r1["counter_price"] == 416_500 and not r1["is_best_price"]
    r2 = ev(db, shop, 380_000, counters=1)
    assert r2["verdict"] == "counter" and r2["counter_price"] == 410_000
    r3 = ev(db, shop, 380_000, counters=2)
    assert r3["counter_price"] == 405_000 and r3["is_best_price"]
    r4 = ev(db, shop, 380_000, counters=3)
    assert r4["verdict"] == "best_price_already_given" and r4["best_price"] == 405_000


def test_accepts_reasonable_offers(db, shop):  # noqa: F811
    assert ev(db, shop, 420_000)["agreed_price"] == 420_000          # above first counter
    assert ev(db, shop, 406_000, counters=3)["verdict"] == "accept"   # at/above floor after best price given
    assert ev(db, shop, 500_000)["agreed_price"] == 424_000           # never charge above today's price


def test_never_reveals_or_breaks_floor(db, shop):  # noqa: F811
    r = ev(db, shop, 300_000)
    assert r["verdict"] == "counter" and r["counter_price"] > 300_000
    assert "floor" not in str(r).lower()


def test_part_payment_gets_no_reduction(db, shop):  # noqa: F811
    assert ev(db, shop, 410_000, full=False)["verdict"] == "full_payment_needed"


def test_order_uses_agreed_price_and_rejects_below_floor(db, shop):  # noqa: F811
    c = Customer(telegram_id=77, notes=[])
    db.add(c)
    db.flush()
    o = orders.create_order(db, c, [{"product_id": shop.id, "agreed_unit_price": 410_000}], "pickup", None)
    assert o.subtotal == 424_000 and o.discount == 14_000 and o.total == 410_000
    try:
        orders.create_order(db, c, [{"product_id": shop.id, "agreed_unit_price": 400_000}], "pickup", None)
        raise AssertionError("should refuse a price below the floor")
    except orders.OrderError as e:
        assert "405" not in str(e)  # the floor is never leaked to the AI


def test_no_floor_uses_max_discount(db, shop):  # noqa: F811
    from app.settings_store import set_setting

    shop.floor_price = None
    set_setting(db, "max_discount_pct", 3.0)
    db.commit()
    price, lowest = negotiation.limits(db, shop)
    assert price == 424_000 and lowest == 411_500  # 424,000 − 3% = 411,280 → rounded up to ₦500


def test_premature_best_price_claims_are_removed():
    from app.ai.agent import drop_final_price_claims as d

    assert d("I can do ₦642,500 if you pay in full. That's the lowest I can go. Deal?") == \
        "I can do ₦642,500 if you pay in full. Deal?"
    assert d("Our best seller is the Cuban chain.") == "Our best seller is the Cuban chain."


def test_second_no_marks_customer_lost(claude, outbox, shop, db):  # noqa: F811
    from tests.test_flow import CUSTOMER_TG, say, text

    claude.steps = [lambda m: ("end_turn", [text("Okay! May I ask what changed?")]),
                    lambda m: ("end_turn", [text("No problem, I'm here whenever you need anything.")])]
    say("I'm not interested anymore")
    c = db.query(Customer).filter_by(telegram_id=CUSTOMER_TG).one()
    db.refresh(c)
    assert c.stage != "lost"
    assert "Don't give up yet" in str(claude.requests[0]["system"])  # first no: one tailored attempt
    say("No thanks, really")
    db.refresh(c)
    assert c.stage == "lost"
    assert "do NOT ask questions" in str(claude.requests[1]["system"])  # second no: accept gracefully
