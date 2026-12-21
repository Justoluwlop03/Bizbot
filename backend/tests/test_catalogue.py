"""Customer PDF catalogue: built from live products, grouped by category, downloadable from the dashboard."""
from app.catalogue import _category_title, build_catalogue
from app.models import GoldRate, Product
from app.timeutil import today
from tests.helpers import owner_client


def _shop(db):
    db.add(GoldRate(date=today(), karat="21k", price_per_gram=95_000))
    db.add_all([
        Product(name="Cuban Chain", category="chain", karat="21k", weight_g=10, pricing_mode="calculated",
                workmanship_fee=30_000, floor_price=900_000, in_stock=True, public_description="Solid link"),
        Product(name="Solitaire", category="ring", karat="18k", pricing_mode="fixed", fixed_price=500_000, in_stock=True),
        Product(name="Bridal Set", category="set", karat="22k", pricing_mode="on_request", in_stock=True),
        Product(name="Old Bangle", category="bangle", karat="21k", weight_g=5, pricing_mode="calculated", in_stock=False),
        Product(name="Archived", category="ring", karat="18k", pricing_mode="fixed", fixed_price=1, archived=True),
    ])
    db.commit()


def test_catalogue_pdf_download(db):
    _shop(db)
    c = owner_client()
    r = c.get("/api/products/catalogue.pdf")
    assert r.status_code == 200
    assert r.headers["content-type"] == "application/pdf"
    assert r.headers["content-disposition"].startswith('attachment; filename="catalogue-')
    assert r.content.startswith(b"%PDF") and len(r.content) > 2000
    assert c.get("/api/products/catalogue.pdf?sold_out=true").status_code == 200


def test_catalogue_builds_with_no_products(db):
    assert build_catalogue(db).startswith(b"%PDF")


def test_category_titles():
    assert _category_title("ring") == "Rings"
    assert _category_title("earrings") == "Earrings"
    assert _category_title("nose_pin") == "Nose Pin"
    assert _category_title("") == "Other"
