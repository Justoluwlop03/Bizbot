"""Regression: general questions like 'what do you have in stock?' used to find nothing."""
import pytest

from app.ai.tools import SearchProductsIn, ToolContext, t_search_products
from app.models import Customer, Product
from tests.test_flow import shop  # noqa: F401 (fixture: one 21k Cuban chain with today's rate)


@pytest.fixture
def ctx(db, shop):  # noqa: F811
    db.add(Product(name="Solitaire Ring", category="ring", karat="18k", pricing_mode="fixed", fixed_price=300_000,
                   stock_qty=1, in_stock=True))
    c = Customer(telegram_id=1, notes=[])
    db.add(c)
    db.commit()
    return ToolContext(db=db, customer=c, is_test=True)


def names(ctx, **kw):
    return sorted(x["name"] for x in t_search_products(ctx, SearchProductsIn(**kw))["results"])


@pytest.mark.parametrize("q", ["", "in stock", "gold jewellery", "available items", "all products", "what do you have"])
def test_general_questions_list_everything(ctx, q):
    assert names(ctx, query=q) == ["Cuban Link Chain", "Solitaire Ring"]


def test_specific_searches(ctx):
    assert names(ctx, query="chains") == ["Cuban Link Chain"]
    assert names(ctx, query="21k chain") == ["Cuban Link Chain"]
    assert names(ctx, category="Rings") == ["Solitaire Ring"]
    assert names(ctx, karat="18") == ["Solitaire Ring"]


def test_no_match_offers_alternatives_not_empty_shop(ctx):
    r = t_search_products(ctx, SearchProductsIn(query="bracelet"))
    assert r["count"] == 2 and r["total_in_stock"] == 2
    assert "alternatives" in r["note"] and "no items in stock at all" not in r["note"]
