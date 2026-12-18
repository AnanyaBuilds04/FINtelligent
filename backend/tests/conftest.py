"""Pytest fixtures for FINtelligent backend test suite."""

import sys
from pathlib import Path

import pytest
from sqlalchemy import event
from sqlalchemy.engine import Engine

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app import create_app  # noqa: E402
from app.extensions import db  # noqa: E402
from app.services.seed_service import seed_all  # noqa: E402


@event.listens_for(Engine, "connect")
def _enable_sqlite_fks(dbapi_connection, connection_record):
    if dbapi_connection.__class__.__module__.startswith("sqlite3"):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()


@pytest.fixture()
def app():
    test_app = create_app(
        "testing",
        config_overrides={
            "SQLALCHEMY_DATABASE_URI": "sqlite:///:memory:",
            "RATELIMIT_ENABLED": False,
        },
    )
    with test_app.app_context():
        db.create_all()
        seed_all()
        yield test_app
        db.session.remove()
        db.drop_all()


@pytest.fixture()
def rate_limited_app():
    test_app = create_app(
        "testing",
        config_overrides={
            "SQLALCHEMY_DATABASE_URI": "sqlite:///:memory:",
            "RATELIMIT_ENABLED": True,
        },
    )
    with test_app.app_context():
        db.create_all()
        seed_all()
        yield test_app
        db.session.remove()
        db.drop_all()


@pytest.fixture()
def client(app):
    return app.test_client()


def register_user(client, email="aarav@example.in", password="StrongPassword@123", full_name="Aarav Sharma", state="Karnataka"):
    resp = client.post(
        "/api/v1/auth/register",
        json={"full_name": full_name, "email": email, "password": password, "state": state},
    )
    assert resp.status_code == 201, resp.get_json()
    data = resp.get_json()["data"]
    return data["user"], data["csrf_token"]
