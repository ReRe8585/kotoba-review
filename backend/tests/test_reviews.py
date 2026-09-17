from datetime import datetime, timedelta, timezone
from importlib import import_module

import pytest

from app.extensions import db
from app.models import ReviewHistory, Word
from conftest import login, register
from test_words import create, write


@pytest.fixture
def signed(client):
    assert register(client).status_code == 201
    assert login(client).status_code == 200
    return client


@pytest.fixture
def clock(monkeypatch):
    value = [datetime(2030, 1, 1, 13, 27, 49, tzinfo=timezone.utc)]
    monkeypatch.setattr(import_module("app.reviews"), "utc_now", lambda: value[0])
    return value


def due(client):
    response = client.get("/api/reviews/due")
    assert response.status_code == 200
    assert response.headers["Cache-Control"] == "no-store"
    return response.json


def answer(client, card, meaning=True, reading=True, **extra):
    return write(client, path=f'/api/reviews/{card["id"]}', body={
        "meaning_recalled": meaning, "reading_recalled": reading,
        "review_token": card["review_token"], **extra,
    })


def schedule(app, word_id):
    with app.app_context():
        word = db.session.get(Word, word_id)
        return word.review_stage, word.next_review_at, word.last_reviewed_at


def test_new_word_immediately_due_and_read_does_not_consume(signed, app):
    before = datetime.now(timezone.utc)
    word = create(signed).json["word"]
    stage, next_at, last_at = schedule(app, word["id"])
    assert stage == 0 and before <= next_at <= datetime.now(timezone.utc) and last_at is None
    first = due(signed)
    assert first["total_due"] == 1 and first["words"][0]["id"] == word["id"]
    assert due(signed) == first
    with app.app_context():
        assert db.session.scalar(db.select(db.func.count()).select_from(ReviewHistory)) == 0


def test_six_intervals_cap_and_duplicate_stale_tokens(signed, app, clock):
    word = create(signed).json["word"]
    for i, days in enumerate([1, 3, 7, 14, 30, 60, 60, 60], start=1):
        card = due(signed)["words"][0]
        response = answer(signed, card)
        assert response.status_code == 201
        assert response.headers["Cache-Control"] == "no-store"
        stage, next_at, last_at = schedule(app, word["id"])
        assert stage == min(i, 6) and next_at == clock[0] + timedelta(days=days)
        assert last_at == clock[0] and next_at.utcoffset() == timedelta(0)
        assert due(signed)["total_due"] == 0
        assert answer(signed, card).status_code == 409
        clock[0] = next_at
        # Even when due again, the previous card must not be accepted.
        assert answer(signed, card).status_code == 409
    with app.app_context():
        history = db.session.scalars(db.select(ReviewHistory).order_by(ReviewHistory.id)).all()
        assert len(history) == 8
        assert all(row.meaning_recalled and row.reading_recalled for row in history)
        assert all(row.reading_eligible is True for row in history)
        assert all(row.word_id == word["id"] for row in history)


@pytest.mark.parametrize("meaning,reading", [(False, False), (True, False), (False, True)])
def test_any_forgotten_resets_to_one_day(signed, app, clock, meaning, reading):
    word = create(signed).json["word"]
    with app.app_context():
        db.session.get(Word, word["id"]).review_stage = 5
        db.session.commit()
    assert answer(signed, due(signed)["words"][0], meaning, reading).status_code == 201
    assert schedule(app, word["id"]) == (0, clock[0] + timedelta(hours=24), clock[0])
    with app.app_context():
        history = db.session.scalar(db.select(ReviewHistory))
        assert history.meaning_recalled is meaning and history.reading_recalled is reading


@pytest.mark.parametrize("meaning,stage", [(True, 1), (False, 0)])
def test_meaning_only_null_reading(signed, app, clock, meaning, stage):
    word = create(signed, term="ねこ", reading=None).json["word"]
    card = due(signed)["words"][0]
    assert card["reading"] is None
    for invalid in [True, False, "", 0]:
        assert answer(signed, card, meaning, invalid).status_code == 400
    assert answer(signed, card, meaning, None).status_code == 201
    assert schedule(app, word["id"]) == (stage, clock[0] + timedelta(days=1), clock[0])
    with app.app_context():
        row = db.session.scalar(db.select(ReviewHistory))
        assert row.reading_recalled is None and row.meaning_recalled is meaning
        assert row.reading_eligible is False


def test_batch_order_archive_future_and_abandon(signed, app, clock):
    ids = [create(signed, term=f"word{i}", reading=None).json["word"]["id"] for i in range(24)]
    with app.app_context():
        for word in db.session.scalars(db.select(Word)):
            word.next_review_at = clock[0]
        db.session.get(Word, ids[21]).next_review_at = clock[0] - timedelta(days=1)
        db.session.get(Word, ids[22]).archived_at = clock[0]
        db.session.get(Word, ids[23]).next_review_at = clock[0] + timedelta(microseconds=1)
        db.session.commit()
    batch = due(signed)
    assert batch["total_due"] == 22
    assert [card["id"] for card in batch["words"]] == [ids[21], *ids[:19]]
    assert answer(signed, batch["words"][0], True, None).status_code == 201
    # Leaving the batch and returning keeps only the completed answer.
    again = due(signed)
    assert again["total_due"] == 21
    assert [card["id"] for card in again["words"]] == ids[:20]
    with app.app_context():
        assert db.session.scalar(db.select(db.func.count()).select_from(ReviewHistory)) == 1


