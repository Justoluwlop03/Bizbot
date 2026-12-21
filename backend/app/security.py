"""Password hashing, sessions, CSRF tokens, TOTP and field encryption."""
from __future__ import annotations

import base64
import hashlib
import secrets
from datetime import timedelta

import pyotp
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from cryptography.fernet import Fernet, InvalidToken
from sqlalchemy.orm import Session

from .config import get_settings
from .models import AuthSession, User
from .timeutil import as_utc, now_utc

_ph = PasswordHasher()

SESSION_COOKIE = "gs_session"
CSRF_COOKIE = "gs_csrf"
CSRF_HEADER = "x-csrf-token"
SESSION_TTL = timedelta(days=7)
MAX_FAILED = 5
LOCK_MINUTES = 15
MIN_PASSWORD = 10


def hash_password(pw: str) -> str:
    return _ph.hash(pw)


def verify_password(pw: str, hashed: str) -> bool:
    try:
        return _ph.verify(hashed, pw)
    except (VerificationError, InvalidHashError):
        return False


def validate_password_strength(pw: str) -> str | None:
    if len(pw) < MIN_PASSWORD:
        return f"Password must be at least {MIN_PASSWORD} characters."
    if pw.lower() == pw or not any(c.isdigit() for c in pw):
        return "Use upper and lower case letters and at least one number."
    return None


def sha256(s: str) -> str:
    return hashlib.sha256(s.encode()).hexdigest()


def create_session(db: Session, user: User) -> tuple[str, str]:
    token = secrets.token_urlsafe(32)
    csrf = secrets.token_urlsafe(24)
    db.add(AuthSession(id=sha256(token), user_id=user.id, csrf_token=csrf, expires_at=now_utc() + SESSION_TTL))
    return token, csrf


def load_session(db: Session, token: str | None) -> AuthSession | None:
    if not token:
        return None
    s = db.get(AuthSession, sha256(token))
    if s is None or as_utc(s.expires_at) < now_utc() or not s.user.active:
        return None
    return s


def is_locked(user: User) -> bool:
    return bool(user.locked_until and as_utc(user.locked_until) > now_utc())


def register_failure(user: User) -> None:
    user.failed_attempts = (user.failed_attempts or 0) + 1
    if user.failed_attempts >= MAX_FAILED:
        user.locked_until = now_utc() + timedelta(minutes=LOCK_MINUTES)
        user.failed_attempts = 0


def new_totp_secret() -> str:
    return pyotp.random_base32()


def totp_uri(secret: str, email: str, issuer: str) -> str:
    return pyotp.TOTP(secret).provisioning_uri(name=email, issuer_name=issuer)


def verify_totp(secret: str | None, code: str | None) -> bool:
    if not secret or not code:
        return False
    return pyotp.TOTP(secret).verify(code.strip().replace(" ", ""), valid_window=1)


def _fernet() -> Fernet:
    key = hashlib.sha256(("bank-details:" + get_settings().secret_key).encode()).digest()
    return Fernet(base64.urlsafe_b64encode(key))


def encrypt(text: str) -> str:
    return _fernet().encrypt(text.encode()).decode()


def decrypt(token: str) -> str | None:
    try:
        return _fernet().decrypt(token.encode()).decode()
    except (InvalidToken, ValueError):
        return None
