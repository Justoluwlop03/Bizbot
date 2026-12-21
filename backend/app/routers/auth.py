"""Login, first-run setup, password reset, 2FA and user management."""
import logging
import secrets
import smtplib
from datetime import timedelta
from email.message import EmailMessage

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy.orm import Session

from ..audit import audit
from ..config import get_settings
from ..db import get_db
from ..deps import current_user, owner_only
from ..models import AuthSession, PasswordReset, Role, User
from ..notifier import notify_owner
from ..security import (
    CSRF_COOKIE,
    SESSION_COOKIE,
    SESSION_TTL,
    create_session,
    hash_password,
    is_locked,
    load_session,
    new_totp_secret,
    register_failure,
    sha256,
    totp_uri,
    validate_password_strength,
    verify_password,
    verify_totp,
)
from ..settings_store import get_setting
from ..timeutil import as_utc, now_utc

log = logging.getLogger(__name__)
router = APIRouter(prefix="/api/auth", tags=["auth"])
users_router = APIRouter(prefix="/api/users", tags=["users"])


def user_out(u: User) -> dict:
    return {"id": u.id, "name": u.name, "email": u.email, "role": u.role, "totp_enabled": u.totp_enabled,
            "active": u.active, "last_login": u.last_login.isoformat() if u.last_login else None}


def _set_cookies(resp: Response, token: str, csrf: str) -> None:
    secure = get_settings().is_production
    max_age = int(SESSION_TTL.total_seconds())
    resp.set_cookie(SESSION_COOKIE, token, max_age=max_age, httponly=True, secure=secure, samesite="lax", path="/")
    resp.set_cookie(CSRF_COOKIE, csrf, max_age=max_age, httponly=False, secure=secure, samesite="lax", path="/")


class SetupIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    email: EmailStr
    password: str


class LoginIn(BaseModel):
    email: EmailStr
    password: str
    totp: str | None = None


@router.get("/status")
def status(request: Request, db: Session = Depends(get_db)):
    setup_required = db.query(User).count() == 0
    sess = load_session(db, request.cookies.get(SESSION_COOKIE))
    return {
        "setup_required": setup_required,
        "user": user_out(sess.user) if sess else None,
        "csrf": sess.csrf_token if sess else None,
        "business_name": get_setting(db, "business_name"),
    }


@router.post("/setup")
def setup(data: SetupIn, response: Response, db: Session = Depends(get_db)):
    if db.query(User).count() > 0:
        raise HTTPException(409, "Setup has already been completed")
    if err := validate_password_strength(data.password):
        raise HTTPException(422, err)
    u = User(name=data.name, email=data.email.lower(), password_hash=hash_password(data.password), role=Role.owner.value,
             last_login=now_utc())
    db.add(u)
    db.flush()
    token, csrf = create_session(db, u)
    audit(db, u.email, "setup", "user", u.id, None, {"email": u.email, "role": u.role})
    db.commit()
    _set_cookies(response, token, csrf)
    return {"user": user_out(u), "csrf": csrf, "recommend_2fa": True}


