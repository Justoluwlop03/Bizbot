import os

os.environ["DATABASE_URL"] = "sqlite:///:memory:"
os.environ["TELEGRAM_MODE"] = "off"
os.environ["TELEGRAM_BOT_TOKEN"] = ""
os.environ["ANTHROPIC_API_KEY"] = ""
os.environ["OWNER_TELEGRAM_CHAT_ID"] = "999"
os.environ["ENVIRONMENT"] = "test"
os.environ["SECRET_KEY"] = "test-secret-key-test-secret-key-123456"

# Never read the developer's real .env (bot token, API keys) during tests.
from app.config import Settings  # noqa: E402

Settings.model_config["env_file"] = None

import pytest  # noqa: E402

from app.db import Base, SessionLocal, engine  # noqa: E402
from app import notifier  # noqa: E402


@pytest.fixture(autouse=True)
def fresh_db():
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    yield
    Base.metadata.drop_all(engine)


@pytest.fixture
def db():
    s = SessionLocal()
    try:
        yield s
    finally:
        s.close()


@pytest.fixture
def outbox():
    """Replace Telegram sending with an in-memory recorder."""
    rec = notifier.RecordingNotifier()
    notifier.set_notifier(rec)
    yield rec
    notifier.set_notifier(notifier.RecordingNotifier())
