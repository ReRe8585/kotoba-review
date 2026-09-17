import hashlib
import hmac
import json
from datetime import datetime, timedelta, timezone

from flask import Blueprint, abort, current_app, request
from flask_login import current_user, login_required

from .extensions import db
from .models import ReviewHistory, Word
from .words import failure, has_kanji

reviews = Blueprint("reviews", __name__)
INTERVAL_DAYS = (1, 3, 7, 14, 30, 60)


def utc_now():
    return datetime.now(timezone.utc)


def review_token(word):
    # Stateless snapshot, not a session: edits to answers or schedule invalidate it.
    data = word.public_data()
    payload = json.dumps(["kanji-recall", word.id, word.user_id, data["term"], data["reading"], data["meaning"],
                          word.review_stage, word.next_review_at.isoformat(),
                          word.last_reviewed_at.isoformat() if word.last_reviewed_at else None],
                         ensure_ascii=False, separators=(",", ":"))
    secret = current_app.secret_key
    if isinstance(secret, str):
        secret = secret.encode()
    return hmac.new(secret, payload.encode(), hashlib.sha256).hexdigest()


def due_filter(now):
    return (Word.user_id == current_user.id, Word.archived_at.is_(None), Word.next_review_at <= now)


@reviews.get("/api/reviews/due")
@login_required
def due_words():
    if request.args:
        return failure("invalid_query", "此端點不接受查詢參數。")
    now = utc_now()
    total = db.session.scalar(db.select(db.func.count()).select_from(Word).where(*due_filter(now)))
    words = db.session.scalars(db.select(Word).where(*due_filter(now))
                              .order_by(Word.next_review_at, Word.id).limit(20)).all()
    cards = []
    for word in words:
        data = word.public_data()
        cards.append({"id": word.id, "term": data["term"], "reading": data["reading"],
                      "meaning": data["meaning"], "reading_eligible": has_kanji(data["term"]),
                      "review_token": review_token(word)})
    return {"words": cards, "total_due": total}


@reviews.post("/api/reviews/<int:word_id>")
@login_required
def submit_review(word_id):
    # Edits and archiving acquire this same row lock, so a stale card cannot win a race.
    word = db.session.scalar(db.select(Word).where(Word.id == word_id, Word.user_id == current_user.id)
                             .with_for_update())
    if word is None:
        abort(404)
    body = request.get_json(silent=True)
    if not isinstance(body, dict) or set(body) != {"meaning_recalled", "reading_recalled", "review_token"}:
        return failure("invalid_review", "請提供自評與卡片驗證資訊。")
    now = utc_now()
    token = body["review_token"]
    if (word.archived_at is not None or word.next_review_at > now
            or not isinstance(token, str) or not token.isascii()
            or not hmac.compare_digest(token, review_token(word))):
        return failure("review_stale", "這張卡片已更新或不再待複習，請重新載入待複習單字。", 409)
    meaning, reading = body["meaning_recalled"], body["reading_recalled"]
    eligible = has_kanji(word.public_data()["term"])
    if type(meaning) is not bool or (type(reading) is not bool if eligible else reading is not None):
        return failure("invalid_recall", "請選擇有效的自評；詞彙不含漢字時，讀音自評必須為 null。")
    remembered = meaning and (reading if eligible else True)
    word.review_stage = min(word.review_stage + 1, 6) if remembered else 0
    days = INTERVAL_DAYS[word.review_stage - 1] if word.review_stage else 1
    word.last_reviewed_at = now
    word.next_review_at = now + timedelta(days=days)
    history = ReviewHistory(user_id=current_user.id, word_id=word.id, reviewed_at=now,
                            meaning_recalled=meaning, reading_recalled=reading if eligible else None,
                            reading_eligible=eligible)
    db.session.add(history)
    result = {"review_stage": word.review_stage, "next_review_at": word.next_review_at.isoformat(),
              "reviewed_at": now.isoformat(), "meaning_recalled": meaning, "reading_recalled": reading,
              "reading_eligible": eligible}
    # History and schedule succeed or roll back together.
    db.session.commit()
    return {"review": result}, 201
