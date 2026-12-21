from fastapi.testclient import TestClient

from app.main import app

OWNER = {"name": "Ada Owner", "email": "owner@example.com", "password": "Golden-Secret-2026"}


def owner_client() -> TestClient:
    c = TestClient(app)
    r = c.post("/api/auth/setup", json=OWNER)
    assert r.status_code == 200, r.text
    c.headers["x-csrf-token"] = r.json()["csrf"]
    return c


def login(c: TestClient, email: str, password: str, **extra):
    r = c.post("/api/auth/login", json={"email": email, "password": password, **extra})
    if r.status_code == 200 and "csrf" in r.json():
        c.headers["x-csrf-token"] = r.json()["csrf"]
    return r
