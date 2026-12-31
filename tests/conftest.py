import psycopg
import pytest
from alembic import command
from alembic.config import Config

from app.config import settings
from app.engine import store

ADMIN = "postgresql://research:research@127.0.0.1:5433/research"


@pytest.fixture
def db(monkeypatch):
    with psycopg.connect(ADMIN, autocommit=True) as conn:
        if not conn.execute("SELECT 1 FROM pg_database WHERE datname='research_test'").fetchone():
            conn.execute("CREATE DATABASE research_test")

    monkeypatch.setattr(settings, "database_url", ADMIN + "_test")
    monkeypatch.setattr(store, "BACKOFF_BASE", 0)

    command.upgrade(Config("alembic.ini"), "head")

    with psycopg.connect(settings.database_url) as conn:
        conn.execute("TRUNCATE runs, artifacts, rate_slots RESTART IDENTITY CASCADE")