@pytest.mark.parametrize("field,value", [("term", "食う"), ("reading", "タベル"), ("meaning", "進食")])
def test_answer_edit_resets_and_invalidates_card(signed, app, clock, field, value):
    word = create(signed).json["word"]
    assert answer(signed, due(signed)["words"][0]).status_code == 201
    clock[0] += timedelta(days=1)
    old_card = due(signed)["words"][0]
    before = datetime.now(timezone.utc)
    assert write(signed, "PATCH", f'/api/words/{word["id"]}', {field: value}).status_code == 200
    stage, next_at, last_at = schedule(app, word["id"])
    assert stage == 0 and before <= next_at <= datetime.now(timezone.utc)
    assert last_at is not None
    assert answer(signed, old_card).status_code == 409
    assert answer(signed, due(signed)["words"][0]).status_code == 201


def test_metadata_and_unchanged_answers_do_not_reset(signed, app, clock):
    word = create(signed).json["word"]
    assert answer(signed, due(signed)["words"][0]).status_code == 201
    old = schedule(app, word["id"])
    clock[0] = old[1]
    card = due(signed)["words"][0]
    metadata = {"part_of_speech": "動詞", "example": "よく食べる。", "notes": "筆記", "tags": ["練習"],
                "jlpt_level": "N5", "source": "自製", "term": " 食べる ", "reading": "たべる", "meaning": " 吃 "}
    assert write(signed, "PATCH", f'/api/words/{word["id"]}', metadata).status_code == 200
    assert schedule(app, word["id"]) == old
    assert due(signed)["words"][0]["review_token"] == card["review_token"]
    assert answer(signed, card).status_code == 201


def test_archive_retains_history_and_rejects_card(signed, app, clock):
    word = create(signed).json["word"]
    assert answer(signed, due(signed)["words"][0]).status_code == 201
    clock[0] += timedelta(days=1)
    card = due(signed)["words"][0]
    assert write(signed, path=f'/api/words/{word["id"]}/archive').status_code == 200
    assert due(signed)["total_due"] == 0
    assert answer(signed, card).status_code == 409
    with app.app_context():
        row = db.session.scalar(db.select(ReviewHistory))
        assert row.word_id == word["id"]


def test_auth_csrf_isolation_and_strict_payload(signed, app, clock):
    create(signed)
    card = due(signed)["words"][0]
    anon = app.test_client()
    response = anon.get("/api/reviews/due")
    assert response.status_code == 401 and response.is_json and "Location" not in response.headers
    assert response.headers["Cache-Control"] == "no-store"
    assert answer(anon, card).status_code == 401
    response = signed.post(f'/api/reviews/{card["id"]}', json={})
    assert response.status_code == 400 and response.json["error"]["code"] == "csrf_failed"
    assert response.headers["Cache-Control"] == "no-store"
    other = app.test_client()
    register(other, "bob@example.com")
    login(other, "bob@example.com")
    assert due(other) == {"words": [], "total_due": 0}
    assert answer(other, card).status_code == 404
    assert answer(other, {**card, "id": 99999999}).status_code == 404
    for extra in [{"user_id": 123}, {"owner_id": 123}, {"meaning_answer": "secret"}, {"reading_answer": "secret"}]:
        assert answer(signed, card, **extra).status_code == 400
    for token in [None, "偽造", "", "f" * 64]:
        assert answer(signed, {**card, "review_token": token}).status_code == 409
    for meaning, reading in [(1, True), ("true", True), (True, None), (True, 1)]:
        assert answer(signed, card, meaning, reading).status_code == 400
    assert signed.get("/api/reviews/due?user_id=123").status_code == 400
    assert signed.get("/api/reviews/due?limit=100").status_code == 400
    assert answer(signed, card).status_code == 201
    with app.app_context():
        row = db.session.scalar(db.select(ReviewHistory))
        assert row.user_id == db.session.get(Word, card["id"]).user_id
        assert set(ReviewHistory.__table__.columns.keys()) == {
            "id", "user_id", "word_id", "reviewed_at", "meaning_recalled", "reading_recalled", "reading_eligible"}


@pytest.mark.parametrize("term,reading", [("カタカナ", "かたかな"), ("ﾎﾟｽﾄ", "ぽすと"),
                                         ("AI", "えーあい"), ("123", "いちにさん")])
def test_non_kanji_with_reading_is_meaning_only(signed, app, clock, term, reading):
    word = create(signed, term=term, reading=reading).json["word"]
    card = due(signed)["words"][0]
    assert card["reading"] == reading and card["reading_eligible"] is False
    assert answer(signed, card, True, True).status_code == 400
    assert answer(signed, card, True, False).status_code == 400
    assert answer(signed, card, True, None, reading_eligible=True).status_code == 400
    result = answer(signed, card, True, None)
    assert result.status_code == 201 and result.json["review"]["reading_eligible"] is False
    assert schedule(app, word["id"]) == (1, clock[0] + timedelta(days=1), clock[0])
    with app.app_context():
        row = db.session.scalar(db.select(ReviewHistory))
        assert row.reading_recalled is None and row.reading_eligible is False
    clock[0] += timedelta(days=1)
    assert answer(signed, due(signed)["words"][0], False, None).status_code == 201
    assert schedule(app, word["id"])[0] == 0


@pytest.mark.parametrize("term", ["食べる", "𠮷", "々", "〇"])
def test_kanji_eligibility_uses_existing_word_rule(signed, term):
    create(signed, term=term, reading="あ")
    assert due(signed)["words"][0]["reading_eligible"] is True
