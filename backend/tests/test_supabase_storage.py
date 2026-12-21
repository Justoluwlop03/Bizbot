"""Supabase Storage backend: uploads go to the project's public bucket; failures never break chats."""
import io

import httpx
import pytest
from PIL import Image

from app import storage, voice
from app.config import get_settings


class FakeSupabase:
    def __init__(self):
        self.objects: dict[str, bytes] = {}
        self.bucket = False
        self.fail = False

    def handler(self, request: httpx.Request) -> httpx.Response:
        assert request.headers["apikey"] == "sb_secret_test"
        path = request.url.path
        if self.fail:
            return httpx.Response(500, text="boom")
        if path == "/storage/v1/bucket" and request.method == "POST":
            self.bucket = True
            return httpx.Response(200, json={"name": "media"})
        if path.startswith("/storage/v1/bucket/"):
            return httpx.Response(200, json={"public": True}) if self.bucket else httpx.Response(404, text="Bucket not found")
        if path.startswith("/storage/v1/object/media/") and request.method == "POST":
            if not self.bucket:
                return httpx.Response(404, text='{"error":"Bucket not found"}')
            self.objects[path.removeprefix("/storage/v1/object/media/")] = request.content
            return httpx.Response(200, json={"Key": path})
        if path == "/storage/v1/object/media" and request.method == "DELETE":
            import json
            for k in json.loads(request.content)["prefixes"]:
                self.objects.pop(k, None)
            return httpx.Response(200, json=[])
        return httpx.Response(404)


@pytest.fixture
def sb(monkeypatch, tmp_path):
    monkeypatch.setenv("STORAGE_BACKEND", "supabase")
    monkeypatch.setenv("SUPABASE_URL", "https://proj.supabase.co")
    monkeypatch.setenv("SUPABASE_SECRET_KEY", "sb_secret_test")
    monkeypatch.setenv("MEDIA_DIR", str(tmp_path))
    get_settings.cache_clear()
    fake = FakeSupabase()
    transport = httpx.MockTransport(fake.handler)
    real = httpx.Client

    def call(method, url, **kw):
        with real(transport=transport) as c:
            return c.request(method, url, **kw)

    monkeypatch.setattr(httpx, "get", lambda url, **kw: call("GET", url, **kw))
    monkeypatch.setattr(httpx, "post", lambda url, **kw: call("POST", url, **kw))
    monkeypatch.setattr(httpx, "put", lambda url, **kw: call("PUT", url, **kw))
    monkeypatch.setattr(httpx, "request", lambda method, url, **kw: call(method, url, **kw))
    yield fake
    get_settings.cache_clear()


def _jpeg() -> bytes:
    b = io.BytesIO()
    Image.new("RGB", (40, 40), "gold").save(b, "JPEG")
    return b.getvalue()


def test_photo_upload_creates_bucket_and_returns_public_url(sb):
    url, key = storage.save_image(_jpeg())
    assert sb.bucket and key in sb.objects
    assert url == f"https://proj.supabase.co/storage/v1/object/public/media/{key}"
    storage.delete_image(key)
    assert key not in sb.objects


def test_voice_goes_to_supabase_and_falls_back_to_disk(sb, tmp_path):
    url = voice.save_audio(b"OggS-test")
    assert url.startswith("https://proj.supabase.co/storage/v1/object/public/media/voice/")
    sb.fail = True
    url = voice.save_audio(b"OggS-test")           # storage down: chat still works, file kept locally
    assert url.startswith("/media/voice/") and (tmp_path / url.removeprefix("/media/")).is_file()


def test_photo_upload_error_is_clear(sb):
    sb.fail = True
    with pytest.raises(storage.StorageError):
        storage.save_image(_jpeg())
