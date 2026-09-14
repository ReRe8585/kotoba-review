import re
import time

from email_validator import EmailNotValidError, validate_email
from flask import Blueprint, current_app, request, session
from flask_login import current_user, login_required, login_user
from flask_wtf.csrf import generate_csrf
from sqlalchemy.exc import IntegrityError
from werkzeug.security import check_password_hash, generate_password_hash

from .extensions import db, login_manager
from .models import User


auth = Blueprint("auth", __name__)


def password_is_valid(password):
    return isinstance(password, str) and re.fullmatch(r"[A-Za-z0-9]{12,32}", password) is not None


def credentials(registration=False):
    body = request.get_json(silent=True)
    fields = {"email", "password", "password_confirmation"} if registration else {"email", "password"}
    if not isinstance(body, dict) or set(body) != fields:
        return None
    if registration and not isinstance(body["password_confirmation"], str):
        return None
    email, password = body["email"], body["password"]
    if not isinstance(email, str) or not password_is_valid(password):
        return None
    email = email.strip().lower()
    try:
        validate_email(email, check_deliverability=False)
    except EmailNotValidError:
        return None
    if len(email) > 254:
        return None
    return email, password


@login_manager.user_loader
def load_user(user_id):
    expires_at = session.get("auth_expires_at")
    if not isinstance(expires_at, (int, float)) or time.time() >= expires_at:
        session.clear()
        return None
    try:
        user_id = int(user_id)
    except (ValueError, TypeError):
        return None
    return db.session.get(User, user_id)


@login_manager.unauthorized_handler
def unauthorized():
    return {"error": {"code": "authentication_required", "message": "請先登入。"}}, 401


@auth.get("/api/auth/csrf")
def csrf_token():
    return {"csrf_token": generate_csrf()}


@auth.post("/api/auth/register")
def register():
    values = credentials(registration=True)
    if values is None:
        return {"error": {"code": "invalid_credentials", "message": "請提供有效 Email、12–32 個英文字母或阿拉伯數字的密碼，並再次輸入密碼。"}}, 400
    email, password = values
    if password != request.get_json()["password_confirmation"]:
        return {"error": {"code": "password_mismatch", "message": "兩次輸入的密碼必須相同，請重新確認。"}}, 400
    user = User(email=email, password_hash=generate_password_hash(password, method="scrypt"))
    db.session.add(user)
    try:
        db.session.commit()
    except IntegrityError as exc:
        db.session.rollback()
        if getattr(exc.orig, "sqlstate", None) == "23505":
            return {"error": {"code": "email_exists", "message": "此 Email 已註冊。"}}, 409
        raise
    return {"user": user.public_data()}, 201


@auth.post("/api/auth/login")
def login():
    values = credentials()
    if values is not None:
        email, password = values
        user = db.session.scalar(db.select(User).where(User.email == email))
        if user is not None and check_password_hash(user.password_hash, password):
            session.clear()
            session.permanent = True
            login_user(user, remember=False)
            session["auth_expires_at"] = time.time() + current_app.permanent_session_lifetime.total_seconds()
            return {"user": user.public_data(), "expires_at": session["auth_expires_at"]}
    # Login is public. Only protected personal APIs return authentication-required 401.
    return {"error": {"code": "invalid_credentials", "message": "帳號或密碼錯誤。"}}, 400


@auth.post("/api/auth/logout")
def logout():
    # No user lookup: logout is idempotent and works even if the database is unavailable.
    session.clear()
    return "", 204


@auth.get("/api/me")
@login_required
def me():
    return {"user": current_user.public_data(), "expires_at": session["auth_expires_at"]}
