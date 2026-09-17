from flask_migrate import check, upgrade
from sqlalchemy import inspect, text
from uuid import uuid4

from app import create_app
from app.extensions import db
from app.models import ReviewHistory, Word
from conftest import MIGRATIONS


def test_current_migration_schema(app):
    with app.app_context():
        db.session.remove()
        upgrade(directory=MIGRATIONS)
        inspector = inspect(db.engine)
        assert set(inspector.get_table_names()) == {"users", "words", "review_history", "alembic_version"}
        indexes = inspector.get_indexes("words")
        unique = next(index for index in indexes if index["name"] == "uq_words_active")
        assert unique["unique"]
        assert unique["column_names"] == ["user_id", "normalized_term", "normalized_reading"]
        assert "archived_at IS NULL" in str(unique["dialect_options"]["postgresql_where"])
        assert any(c["column_names"] == ["email"] for c in inspector.get_unique_constraints("users"))
        check(directory=MIGRATIONS)
        assert db.session.execute(text("SHOW timezone")).scalar() == "UTC"


def test_review_upgrade_preserves_existing_words(app):
    # A private schema in the disposable test DB models a stage-5 installation.
    # Only upgrade forward; never downgrade or clear the shared test schema.
    schema = "migration_" + uuid4().hex
    with app.app_context():
        engine = db.engine
        with engine.begin() as connection:
            connection.execute(text(f'CREATE SCHEMA "{schema}"'))
    legacy = create_app({
        "TESTING": True, "SECRET_KEY": "migration-test-only",
        "SQLALCHEMY_DATABASE_URI": app.config["SQLALCHEMY_DATABASE_URI"],
        "SQLALCHEMY_ENGINE_OPTIONS": {"connect_args": {"options": f"-csearch_path={schema}"}},
    })
    try:
        with legacy.app_context():
            upgrade(directory=MIGRATIONS, revision="4a12bc34de56")
            db.session.execute(text("INSERT INTO users (id, email, password_hash) VALUES (1, 'legacy@example.com', 'unused')"))
            db.session.execute(text("""INSERT INTO words
                (id, user_id, term, reading, meaning, tags, normalized_term, normalized_reading)
                VALUES (1, 1, '食べる', 'たべる', '吃', '["舊資料"]', '食べる', 'たべる')"""))
            db.session.commit()
            upgrade(directory=MIGRATIONS, revision="6b23cd45ef67")
            db.session.execute(text("""INSERT INTO review_history
                (user_id, word_id, reviewed_at, meaning_recalled, reading_recalled)
                VALUES (1, 1, now() - interval '1 day', true, true),
                       (1, 1, now() - interval '2 days', false, false),
                       (1, 1, now() - interval '3 days', true, null)"""))
            db.session.commit()
            upgrade(directory=MIGRATIONS)
            word = db.session.get(Word, 1)
            assert (word.term, word.reading, word.meaning, word.tags) == ("食べる", "たべる", "吃", ["舊資料"])
            assert word.review_stage == 0 and word.last_reviewed_at is None
            assert word.next_review_at <= db.session.execute(text("SELECT now()")).scalar()
            history = db.session.scalars(db.select(ReviewHistory).order_by(ReviewHistory.id)).all()
            assert len(history) == 3
            assert all(row.reading_eligible is None for row in history)
            assert [row.reading_recalled for row in history] == [True, False, None]
        client = legacy.test_client()
        with client.session_transaction() as state:
            state["_user_id"] = "1"
            state["_fresh"] = True
            state["auth_expires_at"] = 4102444800
        result = client.get("/api/reviews/due")
        assert result.status_code == 200
        assert result.json["total_due"] == 1 and result.json["words"][0]["term"] == "食べる"
        report = client.get("/api/progress?range=all").json
        assert report["review_count"] == 3 and report["meaning_recall"]["recalled"] == 2
        assert report["reading_recall"] == {"recalled": 0, "total": 0, "rate": None}
        assert report["reading_unknown_count"] == 3
    finally:
        with legacy.app_context():
            db.session.remove()
            db.engine.dispose()
        with engine.begin() as connection:
            connection.execute(text(f'DROP SCHEMA "{schema}" CASCADE'))
