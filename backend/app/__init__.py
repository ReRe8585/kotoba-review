import os
from datetime import timedelta

from flask import Flask, request
from flask_wtf.csrf import CSRFError
from sqlalchemy import URL
from sqlalchemy.exc import SQLAlchemyError
from werkzeug.exceptions import HTTPException

from .extensions import csrf, db, login_manager, migrate


def create_app(config=None):
    app = Flask(__name__)
    app.config.from_mapping(
        SECRET_KEY=os.environ.get("SECRET_KEY"),
        SQLALCHEMY_DATABASE_URI=os.environ.get("DATABASE_URL") or URL.create(
            "postgresql+psycopg",
            username=os.environ.get("POSTGRES_USER", "kotoba"),
            password=os.environ.get("POSTGRES_PASSWORD"),
            host=os.environ.get("DB_HOST", "localhost"),
            database=os.environ.get("POSTGRES_DB", "kotoba_review"),
        ),
        SQLALCHEMY_ENGINE_OPTIONS={"pool_pre_ping": True, "connect_args": {"connect_timeout": 3}},
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
        SESSION_COOKIE_SECURE=os.environ.get("SESSION_COOKIE_SECURE", "false").lower() == "true",
        PERMANENT_SESSION_LIFETIME=timedelta(hours=24),
        SESSION_REFRESH_EACH_REQUEST=False,
        MAX_CONTENT_LENGTH=16 * 1024,
    )
    if config:
        app.config.update(config)
    if not app.config["SECRET_KEY"]:
        raise RuntimeError("SECRET_KEY must be configured")

    db.init_app(app)
    migrate.init_app(app, db)
    login_manager.init_app(app)

    @app.before_request
    def import_request_limit():
        # Must run BEFORE CSRFProtect: CSRF reads request.form and parses multipart.
        # Flask 3.1 supports per-request limits. The default remains 16 KiB.
        if request.endpoint == "csv_import.import_words" and request.method == "POST":
            request.max_content_length = 1024 * 1024 + 64 * 1024
            request.max_form_parts = 2

    csrf.init_app(app)

    from .auth import auth
    app.register_blueprint(auth)
    from .words import words
    app.register_blueprint(words)
    from .csv_import import csv_import
    app.register_blueprint(csv_import)
    from .reviews import reviews
    app.register_blueprint(reviews)
    from .progress import progress
    app.register_blueprint(progress)

    @app.get("/api/health")
    def health():
        return {"status": "ok"}

    @app.errorhandler(CSRFError)
    def csrf_error(error):
        return {"error": {"code": "csrf_failed", "message": "驗證已失效，請重試。"}}, 400

    @app.errorhandler(SQLAlchemyError)
    def database_error(error):
        db.session.rollback()
        # Do not log SQL parameters: they can include account data.
        app.logger.error("Database request failed (%s)", type(error).__name__)
        return {"error": {"code": "database_unavailable", "message": "服務暫時無法使用，請稍後再試。"}}, 503

    @app.errorhandler(HTTPException)
    def http_error(error):
        return {"error": {"code": "request_failed", "message": error.name}}, error.code

    @app.after_request
    def prevent_private_cache(response):
        if request.path in {"/api/me", "/api/progress"} or request.path.startswith(("/api/auth/", "/api/words", "/api/reviews")):
            response.headers["Cache-Control"] = "no-store"
        return response

    return app
