from datetime import datetime, time, timedelta, timezone
import unicodedata
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from flask import Blueprint, request
from flask_login import current_user, login_required

from .extensions import db
from .models import ReviewHistory, Word
from .words import failure

progress = Blueprint("progress", __name__)


def utc_now():
    return datetime.now(timezone.utc)


def recall(recalled, total):
    return {"recalled": recalled, "total": total, "rate": recalled / total if total else None}


@progress.get("/api/progress")
@login_required
def get_progress():
    period = request.args.get("range", "7d")
    if (set(request.args) - {"range"} or len(request.args.getlist("range")) > 1
            or period not in {"7d", "30d", "all"}):
        return failure("invalid_query", "時間範圍請使用 7d、30d 或 all。")
    try:
        zone = ZoneInfo(current_user.timezone)
    except (ZoneInfoNotFoundError, ValueError):
        return failure("invalid_timezone", "目前無法讀取帳號時區。", 503)
    now = utc_now()
    start = None
    if period != "all":
        first_date = now.astimezone(zone).date() - timedelta(days=int(period[:-1]) - 1)
        start = datetime.combine(first_date, time.min, tzinfo=zone).astimezone(timezone.utc)

    # Counts stay in PostgreSQL; current inventory is independent of the date filter.
    active, due = db.session.execute(db.select(
        db.func.count(Word.id),
        db.func.count(Word.id).filter(Word.next_review_at <= now),
    ).where(Word.user_id == current_user.id, Word.archived_at.is_(None))).one()

    filters = [ReviewHistory.user_id == current_user.id, Word.user_id == current_user.id,
               ReviewHistory.reviewed_at < now]
    if start is not None:
        filters.append(ReviewHistory.reviewed_at >= start)
    count, meaning_yes, reading_total, reading_yes, unknown = db.session.execute(db.select(
        db.func.count(ReviewHistory.id),
        db.func.count(ReviewHistory.id).filter(ReviewHistory.meaning_recalled.is_(True)),
        db.func.count(ReviewHistory.id).filter(ReviewHistory.reading_eligible.is_(True)),
        db.func.count(ReviewHistory.id).filter(ReviewHistory.reading_eligible.is_(True),
                                             ReviewHistory.reading_recalled.is_(True)),
        db.func.count(ReviewHistory.id).filter(ReviewHistory.reading_eligible.is_(None)),
    ).select_from(ReviewHistory).join(Word, Word.id == ReviewHistory.word_id).where(*filters)).one()

    rows = db.session.execute(db.select(ReviewHistory, Word)
                              .join(Word, Word.id == ReviewHistory.word_id).where(*filters)
                              .order_by(ReviewHistory.reviewed_at.desc(), ReviewHistory.id.desc())
                              .limit(10)).all()
    recent = [{"id": history.id, "word_id": word.id,
               "term": unicodedata.normalize("NFKC", word.term), "archived": word.archived_at is not None,
               "reviewed_at": history.reviewed_at.isoformat(),
               "meaning_recalled": history.meaning_recalled,
               "reading_recalled": history.reading_recalled, "reading_eligible": history.reading_eligible}
              for history, word in rows]
    return {"range": period, "timezone": current_user.timezone,
            "from": start.isoformat() if start else None, "as_of": now.isoformat(),
            "active_words": active, "due_words": due, "review_count": count,
            "meaning_recall": recall(meaning_yes, count),
            "reading_recall": recall(reading_yes, reading_total),
            "reading_unknown_count": unknown, "recent_reviews": recent}
