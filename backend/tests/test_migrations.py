from flask_migrate import check, downgrade, upgrade
from sqlalchemy import inspect, text

from app.extensions import db
from conftest import MIGRATIONS


def test_migration_roundtrip_on_disposable_database(app):
    with app.app_context():
        db.session.remove()
        downgrade(directory=MIGRATIONS, revision="base")
        assert "users" not in inspect(db.engine).get_table_names()
        upgrade(directory=MIGRATIONS)
        upgrade(directory=MIGRATIONS)
        inspector = inspect(db.engine)
        assert set(inspector.get_table_names()) == {"users", "alembic_version"}
        assert any(c["column_names"] == ["email"] for c in inspector.get_unique_constraints("users"))
        check(directory=MIGRATIONS)
        assert db.session.execute(text("SHOW timezone")).scalar() == "UTC"
