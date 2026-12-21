"""Keep-awake: free hosts sleep after 15 idle minutes, so the backend pings its own public URL."""
from app import scheduler
from app.config import Settings
from tests.helpers import owner_client  # noqa: F401  (loads the app)
from fastapi.testclient import TestClient
from app.main import app


def _s(**kw):
    return Settings(_env_file=None, **kw)


def test_off_locally_on_render(monkeypatch):
    monkeypatch.delenv("RENDER", raising=False)
    monkeypatch.delenv("RENDER_EXTERNAL_URL", raising=False)
    assert _s().keep_awake_url is None                                    # laptop: off
    assert _s(public_base_url="https://api.shop.com").keep_awake_url is None  # not asked, not on Render
    assert _s(keep_awake=True, public_base_url="https://api.shop.com/").keep_awake_url == "https://api.shop.com/api/health"
    assert _s(keep_awake=True).keep_awake_url is None                     # localhost can't be pinged usefully

    monkeypatch.setenv("RENDER", "true")
    monkeypatch.setenv("RENDER_EXTERNAL_URL", "https://bizbot.onrender.com")
    assert _s().keep_awake_url == "https://bizbot.onrender.com/api/health"  # auto-on, uses Render's URL
    assert _s(keep_awake=False).keep_awake_url is None                    # can be switched off


def test_ping_job_never_raises(monkeypatch):
    monkeypatch.setattr(scheduler, "get_settings", lambda: _s(keep_awake=True, public_base_url="https://127.0.0.2.invalid"))
    scheduler.job_keep_awake()  # bad host: logs a warning, doesn't crash


def test_health_answers_head_for_uptime_monitors():
    c = TestClient(app)
    assert c.get("/api/health").json()["ok"] is True
    assert c.head("/api/health").status_code == 200


def test_render_url_replaces_localhost_public_url(monkeypatch):
    monkeypatch.setenv("RENDER_EXTERNAL_URL", "https://bizbot-drtb.onrender.com")
    assert _s().public_base_url == "https://bizbot-drtb.onrender.com"            # leftover localhost fixed
    assert _s(public_base_url="https://api.shop.com").public_base_url == "https://api.shop.com"  # real value kept
    monkeypatch.delenv("RENDER_EXTERNAL_URL")
    assert _s().public_base_url == "http://localhost:8000"                       # laptop unchanged