@router.post("/login")
def login(data: LoginIn, response: Response, db: Session = Depends(get_db)):
    generic = HTTPException(401, "Wrong email or password")
    u = db.query(User).filter(User.email == data.email.lower()).one_or_none()
    if u is None or not u.active:
        verify_password(data.password, hash_password("timing-equaliser"))
        raise generic
    if is_locked(u):
        mins = max(1, int((as_utc(u.locked_until) - now_utc()).total_seconds() // 60) + 1)
        raise HTTPException(423, f"Too many failed attempts. Try again in {mins} minute(s).")
    if not verify_password(data.password, u.password_hash):
        register_failure(u)
        db.commit()
        if is_locked(u):
            raise HTTPException(423, "Too many failed attempts. Account locked for 15 minutes.")
        raise generic
    if u.totp_enabled:
        if not data.totp:
            return {"need_totp": True}
        if not verify_totp(u.totp_secret, data.totp):
            register_failure(u)
            db.commit()
            raise HTTPException(401, "Invalid authentication code")
    u.failed_attempts = 0
    u.locked_until = None
    u.last_login = now_utc()
    token, csrf = create_session(db, u)
    db.commit()
    _set_cookies(response, token, csrf)
    return {"user": user_out(u), "csrf": csrf, "recommend_2fa": not u.totp_enabled}


@router.post("/logout")
def logout(request: Request, response: Response, db: Session = Depends(get_db)):
    token = request.cookies.get(SESSION_COOKIE)
    if token:
        db.query(AuthSession).filter(AuthSession.id == sha256(token)).delete()
        db.commit()
    response.delete_cookie(SESSION_COOKIE, path="/")
    response.delete_cookie(CSRF_COOKIE, path="/")
    return {"ok": True}


@router.get("/me")
def me(user: User = Depends(current_user)):
    return user_out(user)


class ForgotIn(BaseModel):
    email: EmailStr


def _send_email(to: str, subject: str, body: str) -> bool:
    s = get_settings()
    if not s.smtp_host:
        return False
    msg = EmailMessage()
    msg["From"] = s.smtp_from or s.smtp_user
    msg["To"] = to
    msg["Subject"] = subject
    msg.set_content(body)
    try:
        with smtplib.SMTP(s.smtp_host, s.smtp_port, timeout=20) as smtp:
            smtp.starttls()
            if s.smtp_user:
                smtp.login(s.smtp_user, s.smtp_password)
            smtp.send_message(msg)
        return True
    except Exception:
        log.exception("Failed to send reset email")
        return False


@router.post("/forgot")
def forgot(data: ForgotIn, db: Session = Depends(get_db)):
    u = db.query(User).filter(User.email == data.email.lower(), User.active.is_(True)).one_or_none()
    if u:
        token = secrets.token_urlsafe(32)
        db.add(PasswordReset(user_id=u.id, token_hash=sha256(token), expires_at=now_utc() + timedelta(hours=1)))
        db.commit()
        link = f"{get_settings().admin_base_url}/reset?token={token}"
        body = f"Hi {u.name},\n\nReset your password with this link (valid for 1 hour):\n{link}\n\nIf you didn't ask for this, ignore this message."
        sent = _send_email(u.email, "Reset your password", body)
        if not sent and u.role == Role.owner.value:
            notify_owner(f"🔐 Password reset requested for {u.email}.\nLink (valid 1 hour): {link}")
        elif not sent:
            log.warning("Password reset link for %s (no SMTP configured): %s", u.email, link)
    return {"ok": True, "message": "If that account exists, a reset link has been sent."}


class ResetIn(BaseModel):
    token: str
    password: str


@router.post("/reset")
def reset(data: ResetIn, db: Session = Depends(get_db)):
    pr = db.query(PasswordReset).filter(PasswordReset.token_hash == sha256(data.token)).one_or_none()
    if pr is None or pr.used or as_utc(pr.expires_at) < now_utc():
        raise HTTPException(400, "This reset link is invalid or has expired")
    if err := validate_password_strength(data.password):
        raise HTTPException(422, err)
    u = db.get(User, pr.user_id)
    u.password_hash = hash_password(data.password)
    u.failed_attempts = 0
    u.locked_until = None
    pr.used = True
    db.query(AuthSession).filter(AuthSession.user_id == u.id).delete()
    audit(db, u.email, "password_reset", "user", u.id)
    db.commit()
    return {"ok": True}


class ChangePasswordIn(BaseModel):
    current_password: str
    new_password: str


@router.post("/password")
def change_password(data: ChangePasswordIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    u = db.merge(user)
    if not verify_password(data.current_password, u.password_hash):
        raise HTTPException(400, "Current password is wrong")
    if err := validate_password_strength(data.new_password):
        raise HTTPException(422, err)
    u.password_hash = hash_password(data.new_password)
    audit(db, u.email, "password_change", "user", u.id)
    db.commit()
    return {"ok": True}


@router.post("/2fa/setup")
def twofa_setup(user: User = Depends(current_user), db: Session = Depends(get_db)):
    u = db.merge(user)
    if u.totp_enabled:
        raise HTTPException(400, "Two-factor login is already on")
    u.totp_secret = new_totp_secret()
    db.commit()
    return {"secret": u.totp_secret, "uri": totp_uri(u.totp_secret, u.email, get_setting(db, "business_name") or "Gold Seller")}


class CodeIn(BaseModel):
    code: str


@router.post("/2fa/enable")
def twofa_enable(data: CodeIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    u = db.merge(user)
    if not verify_totp(u.totp_secret, data.code):
        raise HTTPException(400, "That code is not correct. Check your phone's clock and try again.")
    u.totp_enabled = True
    audit(db, u.email, "2fa_enabled", "user", u.id)
    db.commit()
    return {"ok": True}


@router.post("/2fa/disable")
def twofa_disable(data: CodeIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    u = db.merge(user)
    if not verify_totp(u.totp_secret, data.code):
        raise HTTPException(400, "That code is not correct")
    u.totp_enabled = False
    u.totp_secret = None
    audit(db, u.email, "2fa_disabled", "user", u.id)
    db.commit()
    return {"ok": True}


# ---- user management (owner only) -------------------------------------------------

class UserIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    email: EmailStr
    password: str
    role: Role = Role.staff


class UserPatch(BaseModel):
    name: str | None = None
    role: Role | None = None
    active: bool | None = None
    password: str | None = None


@users_router.get("")
def list_users(_: User = Depends(owner_only), db: Session = Depends(get_db)):
    return [user_out(u) for u in db.query(User).order_by(User.id).all()]


@users_router.post("")
def create_user(data: UserIn, owner: User = Depends(owner_only), db: Session = Depends(get_db)):
    if db.query(User).filter(User.email == data.email.lower()).count():
        raise HTTPException(409, "A user with that email already exists")
    if err := validate_password_strength(data.password):
        raise HTTPException(422, err)
    u = User(name=data.name, email=data.email.lower(), password_hash=hash_password(data.password), role=data.role.value)
    db.add(u)
    db.flush()
    audit(db, owner.email, "user_create", "user", u.id, None, {"email": u.email, "role": u.role})
    db.commit()
    return user_out(u)


@users_router.patch("/{user_id}")
def update_user(user_id: int, data: UserPatch, owner: User = Depends(owner_only), db: Session = Depends(get_db)):
    u = db.get(User, user_id)
    if u is None:
        raise HTTPException(404, "User not found")
    if u.id == owner.id and (data.role == Role.staff or data.active is False):
        raise HTTPException(400, "You can't demote or deactivate yourself")
    old = user_out(u)
    if data.name is not None:
        u.name = data.name
    if data.role is not None:
        u.role = data.role.value
    if data.active is not None:
        u.active = data.active
        if not data.active:
            db.query(AuthSession).filter(AuthSession.user_id == u.id).delete()
    if data.password:
        if err := validate_password_strength(data.password):
            raise HTTPException(422, err)
        u.password_hash = hash_password(data.password)
    audit(db, owner.email, "user_update", "user", u.id, old, user_out(u))
    db.commit()
    return user_out(u)
