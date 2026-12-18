"""Authentication, profile, and account management endpoints."""

from datetime import datetime, timedelta, timezone

from flask import current_app, g, request, session
from flask_limiter.util import get_remote_address

from app.extensions import db, limiter
from app.models import User
from app.utils.responses import err, ok
from app.utils.security import (
    get_or_create_csrf_token,
    hash_password,
    login_required,
    record_audit_event,
    sanitize_text,
    validate_email,
    validate_password_strength,
    verify_password,
)
from flask import Blueprint

auth_bp = Blueprint("auth", __name__, url_prefix="/api/v1/auth")


@auth_bp.get("/csrf")
def get_csrf():
    token = get_or_create_csrf_token()
    return ok({"csrf_token": token})


@auth_bp.post("/register")
@limiter.limit("10 per minute", key_func=get_remote_address)
def register():
    data = request.get_json(silent=True) or {}
    full_name = sanitize_text(data.get("full_name"), max_len=120)
    email = (data.get("email") or "").strip().lower()
    password = data.get("password") or ""
    state = sanitize_text(data.get("state"), max_len=80) or None

    fields: dict[str, str] = {}
    if len(full_name) < 2:
        fields["full_name"] = "Full name must be at least 2 characters."
    email_err = validate_email(email)
    if email_err:
        fields["email"] = email_err
    pw_err = validate_password_strength(password)
    if pw_err:
        fields["password"] = pw_err
    if fields:
        return err("VALIDATION_ERROR", "Please fix the highlighted fields.", 400, fields)

    if User.query.filter_by(email=email).first():
        return err(
            "EMAIL_EXISTS",
            "An account with this email already exists.",
            409,
            {"email": "This email is already registered."},
        )

    user = User(
        full_name=full_name,
        email=email,
        password_hash=hash_password(password),
        currency="INR",
        locale="en-IN",
        state=state,
    )
    db.session.add(user)
    db.session.commit()

    session.clear()
    session.permanent = True
    session["user_id"] = user.id
    csrf_token = get_or_create_csrf_token()
    record_audit_event("USER_REGISTERED", user_id=user.id)

    return ok({"user": user.to_dict(), "csrf_token": csrf_token}, 201)


@auth_bp.post("/login")
@limiter.limit("10 per minute", key_func=get_remote_address)
def login():
    data = request.get_json(silent=True) or {}
    email = (data.get("email") or "").strip().lower()
    password = data.get("password") or ""

    if not email or not password:
        return err("VALIDATION_ERROR", "Email and password are required.", 400)

    user = User.query.filter_by(email=email).first()
    now = datetime.now(timezone.utc).replace(tzinfo=None)

    if user and user.locked_until and user.locked_until > now:
        wait_mins = max(1, int((user.locked_until - now).total_seconds() // 60) + 1)
        record_audit_event("LOGIN_LOCKED", user_id=user.id, details="Account temporarily locked.")
        return err(
            "ACCOUNT_LOCKED",
            f"Too many failed login attempts. Try again in {wait_mins} minute(s).",
            429,
        )

    if not user or not verify_password(user.password_hash, password):
        if user:
            user.failed_login_attempts = (user.failed_login_attempts or 0) + 1
            max_failures = current_app.config.get("LOGIN_MAX_FAILURES", 5)
            if user.failed_login_attempts >= max_failures:
                lock_mins = current_app.config.get("LOGIN_LOCKOUT_MINUTES", 15)
                user.locked_until = now + timedelta(minutes=lock_mins)
                user.failed_login_attempts = 0
            db.session.commit()
            record_audit_event("LOGIN_FAILED", user_id=user.id)
        else:
            record_audit_event("LOGIN_FAILED", details="Unknown email attempted.")
        return err("INVALID_CREDENTIALS", "Invalid email or password.", 401)

    user.failed_login_attempts = 0
    user.locked_until = None
    user.last_login = now
    db.session.commit()

    session.clear()
    session.permanent = True
    session["user_id"] = user.id
    csrf_token = get_or_create_csrf_token()
    record_audit_event("LOGIN_SUCCESS", user_id=user.id)

    return ok({"user": user.to_dict(), "csrf_token": csrf_token})


@auth_bp.post("/logout")
@login_required
def logout():
    uid = g.current_user.id
    record_audit_event("LOGOUT", user_id=uid)
    session.clear()
    return ok({"message": "Logged out successfully."})


@auth_bp.get("/me")
@login_required
def me():
    return ok({"user": g.current_user.to_dict(), "csrf_token": get_or_create_csrf_token()})


@auth_bp.put("/profile")
@login_required
def update_profile():
    data = request.get_json(silent=True) or {}
    full_name = sanitize_text(data.get("full_name"), max_len=120)
    state = sanitize_text(data.get("state"), max_len=80) or None

    if len(full_name) < 2:
        return err(
            "VALIDATION_ERROR",
            "Full name must be at least 2 characters.",
            400,
            {"full_name": "Full name must be at least 2 characters."},
        )

    user = g.current_user
    user.full_name = full_name
    user.state = state
    db.session.commit()
    record_audit_event("PROFILE_UPDATED", user_id=user.id)
    return ok({"user": user.to_dict()})


@auth_bp.put("/password")
@login_required
def change_password():
    data = request.get_json(silent=True) or {}
    current_pw = data.get("current_password") or ""
    new_pw = data.get("new_password") or ""

    user = g.current_user
    if not verify_password(user.password_hash, current_pw):
        return err(
            "INVALID_PASSWORD",
            "Current password is incorrect.",
            400,
            {"current_password": "Current password is incorrect."},
        )

    pw_err = validate_password_strength(new_pw)
    if pw_err:
        return err("VALIDATION_ERROR", pw_err, 400, {"new_password": pw_err})

    user.password_hash = hash_password(new_pw)
    db.session.commit()
    record_audit_event("PASSWORD_CHANGED", user_id=user.id)
    return ok({"message": "Password updated successfully."})


@auth_bp.delete("/account")
@login_required
def delete_account():
    data = request.get_json(silent=True) or {}
    password = data.get("password") or ""
    user = g.current_user

    if not verify_password(user.password_hash, password):
        return err(
            "INVALID_PASSWORD",
            "Please confirm your password to delete your account.",
            400,
            {"password": "Incorrect password."},
        )

    uid = user.id
    record_audit_event("ACCOUNT_DELETED", user_id=uid)
    db.session.delete(user)
    db.session.commit()
    session.clear()
    return ok({"message": "Your account and all personal financial records have been deleted."})
