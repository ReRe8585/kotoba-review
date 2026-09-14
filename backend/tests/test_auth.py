import importlib
from types import SimpleNamespace

import pytest
from sqlalchemy.exc import IntegrityError
from werkzeug.security import check_password_hash

from app.extensions import db
from app.models import User
from conftest import login, post, register


@pytest.mark.parametrize("password", [
    "a" * 12, "A1" * 6, "a" * 32, "ABCDEFGHIJKL", "abcdefghijkl",
    "Abc123456789", "01234567890123456789012345678912",
])
def test_valid_passwords_preserved(app, client, password):
    response = register(client, password=password)
    assert response.status_code == 201
    assert client.get("/api/me").status_code == 401  # Register does not log in.
    with app.app_context():
        user = db.session.scalar(db.select(User))
        assert user.password_hash != password
        assert user.password_hash.startswith("scrypt:")
        assert check_password_hash(user.password_hash, password)
    assert login(client, password=password).status_code == 200


@pytest.mark.parametrize("password", [
    "", "short", "a" * 11, "a" * 33, " " * 12, "\t" * 12,
    "\n" * 12, "\u3000" * 12, "Abcdefghij!", "Abcdefghij_",
    "密碼abcdefgh", "éabcdefghijk", "abc defghijk", None, 123, [], {},
])
def test_invalid_passwords_rejected(app, client, password):
    response = register(client, password=password)
    assert response.status_code == 400
    with app.app_context():
        assert db.session.scalar(db.select(db.func.count()).select_from(User)) == 0


@pytest.mark.parametrize(("original", "changed"), [
    ("Abcdefghijk1", "abcdefghijkl"),
    ("Abcdefghijk1", "Abcdefghijk2"),
])
def test_password_is_case_sensitive(client, original, changed):
    assert register(client, password=original).status_code == 201
    assert login(client, password=changed).status_code == 400
    assert login(client, password=original).status_code == 200


def test_email_normalization_duplicate_and_rollback(app, client):
    first = register(client, email="  Alice@EXAMPLE.com  ")
    assert first.status_code == 201
    assert first.json["user"]["email"] == "alice@example.com"
    assert first.json["user"]["timezone"] == "Asia/Taipei"
    assert register(client, email="ALICE@example.com").status_code == 409
    assert register(client, email="bob@example.com").status_code == 201
    assert login(client, email=" ALICE@EXAMPLE.COM ").status_code == 200
    with app.app_context():
        users = db.session.scalars(db.select(User)).all()
        assert len(users) == 2
        assert users[0].created_at.utcoffset().total_seconds() == 0
        assert users[0].password_hash != users[1].password_hash
        # Bypassing the pre-insert check still cannot violate uniqueness.
        db.session.add(User(email="alice@example.com", password_hash="test-only"))
        with pytest.raises(IntegrityError):
            db.session.commit()
        db.session.rollback()
        assert db.session.scalar(db.select(db.func.count()).select_from(User)) == 2


@pytest.mark.parametrize("email", [None, 123, "", "invalid", "a@", "a b@example.com"])
def test_invalid_email(client, email):
    assert register(client, email=email).status_code == 400


def test_json_shape_and_owner_fields_rejected(client):
    for body in [[], "text", {"email": "alice@example.com"},
                 {"email": "alice@example.com", "password": "CorrectPass123", "user_id": 2},
                 {"email": "alice@example.com", "password": "CorrectPass123", "owner_id": 2}]:
        registration_body = {**body, "password_confirmation": "CorrectPass123"} if isinstance(body, dict) else body
        assert post(client, "/api/auth/register", registration_body).status_code == 400
        assert post(client, "/api/auth/login", body).status_code == 400
    token = client.get("/api/auth/csrf").json["csrf_token"]
    response = client.post("/api/auth/register", data="{", content_type="application/json",
                           headers={"X-CSRFToken": token})
    assert response.status_code == 400


def test_anonymous_and_invalid_login(client):
    response = client.get("/api/me")
    assert response.status_code == 401
    assert response.is_json and "Location" not in response.headers
    assert response.headers["Cache-Control"] == "no-store"
    missing = login(client)
    assert register(client).status_code == 201
    wrong = login(client, password="IncorrectPass123")
    assert missing.status_code == wrong.status_code == 400
    assert missing.json == wrong.json
    assert client.get("/api/me").status_code == 401
    assert client.get("/api/health").status_code == 200


def test_users_are_isolated_and_logout_only_affects_current_browser(app, client):
    other = app.test_client()
    alice = register(client).json["user"]
    bob = register(other, email="bob@example.com").json["user"]
    assert login(client).status_code == login(other, email="bob@example.com").status_code == 200
    response = client.get(f'/api/me?user_id={bob["id"]}&owner_id={bob["id"]}',
                          json={"user_id": bob["id"], "owner_id": bob["id"]},
                          headers={"X-User-ID": str(bob["id"]), "X-Owner-ID": str(bob["id"])})
    assert response.json["user"] == alice
    assert set(response.json["user"]) == {"id", "email", "timezone"}
    assert other.get("/api/me").json["user"] == bob
    assert post(client, "/api/auth/logout", {"user_id": bob["id"]}).status_code == 204
    assert client.get("/api/me").status_code == 401
    assert other.get("/api/me").json["user"] == bob
    assert post(client, "/api/auth/logout").status_code == 204


