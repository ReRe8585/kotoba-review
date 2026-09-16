import os
from pathlib import Path

import pytest
from flask_migrate import upgrade
from sqlalchemy.engine import make_url

from app import create_app
from app.extensions import db
from app.models import User, Word, ReviewHistory


MIGRATIONS = str(Path(__file__).resolve().parents[1] / "migrations")


@pytest.fixture(scope="session")
def database_app():
    url = os.environ.get("TEST_DATABASE_URL")
    if not url or not (make_url(url).database or "").endswith("_test"):
        pytest.fail("TEST_DATABASE_URL must point to a disposable PostgreSQL database ending in _test")
    if not make_url(url).drivername.startswith("postgresql"):
        pytest.fail("Tests require PostgreSQL")
    application = create_app({
        "TESTING": True,
        "SECRET_KEY": "test-only-not-a-deployment-secret",
        "SQLALCHEMY_DATABASE_URI": url,
    })
    with application.app_context():
        upgrade(directory=MIGRATIONS)
    yield application
    with application.app_context():
        db.session.remove()
        db.engine.dispose()


@pytest.fixture
def app(database_app):
    with database_app.app_context():
        db.session.execute(db.delete(ReviewHistory))
        db.session.execute(db.delete(Word))
        db.session.execute(db.delete(User))
        db.session.commit()
    yield database_app
    with database_app.app_context():
        db.session.remove()
        db.session.execute(db.delete(ReviewHistory))
        db.session.execute(db.delete(Word))
        db.session.execute(db.delete(User))
        db.session.commit()


@pytest.fixture
def client(app):
    return app.test_client()


def post(client, path, body=None):
    token = client.get("/api/auth/csrf").get_json()["csrf_token"]
    return client.post(path, json=body or {}, headers={"X-CSRFToken": token})


def register(client, email="alice@example.com", password="CorrectPass123"):
    return post(client, "/api/auth/register", {
        "email": email, "password": password, "password_confirmation": password,
    })


def login(client, email="alice@example.com", password="CorrectPass123"):
    return post(client, "/api/auth/login", {"email": email, "password": password})
