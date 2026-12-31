"""Exercise actual app startup and persistence on a new local CI PostgreSQL DB.

Run from the repo root: python -m scripts.ci_postgres_smoke
This script deliberately refuses anything except the isolated synthetic fixture.
It is not a production health/smoke test.
"""

from __future__ import annotations

import base64
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import time
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener
from uuid import uuid4

PROJECT_ROOT = Path(__file__).resolve().parents[1]
FIXTURE_URL = "postgresql://skillloop_ci:ci_only@127.0.0.1:5432/skillloop_ci"
FIXTURE_USERNAME = "skillloop_ci"
FIXTURE_PASSWORD = "ci_only"
API_PREFIX = "/api/v1"
AUTH_HEADER = "Basic " + base64.b64encode(
    f"{FIXTURE_USERNAME}:{FIXTURE_PASSWORD}".encode("ascii")
).decode("ascii")


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args: Any, **kwargs: Any) -> None:
        return None


OPENER = build_opener(ProxyHandler({}), _NoRedirect())


def require(condition: object, message: str) -> None:
    if not condition:
        raise RuntimeError(message)


def fixture_environment(environ: Mapping[str, str]) -> dict[str, str]:
    # Validate BEFORE importing the app or constructing any database engines.
    require(
        environ.get("SKILLLOOP_DATABASE_URL") == FIXTURE_URL,
        "Refusing smoke: only the exact local skillloop_ci fixture is allowed.",
    )
    for key in (
        "DATABASE_URL",
        "OFFERFORGE_DATABASE_URL",
        "SKILLLOOP_DATABASE_PATH",
        "OFFERFORGE_DATABASE_PATH",
    ):
        require(not environ.get(key), f"Refusing smoke: conflicting {key} is set.")
    # Do not inherit live application settings, provider keys or injection paths.
    result = {
        key: value
        for key, value in environ.items()
        if not key.startswith(("SKILLLOOP_", "OFFERFORGE_", "OPENAI_", "OPENROUTER_", "PG"))
        and key not in {"DATABASE_URL", "PYTHONPATH", "PYTHONHOME"}
    }
    result.update(
        SKILLLOOP_DATABASE_URL=FIXTURE_URL,
        SKILLLOOP_AUTO_SEED_ON_STARTUP="false",
        SKILLLOOP_AUTH_ENABLED="true",
        SKILLLOOP_AUTH_USERNAME=FIXTURE_USERNAME,
        SKILLLOOP_AUTH_PASSWORD=FIXTURE_PASSWORD,
        SKILLLOOP_AI_SCORE_PROVIDER="rule",
    )
    return result


def verify_empty_postgres_fixture(env: dict[str, str]) -> None:
    # A separate process prevents existing imported settings/engines leaking in.
    program = """
from sqlalchemy import text
from app.db.session import engine

if engine.dialect.name != 'postgresql' or engine.dialect.driver != 'psycopg2':
    raise RuntimeError('Expected the app to select PostgreSQL + psycopg2')
with engine.connect() as connection:
    row = connection.execute(text('SELECT current_database(), current_user')).one()
    if tuple(row) != ('skillloop_ci', 'skillloop_ci'):
        raise RuntimeError('Wrong database identity; no writes performed')
    version = connection.execute(text('SHOW server_version_num')).scalar_one()
    if not 160000 <= int(version) < 170000:
        raise RuntimeError('Expected PostgreSQL 16 fixture')
    existing_tables = connection.execute(text(
        "SELECT count(*) FROM pg_catalog.pg_tables WHERE schemaname = 'public'"
    )).scalar_one()
    if existing_tables != 0:
        raise RuntimeError('Fixture is not empty; refusing to alter it')
print(f'Connected to empty PostgreSQL {version} using {engine.dialect.driver}')
engine.dispose()
"""
    subprocess.run(
        [sys.executable, "-c", program],
        env=env,
        cwd=PROJECT_ROOT,
        check=True,
        timeout=20,
    )


def request_json(
    port: int,
    path: str,
    expected_status: int = 200,
    payload: dict[str, Any] | None = None,
    *,
    authenticated: bool = True,
) -> dict[str, Any]:
    require(path.startswith("/"), "Expected a local absolute path")
    headers = {"Accept": "application/json"}
    if authenticated:
        headers["Authorization"] = AUTH_HEADER
    data = None
    if payload is not None:
        headers["Content-Type"] = "application/json"
        data = json.dumps(payload).encode("utf-8")
    request = Request(f"http://127.0.0.1:{port}{path}", data=data, headers=headers)
    try:
        response = OPENER.open(request, timeout=3)
    except HTTPError as error:
        response = error
    with response:
        status = response.code
        body = response.read(1024 * 1024)
    require(status == expected_status, f"{path}: expected HTTP {expected_status}, got {status}")
    result = json.loads(body)
    require(isinstance(result, dict), f"{path}: expected an object response")
    return result


