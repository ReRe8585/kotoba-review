from flask_migrate import check, upgrade
from sqlalchemy import inspect, text

from app.extensions import db
from conftest import MIGRATIONS


def test_current_migration_schema(app):
    with app.app_context():
        db.session.remove()
        upgrade(directory=MIGRATIONS)
        inspector = inspect(db.engine)
        assert set(inspector.get_table_names()) == {"users", "words", "alembic_version"}
        indexes = inspector.get_indexes("words")
        unique = next(index for index in indexes if index["name"] == "uq_words_active")
        assert unique["unique"]
        assert unique["column_names"] == ["user_id", "normalized_term", "normalized_reading"]
        assert "archived_at IS NULL" in str(unique["dialect_options"]["postgresql_where"])
        assert any(c["column_names"] == ["email"] for c in inspector.get_unique_constraints("users"))
        check(directory=MIGRATIONS)
        assert db.session.execute(text("SHOW timezone")).scalar() == "UTC"
