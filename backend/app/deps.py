"""FastAPI dependencies: current user, roles, CSRF."""
import hmac

from fastapi import Depends, HTTPException, Request
from sqlalchemy.orm import Session

from .db import get_db
from .models import Role, User
from .security import CSRF_HEADER, SESSION_COOKIE, load_session

SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}


def current_user(request: Request, db: Session = Depends(get_db)) -> User:
    sess = load_session(db, request.cookies.get(SESSION_COOKIE))
    if sess is None:
        raise HTTPException(401, "Not signed in")
    if request.method not in SAFE_METHODS:
        sent = request.headers.get(CSRF_HEADER, "")
        if not sent or not hmac.compare_digest(sent, sess.csrf_token):
            raise HTTPException(403, "CSRF check failed — refresh the page and try again")
    request.state.user = sess.user
    return sess.user


def owner_only(user: User = Depends(current_user)) -> User:
    if user.role != Role.owner.value:
        raise HTTPException(403, "Only the owner can do this")
    return user
