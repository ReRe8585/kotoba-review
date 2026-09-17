from datetime import datetime, timedelta, timezone
from importlib import import_module

import pytest
from sqlalchemy.exc import IntegrityError

from app.extensions import db
from app.models import ReviewHistory, Word
from conftest import login, register
from test_words import create, write


@pytest.fixture
def signed(client):
    register(client)
    login(client)
    return client


@pytest.fixture
def now(monkeypatch):
    # Exactly midnight in Taipei on January 8; seven-day start is January 2.
    value = datetime(2030, 1, 7, 16, tzinfo=timezone.utc)
    monkeypatch.setattr(import_module("app.progress"), "utc_now", lambda: value)
    return value


def add_history(app, word_id, at, meaning=True, reading=True, eligible=True):
    with app.app_context():
        word = db.session.get(Word, word_id)
        row = ReviewHistory(user_id=word.user_id, word_id=word_id, reviewed_at=at,
                            meaning_recalled=meaning, reading_recalled=reading, reading_eligible=eligible)
        db.session.add(row)
        db.session.commit()
        return row.id


def report(client, period="7d"):
    response = client.get(f"/api/progress?range={period}")
    assert response.status_code == 200
    assert response.headers["Cache-Control"] == "no-store"
    return response.json


def test_empty_report(signed, now):
    data = report(signed)
    assert data["range"] == "7d" and data["timezone"] == "Asia/Taipei"
    assert data["from"] == "2030-01-01T16:00:00+00:00" and data["as_of"] == now.isoformat()
    assert data["active_words"] == data["due_words"] == data["review_count"] == 0
    assert data["meaning_recall"] == data["reading_recall"] == {"recalled": 0, "total": 0, "rate": None}
    assert data["recent_reviews"] == [] and data["reading_unknown_count"] == 0
    assert report(signed, "all")["from"] is None
    assert signed.get("/api/progress").json == data


def test_rates_null_eligibility_and_archive_preserve_history(signed, app, now):
    word = create(signed).json["word"]
    for meaning, reading, eligible in [(True, True, True), (False, False, True),
                                       (True, None, False), (False, True, None), (True, None, None)]:
        add_history(app, word["id"], now - timedelta(hours=1), meaning, reading, eligible)
    data = report(signed)
    assert data["active_words"] == data["due_words"] == 1
    assert data["review_count"] == 5  # Repeated reviews of one word count separately.
    assert data["meaning_recall"] == {"recalled": 3, "total": 5, "rate": 0.6}
    assert data["reading_recall"] == {"recalled": 1, "total": 2, "rate": 0.5}
    assert data["reading_unknown_count"] == 2
    assert write(signed, "PATCH", f'/api/words/{word["id"]}', {"term": "たべる"}).status_code == 200
    assert write(signed, path=f'/api/words/{word["id"]}/archive').status_code == 200
    after = report(signed)
    assert after["active_words"] == after["due_words"] == 0
    for key in ["review_count", "meaning_recall", "reading_recall", "reading_unknown_count"]:
        assert after[key] == data[key]
    assert all(row["term"] == "たべる" and row["archived"] for row in after["recent_reviews"])


def test_meaning_only_and_unknown_have_no_reading_rate(signed, app, now):
    word = create(signed, term="ねこ", reading="ねこ").json["word"]
    add_history(app, word["id"], now - timedelta(hours=1), True, None, False)
    add_history(app, word["id"], now - timedelta(hours=2), False, False, None)
    data = report(signed)
    assert data["review_count"] == 2
    assert data["meaning_recall"]["rate"] == 0.5
    assert data["reading_recall"] == {"recalled": 0, "total": 0, "rate": None}
    assert [row["reading_eligible"] for row in data["recent_reviews"]] == [False, None]


