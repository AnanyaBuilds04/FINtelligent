"""Application configuration for FINtelligent."""

import os
import secrets
from datetime import timedelta
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parents[2]
load_dotenv(BASE_DIR / ".env")


def _parse_bool(value: str | None, default: bool = False) -> bool:
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def _parse_origins(value: str | None) -> list[str]:
    origins = (
        [item.strip() for item in value.split(",") if item.strip()]
        if value
        else ["http://127.0.0.1:5000", "http://localhost:5000"]
    )
    render_url = (os.environ.get("RENDER_EXTERNAL_URL") or "").strip().rstrip("/")
    if render_url and render_url not in origins:
        origins.append(render_url)
    return origins


def _normalize_database_url(url: str) -> str:
    if url.startswith("postgres://"):
        return "postgresql+psycopg://" + url[len("postgres://"):]
    if url.startswith("postgresql://"):
        return "postgresql+psycopg://" + url[len("postgresql://"):]
    return url


def _resolve_project_path(raw: str | None, default: Path) -> str:
    if not raw or not raw.strip():
        return str(default)
    p = Path(raw.strip())
    return str(p if p.is_absolute() else (BASE_DIR / p).resolve())


class BaseConfig:
    SECRET_KEY = os.environ.get("SECRET_KEY") or secrets.token_hex(32)
    SQLALCHEMY_DATABASE_URI = _normalize_database_url(
        os.environ.get(
            "DATABASE_URL",
            "mysql+pymysql://root:@127.0.0.1:3306/fintelligent?charset=utf8mb4",
        )
    )
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    SQLALCHEMY_ENGINE_OPTIONS = (
        {}
        if SQLALCHEMY_DATABASE_URI.startswith("sqlite")
        else {"pool_pre_ping": True, "pool_recycle": 1800}
    )

    SESSION_COOKIE_NAME = "fintelligent_session"
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = os.environ.get("SESSION_COOKIE_SAMESITE", "Lax")
    SESSION_COOKIE_SECURE = _parse_bool(os.environ.get("SESSION_COOKIE_SECURE"), False)
    PERMANENT_SESSION_LIFETIME = timedelta(hours=8)

    CORS_ORIGINS = _parse_origins(os.environ.get("CORS_ORIGINS"))
    RATELIMIT_STORAGE_URI = os.environ.get("RATELIMIT_STORAGE_URI", "memory://")
    RATELIMIT_HEADERS_ENABLED = True

    FRAUD_MODEL_PATH = _resolve_project_path(
        os.environ.get("FRAUD_MODEL_PATH"), BASE_DIR / "ml" / "fraud_model.pkl"
    )
    FRAUD_GUARDIAN_MODULE = _resolve_project_path(
        os.environ.get("FRAUD_GUARDIAN_MODULE"), BASE_DIR / "ml" / "fraud_guardian.py"
    )
    FRAUD_MODEL_VERSION = os.environ.get("FRAUD_MODEL_VERSION", "sms-spam-logreg-v1")
    MAX_CONTENT_LENGTH = 1 * 1024 * 1024  # 1 MB request cap

    # Brute-force protection
    LOGIN_MAX_FAILURES = 5
    LOGIN_LOCKOUT_MINUTES = 15


class DevelopmentConfig(BaseConfig):
    DEBUG = _parse_bool(os.environ.get("FLASK_DEBUG"), False)


class TestingConfig(BaseConfig):
    TESTING = True
    DEBUG = False
    SQLALCHEMY_DATABASE_URI = os.environ.get(
        "TEST_DATABASE_URL", "sqlite:///:memory:"
    )
    SQLALCHEMY_ENGINE_OPTIONS = {}
    RATELIMIT_ENABLED = True
    SESSION_COOKIE_SECURE = False


class ProductionConfig(BaseConfig):
    DEBUG = False
    SESSION_COOKIE_SECURE = True

    def __init__(self) -> None:
        if not os.environ.get("SECRET_KEY"):
            raise RuntimeError("SECRET_KEY environment variable must be set in production.")
        if not os.environ.get("DATABASE_URL"):
            raise RuntimeError("DATABASE_URL environment variable must be set in production.")
