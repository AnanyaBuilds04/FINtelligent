"""Render deployment readiness tests: DB URL normalization, PostgreSQL DDL compilation, ProxyFix, and init-db CLI."""

from sqlalchemy.dialects import postgresql
from sqlalchemy.schema import CreateTable

from app import create_app
from app.config import _normalize_database_url, _parse_origins
from app.extensions import db


def test_postgres_url_normalization_and_render_cors(monkeypatch):
    assert _normalize_database_url("postgres://u:p@host:5432/db") == "postgresql+psycopg://u:p@host:5432/db"
    assert _normalize_database_url("postgresql://u:p@host:5432/db") == "postgresql+psycopg://u:p@host:5432/db"
    assert _normalize_database_url("mysql+pymysql://u:p@host:3306/db") == "mysql+pymysql://u:p@host:3306/db"

    monkeypatch.setenv("RENDER_EXTERNAL_URL", "https://fintelligent.onrender.com/")
    origins = _parse_origins(None)
    assert "https://fintelligent.onrender.com" in origins


def test_all_models_compile_cleanly_for_postgresql(app):
    pg_dialect = postgresql.dialect()
    with app.app_context():
        for table in db.metadata.sorted_tables:
            ddl = str(CreateTable(table).compile(dialect=pg_dialect))
            assert "CREATE TABLE" in ddl


def test_proxy_fix_and_init_db_cli(monkeypatch):
    monkeypatch.setenv("RENDER", "true")
    test_app = create_app(
        "testing",
        config_overrides={"SQLALCHEMY_DATABASE_URI": "sqlite:///:memory:"},
    )
    assert test_app.wsgi_app.__class__.__name__ == "ProxyFix"

    runner = test_app.test_cli_runner()
    res = runner.invoke(args=["init-db"])
    assert res.exit_code == 0
    assert "Database initialized and seeded" in res.output
