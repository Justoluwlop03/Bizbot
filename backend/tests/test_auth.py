import re

import pyotp
from fastapi.testclient import TestClient

from app.main import app
from tests.helpers import OWNER, login, owner_client


def test_setup_only_once_and_no_default_password():
    c = TestClient(app)
    assert c.get("/api/auth/status").json()["setup_required"] is True
    r = c.post("/api/auth/setup", json={**OWNER, "password": "short"})
    assert r.status_code == 422
    owner_client()
    r = TestClient(app).post("/api/auth/setup", json={**OWNER, "email": "x@example.com"})
    assert r.status_code == 409


def test_session_cookie_is_httponly():
    c = TestClient(app)
    r = c.post("/api/auth/setup", json=OWNER)
    cookies = r.headers.get_list("set-cookie")
    session = next(h for h in cookies if h.startswith("gs_session="))
    assert "HttpOnly" in session and "SameSite=lax" in session


def test_csrf_required_for_writes():
    c = owner_client()
    del c.headers["x-csrf-token"]
    r = c.put("/api/settings", json={"values": {"bot_name": "Bola"}})
    assert r.status_code == 403
    c.headers["x-csrf-token"] = "wrong"
    assert c.put("/api/settings", json={"values": {"bot_name": "Bola"}}).status_code == 403


def test_lockout_after_five_failures():
    owner_client()
    c = TestClient(app)
    for _ in range(4):
        assert login(c, OWNER["email"], "Wrong-Password-1").status_code == 401
    assert login(c, OWNER["email"], "Wrong-Password-1").status_code == 423
    # Even the right password is refused while locked
    assert login(c, OWNER["email"], OWNER["password"]).status_code == 423


def test_wrong_email_is_generic():
    owner_client()
    r = login(TestClient(app), "nobody@example.com", "whatever-Pass1")
    assert r.status_code == 401 and r.json()["detail"] == "Wrong email or password"


def test_staff_permissions():
    o = owner_client()
    r = o.post("/api/users", json={"name": "Staff", "email": "staff@example.com", "password": "Staff-Password-1"})
    assert r.status_code == 200
    s = TestClient(app)
    assert login(s, "staff@example.com", "Staff-Password-1").status_code == 200
    assert s.get("/api/products").status_code == 200
    assert s.get("/api/conversations").status_code == 200
    assert s.get("/api/orders").status_code == 200
    assert s.get("/api/settings/bank").status_code == 403
    assert s.put("/api/settings", json={"values": {"max_discount_pct": 20}}).status_code == 403
    assert s.post("/api/knowledge/faqs", json={"question": "q?", "answer": "a"}).status_code == 403
    assert s.get("/api/users").status_code == 403
    assert s.get("/api/approvals").status_code == 403


def test_two_factor_login():
    c = owner_client()
    secret = c.post("/api/auth/2fa/setup").json()["secret"]
    assert c.post("/api/auth/2fa/enable", json={"code": "000000"}).status_code == 400
    assert c.post("/api/auth/2fa/enable", json={"code": pyotp.TOTP(secret).now()}).status_code == 200
    n = TestClient(app)
    r = login(n, OWNER["email"], OWNER["password"])
    assert r.status_code == 200 and r.json() == {"need_totp": True}
    assert login(n, OWNER["email"], OWNER["password"], totp="123456").status_code == 401
    r = login(n, OWNER["email"], OWNER["password"], totp=pyotp.TOTP(secret).now())
    assert r.status_code == 200 and r.json()["user"]["totp_enabled"] is True


def test_password_reset_link(outbox):
    owner_client()
    c = TestClient(app)
    assert c.post("/api/auth/forgot", json={"email": OWNER["email"]}).status_code == 200
    token = re.search(r"token=([\w-]+)", outbox.to(999)[-1].text).group(1)
    assert c.post("/api/auth/reset", json={"token": token, "password": "weak"}).status_code == 422
    assert c.post("/api/auth/reset", json={"token": token, "password": "Brand-New-Pass-9"}).status_code == 200
    assert c.post("/api/auth/reset", json={"token": token, "password": "Brand-New-Pass-9"}).status_code == 400
    assert login(c, OWNER["email"], "Brand-New-Pass-9").status_code == 200


def test_audit_log_records_settings_change():
    c = owner_client()
    c.put("/api/settings", json={"values": {"max_discount_pct": 5}})
    entries = c.get("/api/audit").json()
    e = next(x for x in entries if x["action"] == "setting_change")
    assert e["entity_id"] == "max_discount_pct" and e["old"] == 3.0 and e["new"] == 5.0
