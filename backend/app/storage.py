"""File storage: product photos (compressed with Pillow) and voice notes, kept locally, in Supabase
Storage, S3-compatible storage or Cloudinary."""
from __future__ import annotations

import io
import uuid
from pathlib import Path

from PIL import Image, ImageOps

from .config import get_settings

MAX_SIDE = 1600
MAX_UPLOAD_BYTES = 12 * 1024 * 1024


class ImageError(ValueError):
    pass


def compress(data: bytes) -> bytes:
    if len(data) > MAX_UPLOAD_BYTES:
        raise ImageError("Image is larger than 12 MB")
    try:
        img = Image.open(io.BytesIO(data))
        img = ImageOps.exif_transpose(img)
    except Exception as e:  # noqa: BLE001 - Pillow raises many types
        raise ImageError("That file is not a valid image") from e
    if img.mode not in ("RGB", "L"):
        bg = Image.new("RGB", img.size, (255, 255, 255))
        bg.paste(img, mask=img.split()[-1] if img.mode in ("RGBA", "LA") else None)
        img = bg
    img.thumbnail((MAX_SIDE, MAX_SIDE))
    out = io.BytesIO()
    img.convert("RGB").save(out, "JPEG", quality=82, optimize=True, progressive=True)
    return out.getvalue()


class StorageError(RuntimeError):
    pass


# ---- Supabase Storage (REST API, needs the project's secret key) ----

def _sb_headers(s, content_type: str | None = None) -> dict:
    h = {"apikey": s.supabase_secret_key, "Authorization": f"Bearer {s.supabase_secret_key}"}
    if content_type:
        h["Content-Type"] = content_type
    return h


def _sb_base(s) -> str:
    if not s.supabase_url or not s.supabase_secret_key:
        raise StorageError("Supabase storage needs SUPABASE_URL and SUPABASE_SECRET_KEY in .env")
    return s.supabase_url.rstrip("/") + "/storage/v1"


def supabase_public_url(key: str) -> str:
    s = get_settings()
    return f"{s.supabase_url.rstrip('/')}/storage/v1/object/public/{s.supabase_bucket}/{key}"


def ensure_bucket() -> None:
    """Create the public bucket if it doesn't exist yet (safe to call repeatedly)."""
    import httpx

    s = get_settings()
    base = _sb_base(s)
    r = httpx.get(f"{base}/bucket/{s.supabase_bucket}", headers=_sb_headers(s), timeout=30)
    if r.status_code == 200:
        if not r.json().get("public"):
            httpx.put(f"{base}/bucket/{s.supabase_bucket}", headers=_sb_headers(s, "application/json"),
                      json={"public": True}, timeout=30).raise_for_status()
        return
    r = httpx.post(f"{base}/bucket", headers=_sb_headers(s, "application/json"),
                   json={"id": s.supabase_bucket, "name": s.supabase_bucket, "public": True}, timeout=30)
    if r.status_code not in (200, 201) and "already exists" not in r.text.lower():
        raise StorageError(f"Could not create Supabase bucket: {r.status_code} {r.text[:200]}")


def _sb_put(key: str, data: bytes, content_type: str) -> str:
    import httpx

    s = get_settings()
    url = f"{_sb_base(s)}/object/{s.supabase_bucket}/{key}"
    for attempt in (1, 2):
        r = httpx.post(url, content=data, timeout=60,
                       headers={**_sb_headers(s, content_type), "x-upsert": "true", "cache-control": "31536000"})
        if r.status_code in (200, 201):
            return supabase_public_url(key)
        if attempt == 1 and r.status_code in (400, 404) and "bucket" in r.text.lower():
            ensure_bucket()  # first upload ever: make the bucket, then retry
            continue
        raise StorageError(f"Supabase upload failed: {r.status_code} {r.text[:200]}")
    raise StorageError("Supabase upload failed")


def _sb_delete(key: str) -> None:
    import httpx

    s = get_settings()
    httpx.request("DELETE", f"{_sb_base(s)}/object/{s.supabase_bucket}", headers=_sb_headers(s, "application/json"),
                  json={"prefixes": [key]}, timeout=30)


def save_file(data: bytes, key: str, content_type: str) -> str:
    """Store raw bytes (e.g. a voice note) and return the URL to save in the database."""
    s = get_settings()
    if s.storage_backend == "supabase":
        return _sb_put(key, data, content_type)
    path = Path(s.media_dir) / key
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return f"/media/{key}"


def save_image(data: bytes, folder: str = "products") -> tuple[str, str]:
    """Returns (public_url, storage_key)."""
    s = get_settings()
    jpeg = compress(data)
    key = f"{folder}/{uuid.uuid4().hex}.jpg"
    if s.storage_backend == "supabase":
        return _sb_put(key, jpeg, "image/jpeg"), key
    if s.storage_backend == "s3":
        import boto3

        client = boto3.client("s3", endpoint_url=s.s3_endpoint_url or None, region_name=s.s3_region or None,
                              aws_access_key_id=s.s3_access_key, aws_secret_access_key=s.s3_secret_key)
        client.put_object(Bucket=s.s3_bucket, Key=key, Body=jpeg, ContentType="image/jpeg", ACL="public-read")
        base = s.s3_public_base_url or f"https://{s.s3_bucket}.s3.amazonaws.com"
        return f"{base.rstrip('/')}/{key}", key
    if s.storage_backend == "cloudinary":
        import cloudinary
        import cloudinary.uploader

        cloudinary.config(cloudinary_url=s.cloudinary_url)
        res = cloudinary.uploader.upload(jpeg, folder=folder, resource_type="image")
        return res["secure_url"], res["public_id"]
    path = Path(s.media_dir) / key
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(jpeg)
    return f"/media/{key}", key


def delete_image(key: str | None) -> None:
    if not key:
        return
    s = get_settings()
    try:
        if s.storage_backend == "supabase":
            _sb_delete(key)
        elif s.storage_backend == "s3":
            import boto3

            boto3.client("s3", endpoint_url=s.s3_endpoint_url or None, region_name=s.s3_region or None,
                         aws_access_key_id=s.s3_access_key,
                         aws_secret_access_key=s.s3_secret_key).delete_object(Bucket=s.s3_bucket, Key=key)
        elif s.storage_backend == "cloudinary":
            import cloudinary
            import cloudinary.uploader

            cloudinary.config(cloudinary_url=s.cloudinary_url)
            cloudinary.uploader.destroy(key)
        else:
            (Path(s.media_dir) / key).unlink(missing_ok=True)
    except Exception:  # noqa: BLE001 - deletion is best effort
        pass