def test_same_account_other_browser_remains_logged_in(app, client):
    register(client)
    other = app.test_client()
    login(client)
    login(other)
    post(client, "/api/auth/logout")
    assert client.get("/api/me").status_code == 401
    assert other.get("/api/me").status_code == 200


@pytest.mark.parametrize("path", ["register", "login", "logout"])
def test_csrf_required_and_session_bound(app, client, path):
    endpoint = f"/api/auth/{path}"
    for token in [None, "invalid", app.test_client().get("/api/auth/csrf").json["csrf_token"]]:
        response = client.post(endpoint, json={}, headers={} if token is None else {"X-CSRFToken": token})
        assert response.status_code == 400
        assert response.json["error"]["code"] == "csrf_failed"
    assert client.get("/api/auth/csrf").headers["Cache-Control"] == "no-store"


def test_login_rotates_csrf_and_cookie_settings(client, app):
    register(client)
    old_token = client.get("/api/auth/csrf").json["csrf_token"]
    with client.session_transaction() as state:
        state["old_value"] = "discard-on-login"
    response = login(client)
    cookie = response.headers["Set-Cookie"]
    assert "HttpOnly" in cookie and "SameSite=Lax" in cookie and "Expires=" in cookie
    assert "remember_token" not in cookie
    with client.session_transaction() as state:
        assert "old_value" not in state and "csrf_token" not in state
        assert state["_permanent"] is True
    assert client.post("/api/auth/logout", headers={"X-CSRFToken": old_token}).status_code == 400
    assert "Set-Cookie" not in client.get("/api/me").headers
    app.config["SESSION_COOKIE_SECURE"] = True
    try:
        assert "Secure" in login(client).headers["Set-Cookie"]
    finally:
        app.config["SESSION_COOKIE_SECURE"] = False


def test_tampered_cookie_and_missing_user(app, client):
    user_id = register(client).json["user"]["id"]
    login(client)
    original = client.get_cookie("session").value
    client.set_cookie("session", "invalid." + original)
    assert client.get("/api/me").status_code == 401
    client.set_cookie("session", original)
    with app.app_context():
        db.session.delete(db.session.get(User, user_id))
        db.session.commit()
    assert client.get("/api/me").status_code == 401


def test_fixed_24_hours_even_when_cookie_is_resigned(client, monkeypatch):
    auth_module = importlib.import_module("app.auth")
    register(client)
    start = auth_module.time.time()
    monkeypatch.setattr(auth_module, "time", SimpleNamespace(time=lambda: start))
    login(client)
    with client.session_transaction() as state:
        expiry = state["auth_expires_at"]
        assert expiry == start + 24 * 60 * 60
    monkeypatch.setattr(auth_module, "time", SimpleNamespace(time=lambda: expiry - 1))
    assert client.get("/api/me").status_code == 200
    client.get("/api/auth/csrf")  # This can sign a new cookie; it cannot extend authentication.
    with client.session_transaction() as state:
        assert state["auth_expires_at"] == expiry
    monkeypatch.setattr(auth_module, "time", SimpleNamespace(time=lambda: expiry))
    assert client.get("/api/me").status_code == 401


def test_logout_does_not_revoke_copied_cookie(client):
    # Explicit limitation of the approved cookie-only logout, without auth_version.
    register(client)
    login(client)
    copied_cookie = client.get_cookie("session").value
    post(client, "/api/auth/logout")
    assert client.get("/api/me").status_code == 401
    client.set_cookie("session", copied_cookie)
    assert client.get("/api/me").status_code == 200


def test_concurrent_registration_uses_database_unique_constraint(app):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier

    ready = Barrier(2)

    def attempt():
        client = app.test_client()
        token = client.get("/api/auth/csrf").json["csrf_token"]
        ready.wait(timeout=10)
        return client.post("/api/auth/register", json={
            "email": "concurrent@example.com", "password": "ConcurrentPass123",
            "password_confirmation": "ConcurrentPass123",
        }, headers={"X-CSRFToken": token}).status_code

    with ThreadPoolExecutor(max_workers=2) as executor:
        results = list(executor.map(lambda _: attempt(), range(2)))
    assert sorted(results) == [201, 409]
    with app.app_context():
        assert db.session.scalar(db.select(db.func.count()).select_from(User)) == 1


def test_expired_csrf_token_is_rejected(app, client):
    old_limit = app.config.get("WTF_CSRF_TIME_LIMIT")
    app.config["WTF_CSRF_TIME_LIMIT"] = -1
    try:
        response = register(client)
        assert response.status_code == 400
        assert response.json["error"]["code"] == "csrf_failed"
    finally:
        app.config["WTF_CSRF_TIME_LIMIT"] = old_limit


@pytest.mark.parametrize("confirmation", ["", "correctPass123", "OtherPassword123", None, 123])
def test_registration_requires_matching_confirmation(app, client, confirmation):
    response = post(client, "/api/auth/register", {
        "email": "alice@example.com", "password": "CorrectPass123",
        "password_confirmation": confirmation,
    })
    assert response.status_code == 400
    assert response.is_json
    if isinstance(confirmation, str):
        assert response.json["error"]["code"] == "password_mismatch"
    with app.app_context():
        assert db.session.scalar(db.select(db.func.count()).select_from(User)) == 0


def test_registration_requires_confirmation_field(app, client):
    response = post(client, "/api/auth/register", {
        "email": "alice@example.com", "password": "CorrectPass123",
    })
    assert response.status_code == 400
    with app.app_context():
        assert db.session.scalar(db.select(db.func.count()).select_from(User)) == 0
