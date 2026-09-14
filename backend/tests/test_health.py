from sqlalchemy import event

from app import create_app
from app.extensions import db


def test_health_without_database_configuration(monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    app = create_app({"TESTING": True, "SECRET_KEY": "health-test-only"})
    with app.app_context():
        def forbid_connection(*args):
            raise AssertionError("Health must never connect to the database")
        event.listen(db.engine, "do_connect", forbid_connection)
        client = app.test_client()
        # A logged-in cookie must not accidentally load the user for public health.
        with client.session_transaction() as state:
            state["_user_id"] = "1"
            state["auth_expires_at"] = 9999999999
        response = client.get("/api/health")
        assert response.status_code == 200
        assert response.mimetype == "application/json"
        assert response.get_json() == {"status": "ok"}