def test_taipei_midnight_inclusive_start_exclusive_now(signed, app, now):
    word = create(signed).json["word"]
    start7 = datetime(2030, 1, 1, 16, tzinfo=timezone.utc)
    start30 = datetime(2029, 12, 9, 16, tzinfo=timezone.utc)
    moments = [start30 - timedelta(microseconds=1), start30,
               start7 - timedelta(microseconds=1), start7,
               now - timedelta(microseconds=1), now, now + timedelta(microseconds=1)]
    ids = [add_history(app, word["id"], moment) for moment in moments]
    data7 = report(signed)
    assert data7["from"] == start7.isoformat() and data7["review_count"] == 2
    assert [row["id"] for row in data7["recent_reviews"]] == [ids[4], ids[3]]
    data30 = report(signed, "30d")
    assert data30["from"] == start30.isoformat() and data30["review_count"] == 4
    assert report(signed, "all")["review_count"] == 5


def test_inventory_independent_of_period_due_boundary(signed, app, now):
    ids = [create(signed, term=f"word{i}", reading=None).json["word"]["id"] for i in range(4)]
    with app.app_context():
        db.session.get(Word, ids[0]).next_review_at = now - timedelta(microseconds=1)
        db.session.get(Word, ids[1]).next_review_at = now
        db.session.get(Word, ids[2]).next_review_at = now + timedelta(microseconds=1)
        db.session.get(Word, ids[3]).archived_at = now
        db.session.commit()
    add_history(app, ids[0], now - timedelta(days=100), True, None, False)
    for period in ["7d", "30d", "all"]:
        data = report(signed, period)
        assert data["active_words"] == 3 and data["due_words"] == 2
    assert report(signed)["review_count"] == 0
    assert report(signed, "all")["review_count"] == 1


def test_recent_ten_stable_order_current_word(signed, app, now):
    word = create(signed).json["word"]
    ids = [add_history(app, word["id"], now - timedelta(hours=1)) for _ in range(12)]
    data = report(signed)
    assert data["review_count"] == 12 and len(data["recent_reviews"]) == 10
    assert [row["id"] for row in data["recent_reviews"]] == list(reversed(ids))[:10]


def test_isolation_auth_and_bad_queries(signed, app, now):
    word = create(signed).json["word"]
    add_history(app, word["id"], now - timedelta(hours=1))
    other = app.test_client()
    register(other, "bob@example.com")
    login(other, "bob@example.com")
    assert report(other)["review_count"] == 0
    assert report(other)["active_words"] == report(other)["due_words"] == 0
    assert report(other)["recent_reviews"] == []
    anon = app.test_client()
    response = anon.get("/api/progress")
    assert response.status_code == 401 and response.is_json and "Location" not in response.headers
    assert response.headers["Cache-Control"] == "no-store"
    for query in ["range=1d", "range=", "range=7d&range=30d", "user_id=1", "owner_id=1", "page=1"]:
        response = other.get("/api/progress?" + query)
        assert response.status_code == 400 and response.headers["Cache-Control"] == "no-store"
    with other.session_transaction() as state:
        state["auth_expires_at"] = 0
    assert other.get("/api/progress").status_code == 401


def test_actual_submission_and_duplicate_not_double_counted(signed, app, now, monkeypatch):
    monkeypatch.setattr(import_module("app.reviews"), "utc_now", lambda: now - timedelta(seconds=1))
    word = create(signed).json["word"]
    card = signed.get("/api/reviews/due").json["words"][0]
    payload = {"meaning_recalled": True, "reading_recalled": False, "review_token": card["review_token"]}
    path = f'/api/reviews/{word["id"]}'
    assert signed.post(path, json=payload).json["error"]["code"] == "csrf_failed"
    assert report(signed)["review_count"] == 0
    assert write(signed, path=path, body=payload).status_code == 201
    assert write(signed, path=path, body=payload).status_code == 409
    data = report(signed)
    assert data["review_count"] == 1 and data["due_words"] == 0
    assert data["meaning_recall"]["rate"] == 1 and data["reading_recall"]["rate"] == 0


@pytest.mark.parametrize("eligible,reading", [(True, None), (False, True), (False, False)])
def test_eligibility_constraint(signed, app, now, eligible, reading):
    word = create(signed).json["word"]
    with pytest.raises(IntegrityError):
        add_history(app, word["id"], now, True, reading, eligible)
