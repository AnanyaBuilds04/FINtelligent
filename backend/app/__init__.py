"""FINtelligent Flask application factory."""

import logging
import os
from pathlib import Path

from dotenv import load_dotenv
from flask import Flask, request, send_from_directory
from sqlalchemy import event
from sqlalchemy.engine import Engine
from werkzeug.exceptions import HTTPException
from werkzeug.middleware.proxy_fix import ProxyFix

from app.config import DevelopmentConfig, ProductionConfig, TestingConfig
from app.extensions import cors, db, limiter, migrate
from app.utils.responses import err
from app.utils.security import verify_csrf_token

BASE_DIR = Path(__file__).resolve().parents[2]
FRONTEND_DIR = BASE_DIR / "frontend"

CONFIG_MAP = {
    "development": DevelopmentConfig,
    "testing": TestingConfig,
    "production": ProductionConfig,
}

PAGE_ROUTES = {
    "/": "index.html",
    "/index.html": "index.html",
    "/register": "register.html",
    "/register.html": "register.html",
    "/login": "login.html",
    "/login.html": "login.html",
    "/dashboard": "dashboard.html",
    "/dashboard.html": "dashboard.html",
    "/salary-planner": "salary-planner.html",
    "/salary-planner.html": "salary-planner.html",
    "/budget-manager": "budget-manager.html",
    "/budget-manager.html": "budget-manager.html",
    "/bills-emi": "bills-emi.html",
    "/bills-emi.html": "bills-emi.html",
    "/benefits-finder": "benefits-finder.html",
    "/benefits-finder.html": "benefits-finder.html",
    "/fraud-guardian": "fraud-guardian.html",
    "/fraud-guardian.html": "fraud-guardian.html",
    "/profile": "profile.html",
    "/profile.html": "profile.html",
}

CSRF_EXEMPT_ENDPOINTS = {
    "/api/v1/auth/login",
    "/api/v1/auth/register",
}


def create_app(env_name: str | None = None, config_overrides: dict | None = None) -> Flask:
    load_dotenv(BASE_DIR / ".env")

    selected = (env_name or os.environ.get("FLASK_ENV") or "development").lower()
    cfg_cls = CONFIG_MAP.get(selected, DevelopmentConfig)

    app = Flask(
        __name__,
        static_folder=str(FRONTEND_DIR),
        static_url_path="",
    )
    app.config.from_object(cfg_cls() if selected == "production" else cfg_cls)
    if config_overrides:
        app.config.update(config_overrides)

    if selected == "production" or os.environ.get("RENDER"):
        app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1)

    # Configure structured logging without sensitive payloads
    logging.basicConfig(
        level=logging.INFO if not app.config.get("DEBUG") else logging.DEBUG,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )

    db.init_app(app)
    if app.config["SQLALCHEMY_DATABASE_URI"].startswith("sqlite"):
        @event.listens_for(Engine, "connect")
        def _set_sqlite_pragma(dbapi_connection, connection_record):
            if dbapi_connection.__class__.__module__.startswith("sqlite3"):
                cursor = dbapi_connection.cursor()
                cursor.execute("PRAGMA foreign_keys=ON")
                cursor.close()

    migrate.init_app(app, db, directory=str(BASE_DIR / "backend" / "migrations"))
    limiter.init_app(app)
    cors.init_app(
        app,
        resources={r"/api/v1/*": {"origins": app.config.get("CORS_ORIGINS", [])}},
        supports_credentials=True,
    )

    # Import models so Alembic sees all metadata
    from app import models  # noqa: F401
    from app.blueprints.auth import auth_bp
    from app.blueprints.budget import budget_bp
    from app.blueprints.dashboard import dashboard_bp
    from app.blueprints.fraud import fraud_bp
    from app.blueprints.obligations import obligations_bp
    from app.blueprints.salary import salary_bp
    from app.blueprints.schemes import schemes_bp

    for bp in (auth_bp, dashboard_bp, salary_bp, budget_bp, obligations_bp, schemes_bp, fraud_bp):
        app.register_blueprint(bp)

    @app.before_request
    def enforce_csrf_on_mutations():
        if request.path.startswith("/api/v1/") and request.method in {"POST", "PUT", "PATCH", "DELETE"}:
            if request.path in CSRF_EXEMPT_ENDPOINTS:
                return None
            if not verify_csrf_token():
                return err("CSRF_ERROR", "Missing or invalid CSRF token. Refresh and try again.", 403)
        return None

    @app.after_request
    def add_security_headers(response):
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        response.headers["Permissions-Policy"] = "geolocation=(), microphone=(), camera=()"
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; "
            "script-src 'self' https://cdn.jsdelivr.net; "
            "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; "
            "font-src 'self' https://fonts.gstatic.com; "
            "img-src 'self' data:; "
            "connect-src 'self'; "
            "frame-ancestors 'none';"
        )
        if request.path.startswith("/api/"):
            response.headers["Cache-Control"] = "no-store"
        return response

    @app.get("/api/v1/health")
    def health():
        return {"success": True, "data": {"status": "ok", "service": "FINtelligent API"}, "error": None}

    def _serve_page(filename: str):
        return send_from_directory(FRONTEND_DIR, filename)

    for route_path, filename in PAGE_ROUTES.items():
        endpoint_name = f"page_{filename.replace('.', '_')}_{route_path.strip('/').replace('/', '_') or 'root'}"
        app.add_url_rule(
            route_path,
            endpoint=endpoint_name,
            view_func=lambda fn=filename: _serve_page(fn),
            methods=["GET"],
        )

    @app.errorhandler(404)
    def handle_404(e):
        if request.path.startswith("/api/"):
            return err("NOT_FOUND", "The requested resource was not found.", 404)
        return send_from_directory(FRONTEND_DIR, "index.html"), 404

    @app.errorhandler(413)
    def handle_413(e):
        return err("PAYLOAD_TOO_LARGE", "Request payload exceeds the 1 MB limit.", 413)

    @app.errorhandler(429)
    def handle_429(e):
        return err("RATE_LIMITED", "Too many requests. Please slow down and try again shortly.", 429)

    @app.errorhandler(HTTPException)
    def handle_http_exc(e: HTTPException):
        if request.path.startswith("/api/"):
            return err("HTTP_ERROR", e.description or "Request could not be processed.", e.code or 400)
        return e

    @app.errorhandler(Exception)
    def handle_unexpected(e: Exception):
        app.logger.exception("Unhandled server exception on %s", request.path)
        if request.path.startswith("/api/"):
            return err("INTERNAL_ERROR", "An unexpected server error occurred.", 500)
        return "An unexpected error occurred.", 500

    @app.cli.command("seed")
    def seed_command():
        """Seed default expense categories and verified government schemes."""
        from app.services.seed_service import seed_all

        result = seed_all()
        print(f"Seeded successfully: {result}")

    @app.cli.command("init-db")
    def init_db_command():
        """Idempotently create database tables and seed default categories and schemes."""
        from app.services.seed_service import seed_all

        db.create_all()
        result = seed_all()
        print(f"Database initialized and seeded: {result}")

    return app
