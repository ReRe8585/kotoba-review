import unicodedata as ud
from datetime import datetime, timezone

from flask import Blueprint, abort, request
from flask_login import current_user, login_required
from sqlalchemy import or_
from sqlalchemy.exc import IntegrityError

from .extensions import db
from .models import Word

words = Blueprint("words", __name__)
LIMITS = {"term": 100, "reading": 200, "meaning": 500, "part_of_speech": 30,
          "example": 800, "notes": 800, "source": 100}
FIELDS = set(LIMITS) | {"jlpt_level", "tags"}


def clean(value, limit, multiline=False):
    if not isinstance(value, str):
        raise ValueError("請輸入文字。")
    if multiline:
        value = value.replace("\r\n", "\n")
    if any((ud.category(c).startswith("C") or c in "\n\r\u2028\u2029")
           and not (multiline and c == "\n") for c in value):
        raise ValueError("不可包含控制字元或不允許的換行。")
    value = ud.normalize("NFC", value.strip())
    if len(value) > limit:
        raise ValueError(f"最多 {limit} 個字元。")
    return value


def kana(value):
    return bool(value) and all(
        ("HIRAGANA" in ud.name(c, "") or "KATAKANA" in ud.name(c, ""))
        and ud.category(c).startswith("L") or c == "ー" for c in value
    )


def has_kanji(value):
    return any(c in "々〆〇" or ud.name(c, "").startswith(
        ("CJK UNIFIED IDEOGRAPH", "CJK COMPATIBILITY IDEOGRAPH")) for c in value)


def validate(body):
    values, errors = {}, {}
    for field, limit in LIMITS.items():
        raw = body.get(field)
        try:
            value = clean("" if raw is None else raw, limit, field in {"example", "notes"})
            if field in {"term", "reading"}:
                value = ud.normalize("NFKC", value)
                if len(value) > limit:
                    raise ValueError(f"最多 {limit} 個字元。")
            if field in {"term", "meaning"} and not value:
                raise ValueError("此欄位必填。")
            if field in {"term", "reading"} and any(c.isspace() for c in value):
                raise ValueError("不可包含內部空白。")
            values[field] = value or None
        except ValueError as exc:
            errors[field] = str(exc)
    term = ud.normalize("NFKC", values.get("term") or "")
    reading = ud.normalize("NFKC", values.get("reading") or "")
    if reading and not kana(reading):
        errors["reading"] = "請填寫完整假名讀音，可使用長音符與假名反覆記號。"
    if has_kanji(term) and not reading:
        errors["reading"] = "含漢字的詞彙必須填寫完整讀音。"
    level = body.get("jlpt_level")
    if level not in (None, "", "N1", "N2", "N3", "N4", "N5"):
        errors["jlpt_level"] = "請選擇 N1–N5 或留空。"
    values["jlpt_level"] = level or None
    tags = body.get("tags", [])
    try:
        if not isinstance(tags, list) or len(tags) > 10:
            raise ValueError("最多 10 個標籤，請使用字串陣列。")
        cleaned = [clean(tag, 20) for tag in tags]
        if any(not tag for tag in cleaned):
            raise ValueError("標籤不可空白。")
        if any("|" in tag for tag in cleaned):
            raise ValueError("單一標籤不可包含 |。")
        values["tags"] = list(dict.fromkeys(cleaned))
    except ValueError as exc:
        errors["tags"] = str(exc)
    values["normalized_term"] = term
    values["normalized_reading"] = reading or (term if kana(term) else "")
    return values, errors


def failure(code, message, status=400, fields=None):
    return {"error": {"code": code, "message": message, "fields": fields or {}}}, status


def owned(word_id, lock=False):
    statement = db.select(Word).where(Word.id == word_id, Word.user_id == current_user.id)
    word = db.session.scalar(statement.with_for_update() if lock else statement)
    if word is None:
        abort(404)
    return word


