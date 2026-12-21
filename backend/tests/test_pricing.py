from datetime import date, timedelta

import pytest

from app.models import GoldRate, Product
from app.pricing import get_price, round_to

D = date(2026, 12, 18)


def add_rate(db, karat="21k", price=95_000, d=D):
    db.add(GoldRate(date=d, karat=karat, price_per_gram=price))
    db.commit()


def make(db, **kw):
    base = dict(name="Test ring", category="ring", karat="21k", weight_g=4.2, pricing_mode="calculated",
                workmanship_fee=25_000, tags=[])
    base.update(kw)
    p = Product(**base)
    db.add(p)
    db.commit()
    return p


def test_round_to_nearest_500():
    assert round_to(424_249, 500) == 424_000
    assert round_to(424_250, 500) == 424_500
    assert round_to(424_750, 500) == 425_000


def test_calculated_price(db):
    add_rate(db)
    p = make(db)
    q = get_price(db, p.id, D)
    # 4.2 × 95,000 = 399,000 + 25,000 = 424,000
    assert q.available and q.total == 424_000
    assert q.rate_per_gram == 95_000 and q.gold_value == 399_000 and q.workmanship == 25_000
    assert "4.2g" in q.explanation


def test_calculated_rounds(db):
    add_rate(db, price=95_123)
    p = make(db, weight_g=3.33, workmanship_fee=10_000)
    q = get_price(db, p, D)
    # 3.33 × 95,123 = 316,759.59 + 10,000 = 326,759.59 -> 327,000
    assert q.total == 327_000


def test_calculated_missing_rate(db):
    add_rate(db, karat="18k")
    p = make(db)
    q = get_price(db, p, D)
    assert not q.available and q.reason == "rate_missing" and q.total is None


def test_yesterdays_rate_is_not_used(db):
    add_rate(db, d=D - timedelta(days=1))
    q = get_price(db, make(db), D)
    assert q.reason == "rate_missing"


def test_fixed_price(db):
    p = make(db, pricing_mode="fixed", fixed_price=350_200, weight_g=None)
    q = get_price(db, p, D)
    assert q.available and q.total == 350_000 and q.mode == "fixed"


def test_fixed_price_ignores_missing_rates(db):
    q = get_price(db, make(db, pricing_mode="fixed", fixed_price=100_000), D)
    assert q.available and q.total == 100_000


def test_price_on_request_never_quotes(db):
    add_rate(db)
    q = get_price(db, make(db, pricing_mode="on_request", fixed_price=999_000), D)
    assert not q.available and q.total is None and q.reason == "price_on_request"


def test_active_sale(db):
    add_rate(db)
    p = make(db, sale_price=400_000, sale_start=D - timedelta(days=1), sale_end=D + timedelta(days=3))
    q = get_price(db, p, D)
    assert q.sale_active and q.total == 400_000 and q.regular_price == 424_000


def test_sale_not_started_or_expired(db):
    add_rate(db)
    p = make(db, sale_price=400_000, sale_start=D + timedelta(days=1))
    assert get_price(db, p, D).total == 424_000
    p2 = make(db, sale_price=400_000, sale_end=D - timedelta(days=1))
    assert get_price(db, p2, D).total == 424_000


def test_sale_on_fixed_price(db):
    p = make(db, pricing_mode="fixed", fixed_price=200_000, sale_price=180_000)
    q = get_price(db, p, D)
    assert q.sale_active and q.total == 180_000


def test_sale_higher_than_regular_is_ignored(db):
    p = make(db, pricing_mode="fixed", fixed_price=200_000, sale_price=250_000)
    assert get_price(db, p, D).total == 200_000


def test_floor_price_never_exposed(db):
    add_rate(db)
    q = get_price(db, make(db, floor_price=410_000), D).to_dict()
    assert 410_000 not in q.values() and "floor" not in str(q).lower()


def test_unknown_product(db):
    with pytest.raises(ValueError):
        get_price(db, 12345, D)
