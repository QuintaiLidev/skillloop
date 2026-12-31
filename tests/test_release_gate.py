from __future__ import annotations

import pytest
from sqlalchemy import create_engine

from tests import conftest
from scripts import check_release_dependencies as dependencies
from scripts import ci_postgres_smoke as smoke


@pytest.mark.parametrize(
    "url",
    [
        None,
        "postgresql://skillloop_ci:ci_only@db.example.invalid:5432/skillloop_ci",
        "postgresql://skillloop_ci:ci_only@127.0.0.1:5433/skillloop_ci",
        "postgresql://skillloop_ci:ci_only@127.0.0.1:5432/existing_db",
        "sqlite:///:memory:",
    ],
)
def test_smoke_rejects_non_fixture_before_db_probe(monkeypatch, url):
    def unsafe_probe(*args):
        pytest.fail("database probe must not be called for outside fixture")

    monkeypatch.setattr(smoke, "verify_empty_postgres_fixture", unsafe_probe)
    env = {} if url is None else {"SKILLLOOP_DATABASE_URL": url}
    with pytest.raises(RuntimeError, match="only the exact local"):
        smoke.run_smoke(env)


@pytest.mark.parametrize("key", ["DATABASE_URL", "OFFERFORGE_DATABASE_URL", "SKILLLOOP_DATABASE_PATH", "OFFERFORGE_DATABASE_PATH"])
def test_smoke_rejects_conflicting_database_settings(key):
    with pytest.raises(RuntimeError, match=key):
        smoke.fixture_environment({"SKILLLOOP_DATABASE_URL": smoke.FIXTURE_URL, key: "unexpected"})


def test_smoke_does_not_inherit_live_scoring_or_auth_settings():
    env = smoke.fixture_environment(
        {
            "SKILLLOOP_DATABASE_URL": smoke.FIXTURE_URL,
            "SKILLLOOP_AUTO_SEED_ON_STARTUP": "true",
            "SKILLLOOP_AUTH_ENABLED": "false",
            "SKILLLOOP_AUTH_PASSWORD": "not-the-fixture",
            "SKILLLOOP_AI_SCORE_PROVIDER": "ai",
            "OPENAI_API_KEY": "synthetic-not-the-fixture",
            "OPENROUTER_API_KEY": "synthetic-not-the-fixture",
            "PGSERVICE": "not-the-fixture",
            "OFFERFORGE_APP_NAME": "not-the-fixture",
            "PYTHONPATH": "not-the-fixture",
        }
    )
    assert env == {
        "SKILLLOOP_DATABASE_URL": smoke.FIXTURE_URL,
        "SKILLLOOP_AUTO_SEED_ON_STARTUP": "false",
        "SKILLLOOP_AUTH_ENABLED": "true",
        "SKILLLOOP_AUTH_USERNAME": smoke.FIXTURE_USERNAME,
        "SKILLLOOP_AUTH_PASSWORD": smoke.FIXTURE_PASSWORD,
        "SKILLLOOP_AI_SCORE_PROVIDER": "rule",
    }


@pytest.mark.parametrize("url", ["sqlite:///:memory:", "postgresql+psycopg2://synthetic:bad@127.0.0.1:1/disallowed"])
def test_pytest_database_guard_rejects_an_unrelated_engine(url):
    engine = create_engine(url)
    try:
        with pytest.raises(RuntimeError, match="disposable pytest SQLite"):
            conftest._assert_disposable_database(engine)
    finally:
        engine.dispose()


def test_dependency_guard_fails_on_stale_direct_lock(tmp_path, monkeypatch):
    (tmp_path / "requirements.in").write_text("fake-package>=2,<3\n")
    (tmp_path / "requirements-dev.in").write_text("-r requirements.in\n")
    monkeypatch.setattr(dependencies, "ROOT", tmp_path)
    monkeypatch.setattr(dependencies, "version", lambda _: "1.0")
    with pytest.raises(RuntimeError, match="Stale lock"):
        dependencies.validate()


def test_dependency_guard_fails_on_missing_direct_package(tmp_path, monkeypatch):
    (tmp_path / "requirements.in").write_text("fake-missing-package>=1\n")
    (tmp_path / "requirements-dev.in").write_text("-r requirements.in\n")
    monkeypatch.setattr(dependencies, "ROOT", tmp_path)

    def missing(_):
        raise dependencies.PackageNotFoundError("fake-missing-package")

    monkeypatch.setattr(dependencies, "version", missing)
    with pytest.raises(RuntimeError, match="Lock missing declared dependency"):
        dependencies.validate()