def available_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


@contextmanager
def running_app(env: dict[str, str]) -> Iterator[int]:
    port = available_port()
    with tempfile.TemporaryFile(mode="w+t", encoding="utf-8") as log:
        process = subprocess.Popen(
            [sys.executable, "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", str(port)],
            cwd=PROJECT_ROOT,
            env=env,
            stdout=log,
            stderr=subprocess.STDOUT,
        )
        try:
            deadline = time.monotonic() + 25
            while time.monotonic() < deadline:
                require(process.poll() is None, "Uvicorn exited before startup completed")
                try:
                    health = request_json(port, API_PREFIX + "/health", authenticated=False)
                except (URLError, TimeoutError, ConnectionError):
                    time.sleep(0.2)
                    continue
                require(health == {"status": "ok", "service": "SkillLoop"}, "Unexpected health response")
                break
            else:
                raise RuntimeError("Uvicorn readiness timed out")
            yield port
            require(process.poll() is None, "Uvicorn exited during smoke")
        except Exception:
            log.seek(0)
            print("Uvicorn log (synthetic settings only):", file=sys.stderr)
            print(log.read()[-8000:], file=sys.stderr)
            raise
        finally:
            if process.poll() is None:
                process.terminate()
                try:
                    process.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait(timeout=5)


def run_smoke(environ: Mapping[str, str]) -> None:
    env = fixture_environment(environ)
    verify_empty_postgres_fixture(env)
    sentinel = f"release-gate-{uuid4()}"
    card_input = {
        "title": sentinel,
        "category": "python",
        "core_knowledge": "A synthetic release-gate fixture.",
        "question": "What does this isolated database smoke test verify?",
        "reference_answer": "Application startup and persisted records.",
        "source_reference": "ci-release-gate",
    }
    answer = f"persisted-{sentinel}"

    with running_app(env) as port:
        request_json(port, API_PREFIX + "/cards", 401, authenticated=False)
        card = request_json(port, API_PREFIX + "/cards", 201, card_input)
        card_id = card.get("id")
        require(type(card_id) is int and card_id > 0, "Missing valid created card ID")
        card_path = f"{API_PREFIX}/cards/{card_id}"
        readback = request_json(port, card_path)
        require(readback.get("id") == card_id, "Card readback ID mismatch")
        require(all(readback.get(k) == v for k, v in card_input.items()), "Card readback content mismatch")
        attempt = request_json(
            port,
            API_PREFIX + "/practice-attempts",
            201,
            {"knowledge_card_id": card_id, "rating": "correct_explain", "user_answer": answer, "elapsed_seconds": 1},
        )
        attempt_id = attempt["attempt"].get("id")
        require(type(attempt_id) is int and attempt_id > 0, "Missing valid created attempt ID")
        require(attempt["attempt"].get("knowledge_card_id") == card_id, "Attempt card ID mismatch")
        require(attempt["attempt"].get("user_answer") == answer, "Attempt answer mismatch")
        require(attempt["card"].get("id") == card_id, "Returned card ID mismatch")
        print("PASS: authenticated HTTP create/read card and practice attempt")

    with running_app(env) as port:
        readback = request_json(port, card_path)
        require(readback.get("id") == card_id, "Card ID changed after restart")
        require(all(readback.get(k) == v for k, v in card_input.items()), "Card content changed after restart")
        cards = request_json(port, API_PREFIX + "/cards")
        require(cards.get("total") == 1 and len(cards["items"]) == 1, "Unexpected card count after restart")
        history = request_json(port, API_PREFIX + "/reviews/history")["items"]
        require(len(history) == 1, "Unexpected history count after restart")
        item = history[0]
        require(item.get("attempt_id") == attempt_id, "Attempt ID changed after restart")
        require(item.get("user_answer") == answer, "Attempt answer changed after restart")
        require(item.get("rating") == "correct_explain", "Attempt rating changed after restart")
        require(item["card"].get("id") == card_id, "History links wrong card after restart")
        print("PASS: fresh Uvicorn process read the exact card and attempt from PostgreSQL")


if __name__ == "__main__":
    run_smoke(os.environ)
