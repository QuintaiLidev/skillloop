from __future__ import annotations

from typing import Any

import pytest
from sqlalchemy.engine import make_url

from app.core.config import load_settings

from app.db import session as db_session_module


def test_sqlite_engine_options_include_check_same_thread() -> None:
    options = db_session_module.build_engine_options("sqlite:///data/offerforge.db")

    assert options["future"] is True
    assert options["connect_args"] == {"check_same_thread": False}


def test_postgresql_engine_options_do_not_include_sqlite_connect_args() -> None:
    options = db_session_module.build_engine_options(
        "postgresql://user:pass@db.example.com/offerforge"
    )

    assert options["future"] is True
    assert options["pool_pre_ping"] is True
    assert options["pool_recycle"] == 1800
    assert "connect_args" not in options


def test_create_database_engine_passes_postgresql_url_without_sqlite_options(
    monkeypatch,
) -> None:
    captured: dict[str, Any] = {}
    sentinel_engine = object()

    def fake_create_engine(database_url: str, **kwargs: Any) -> object:
        captured["database_url"] = database_url
        captured["kwargs"] = kwargs
        return sentinel_engine

    monkeypatch.setattr(db_session_module, "create_engine", fake_create_engine)

    engine = db_session_module.create_database_engine(
        "postgresql://user:pass@db.example.com/offerforge"
    )

    assert engine is sentinel_engine
    assert captured["database_url"] == (
        "postgresql+psycopg2://user:pass@db.example.com/offerforge"
    )
    assert captured["kwargs"] == {
        "future": True,
        "pool_pre_ping": True,
        "pool_recycle": 1800,
    }


@pytest.mark.parametrize("scheme", ["postgresql", "postgres", "postgresql+psycopg2"])
def test_postgresql_engine_loads_installed_driver_without_connection(scheme: str) -> None:
    # A disposable example URL; create_engine loads the dialect/driver but never
    # connects until a connection is requested. Preserve all URL components.
    raw = f"{scheme}://user:p%40ss@127.0.0.1:5432/example?sslmode=require&application_name=skillloop"
    settings = load_settings({"SKILLLOOP_DATABASE_URL": raw})
    expected = make_url(
        "postgresql+psycopg2://user:p%40ss@127.0.0.1:5432/example"
        "?sslmode=require&application_name=skillloop"
    )
    engine = db_session_module.create_database_engine(settings.database_url)
    try:
        assert engine.dialect.driver == "psycopg2"
        assert engine.url == expected
    finally:
        engine.dispose()


@pytest.mark.parametrize("url", [
    "postgresql+psycopg://user:pass@db.example.com/offerforge",
    "postgresql+psycopg2://user:pass@db.example.com/offerforge",
    "sqlite:///:memory:",
])
def test_other_explicit_drivers_and_sqlite_unchanged(monkeypatch, url: str) -> None:
    captured = []
    monkeypatch.setattr(db_session_module, "create_engine",
                        lambda actual, **kwargs: captured.append(actual))
    db_session_module.create_database_engine(url)
    assert captured == [url]