def persist_word(word):
    """Commit one word; return its id, or None for active-word duplication."""
    try:
        db.session.flush()
        word_id = word.id
        db.session.commit()
    except IntegrityError as exc:
        db.session.rollback()
        if getattr(getattr(exc.orig, "diag", None), "constraint_name", None) == "uq_words_active":
            return None
        raise
    return word_id


def save(word, status=200):
    if persist_word(word) is None:
        return failure("word_exists", "已有相同詞彙與讀音的單字。", 409)
    return {"word": word.public_data()}, status


@words.post("/api/words")
@login_required
def create_word():
    body = request.get_json(silent=True)
    if not isinstance(body, dict) or set(body) - FIELDS:
        return failure("invalid_fields", "請提供單字欄位，不可指定擁有者或系統欄位。")
    values, errors = validate(body)
    if errors:
        return failure("validation_failed", "請修正欄位。", fields=errors)
    word = Word(user_id=current_user.id, **values)
    db.session.add(word)
    return save(word, 201)


@words.get("/api/words")
@login_required
def list_words():
    try:
        if set(request.args) - {"q", "archived", "page", "per_page"}:
            raise ValueError()
        if any(len(request.args.getlist(key)) != 1 for key in request.args):
            raise ValueError()
        page, size = int(request.args.get("page", "1")), int(request.args.get("per_page", "20"))
        archived = request.args.get("archived", "false")
        if page < 1 or page > 1000000 or not 1 <= size <= 100 or archived not in {"true", "false"}:
            raise ValueError()
        query = clean(request.args.get("q", ""), 100)
    except ValueError:
        return failure("invalid_query", "搜尋或分頁參數無效。")
    stmt = db.select(Word).where(Word.user_id == current_user.id)
    stmt = stmt.where(Word.archived_at.is_not(None) if archived == "true" else Word.archived_at.is_(None))
    if query:
        key = ud.normalize("NFKC", query)
        stmt = stmt.where(or_(Word.normalized_term.contains(key, autoescape=True),
                              Word.normalized_reading.contains(key, autoescape=True),
                              Word.meaning.contains(query, autoescape=True)))
    total = db.session.scalar(db.select(db.func.count()).select_from(stmt.subquery()))
    rows = db.session.scalars(stmt.order_by(Word.created_at.desc(), Word.id.desc()).offset((page - 1) * size).limit(size))
    return {"words": [word.public_data() for word in rows], "total": total, "page": page, "per_page": size}


@words.get("/api/words/tags")
@login_required
def list_tags():
    # DISTINCT expansion stays scoped in SQL, including archived words.
    tag = db.func.jsonb_array_elements_text(Word.tags).label("tag")
    rows = db.session.scalars(db.select(tag).where(Word.user_id == current_user.id).distinct())
    return {"tags": sorted(rows)}


@words.get("/api/words/<int:word_id>")
@login_required
def get_word(word_id):
    return {"word": owned(word_id).public_data()}


@words.patch("/api/words/<int:word_id>")
@login_required
def edit_word(word_id):
    word = owned(word_id, lock=True)
    if word.archived_at:
        return failure("word_archived", "封存單字只能查看。", 409)
    body = request.get_json(silent=True)
    if not isinstance(body, dict) or not body or set(body) - FIELDS:
        return failure("invalid_fields", "請提供可修改的單字欄位。")
    values, errors = validate({**{field: getattr(word, field) for field in FIELDS}, **body})
    if errors:
        return failure("validation_failed", "請修正欄位。", fields=errors)
    previous = word.public_data()
    if any(values[field] != previous[field] for field in ("term", "reading", "meaning")):
        word.review_stage = 0
        word.next_review_at = datetime.now(timezone.utc)
    for field, value in values.items():
        setattr(word, field, value)
    word.updated_at = datetime.now(timezone.utc)
    return save(word)


@words.post("/api/words/<int:word_id>/archive")
@login_required
def archive_word(word_id):
    word = owned(word_id, lock=True)
    if request.get_json(silent=True) != {}:
        return failure("invalid_fields", "封存請傳送空物件。")
    if word.archived_at is None:
        word.archived_at = word.updated_at = datetime.now(timezone.utc)
    return save(word)
