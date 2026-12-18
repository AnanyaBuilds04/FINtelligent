"""Authentication, CSRF, input validation, and security header utilities."""

import hmac
import re
import secrets
from functools import wraps
from typing import Callable

from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError, VerificationError, InvalidHashError
from flask import g, request, session

from app.utils.responses import err

_ph = PasswordHasher(time_cost=3, memory_cost=65536, parallelism=4)

_EMAIL_RE = re.compile(r"^[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}$")
_CONTROL_CHARS_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")


def hash_password(password: str) -> str:
    return _ph.hash(password)


def verify_password(password_hash: str, password: str) -> bool:
    try:
        return _ph.verify(password_hash, password)
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False


def validate_password_strength(password: str) -> str | None:
    if not isinstance(password, str) or len(password) < 8:
        return "Password must be at least 8 characters long."
    if len(password) > 128:
        return "Password must not exceed 128 characters."
    if not re.search(r"[A-Z]", password):
        return "Password must contain at least one uppercase letter."
    if not re.search(r"[a-z]", password):
        return "Password must contain at least one lowercase letter."
    if not re.search(r"\d", password):
        return "Password must contain at least one digit."
    if not re.search(r"[^A-Za-z0-9]", password):
        return "Password must contain at least one special character."
    return None


def validate_email(email: str | None) -> str | None:
    if not email or not isinstance(email, str):
        return "Email is required."
    cleaned = email.strip().lower()
    if len(cleaned) > 255 or not _EMAIL_RE.match(cleaned):
        return "Please enter a valid email address."
    return None


def sanitize_text(value: str | None, max_len: int = 500) -> str:
    if value is None:
        return ""
    cleaned = _CONTROL_CHARS_RE.sub("", str(value)).strip()
    return cleaned[:max_len]


def get_or_create_csrf_token() -> str:
    token = session.get("_csrf_token")
    if not token:
        token = secrets.token_urlsafe(32)
        session["_csrf_token"] = token
    return token


def verify_csrf_token() -> bool:
    session_token = session.get("_csrf_token")
    header_token = request.headers.get("X-CSRF-Token", "")
    if not session_token or not header_token:
        return False
    return hmac.compare_digest(str(session_token), str(header_token))


def login_required(fn: Callable):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        from app.models import User  # local import avoids circular dependency

        user_id = session.get("user_id")
        if not user_id:
            return err("UNAUTHORIZED", "Authentication required. Please log in.", 401)
        user = User.query.filter_by(id=user_id).first()
        if not user:
            session.clear()
            return err("UNAUTHORIZED", "Session is invalid or expired.", 401)
        g.current_user = user
        return fn(*args, **kwargs)

    return wrapper


def record_audit_event(
    event_type: str,
    user_id: int | None = None,
    details: str | None = None,
) -> None:
    from app.extensions import db
    from app.models import AuditLog

    ip_addr = (request.headers.get("X-Forwarded-For", "").split(",")[0].strip() or request.remote_addr or "")[:64]
    ua = sanitize_text(request.headers.get("User-Agent", ""), max_len=255)
    entry = AuditLog(
        user_id=user_id,
        event_type=event_type[:80],
        ip_address=ip_addr or None,
        user_agent=ua or None,
        details=sanitize_text(details, max_len=500) if details else None,
    )
    db.session.add(entry)
    db.session.commit()
