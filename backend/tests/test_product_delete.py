"""Products can be deleted for good (owner only); past orders keep their item details."""
from fastapi.testclient import TestClient

from app.main import app
from app.models import AuditLog, Customer, CustomerInterest, Order, OrderItem, Product, ProductPhoto
from tests.helpers import login, owner_client

ITEM = {"name": "Test Chain", "category": "chains", "karat": "18k", "pricing_mode": "fixed", "fixed_price": 500000}


def _make(c, **kw):
    r = c.post("/api/products", json={**ITEM, **kw})
    assert r.status_code == 200, r.text
    return r.json()["id"]


def test_owner_deletes_product_orders_keep_items(db):
    c = owner_client()
    pid = _make(c)
    cust = Customer(telegram_id=555, name="Bola")
    db.add(cust)
    db.flush()
    db.add(ProductPhoto(product_id=pid, url="/media/x.jpg", storage_key=None, position=0))
    db.add(CustomerInterest(customer_id=cust.id, product_id=pid))
    order = Order(customer_id=cust.id, subtotal=500000, total=500000)
    db.add(order)
    db.flush()
    db.add(OrderItem(order_id=order.id, product_id=pid, name="Test Chain", quantity=1, unit_price=500000))
    db.commit()

    r = c.delete(f"/api/products/{pid}")
    assert r.status_code == 200 and r.json() == {"deleted": 1}
    db.expire_all()
    assert db.get(Product, pid) is None
    assert db.query(ProductPhoto).filter_by(product_id=pid).count() == 0
    assert db.query(CustomerInterest).count() == 0
    item = db.query(OrderItem).one()
    assert item.product_id is None and item.name == "Test Chain" and item.unit_price == 500000
    assert db.query(AuditLog).filter_by(action="product_delete").count() == 1
    assert c.get(f"/api/products/{pid}").status_code == 404
    assert c.delete(f"/api/products/{pid}").status_code == 404


def test_bulk_delete_and_staff_blocked(db):
    o = owner_client()
    ids = [_make(o, name=f"P{i}") for i in range(3)]
    o.post("/api/users", json={"name": "Staff", "email": "staff@example.com", "password": "Staff-Password-1"})
    s = TestClient(app)
    assert login(s, "staff@example.com", "Staff-Password-1").status_code == 200
    assert s.delete(f"/api/products/{ids[0]}").status_code == 403
    assert s.post("/api/products/bulk-delete", json={"ids": ids}).status_code == 403

    r = o.post("/api/products/bulk-delete", json={"ids": ids[:2]})
    assert r.json() == {"deleted": 2}
    db.expire_all()
    assert [p.id for p in db.query(Product).all()] == [ids[2]]
