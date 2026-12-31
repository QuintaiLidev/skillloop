import secrets

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.api import web_login
from app.api.technical import assessor_factory
from app.core.config import get_settings, load_settings
from app.main import create_app
from app.models import KnowledgeCard, PracticeAttempt
from app.services.seed import seed_knowledge_cards_if_empty
from tests.test_technical import Controlled, SEED, URL, request as technical_request

ORIGIN = "https://study.test"
SAME = {"Origin": ORIGIN}
CARDS = "/api/v1/cards"
PRACTICE = "/api/v1/practice-attempts"
COOKIE = web_login.COOKIE


@pytest.fixture
def account(monkeypatch, db_session):
    credentials = {"username": "synthetic-user", "password": secrets.token_urlsafe()}
    for key, value in dict(AUTH_ENABLED="true", WEB_LOGIN="true", WEB_ORIGIN=ORIGIN,
                           AUTH_USERNAME=credentials["username"],
                           AUTH_PASSWORD=credentials["password"]).items():
        monkeypatch.setenv("SKILLLOOP_" + key, value)
    get_settings.cache_clear()
    try:
        with TestClient(create_app(), base_url=ORIGIN, follow_redirects=False) as client:
            yield client, credentials
    finally:
        get_settings.cache_clear()


def login(account):
    client, credentials = account
    result = client.post("/login", headers=SAME, data=credentials)
    assert result.status_code == 303 and result.headers["location"] == "/app"
    return result


@pytest.mark.parametrize("path", [CARDS, "/docs", "/openapi.json", "/api/v1/reviews/today"])
def test_boundary(account, path):
    client, credentials = account
    assert client.get("/api/v1/health").status_code == 200
    assert client.get(path).status_code == 401
    assert client.get(path, auth=("invalid", "invalid")).status_code == 401
    assert client.get(path, auth=tuple(credentials.values())).status_code == 200
    assert client.get(path, headers={"Cookie": COOKIE + "=fake"}).status_code == 401
    login(account)
    assert client.get(path).status_code == 200
    assert client.get(path, headers={"Authorization": "Bearer fake"}).status_code == 401
    assert client.get(path, auth=("invalid", "invalid")).status_code == 401


def test_login_and_logout(account, caplog):
    client, credentials = account
    response = client.get("/app?next=https://evil.test")
    assert response.status_code == 303 and response.headers["location"] == "/login"
    form = client.get("/login")
    assert 'autocomplete="username"' in form.text and 'autocomplete="current-password"' in form.text
    assert "form-action 'self'" in form.headers["content-security-policy"]
    assert client.post("/login?next=//evil.test", headers=SAME, data=credentials).status_code == 400
    bad = client.post("/login", headers=SAME, data={**credentials, "password": "bad-input"})
    assert bad.status_code == 401 and "bad-input" not in bad.text and COOKIE not in client.cookies
    client.cookies.set(COOKIE, "preset", domain="study.test")
    result = login(account)
    for option in ("HttpOnly", "Secure", "SameSite=strict", "Max-Age=28800", "Path=/"):
        assert option in result.headers["set-cookie"]
    assert "Domain=" not in result.headers["set-cookie"]
    old = client.cookies[COOKIE]
    assert len(old) >= 43 and old != "preset"
    login(account)
    current = client.cookies[COOKIE]
    assert current != old
    app = client.get("/app")
    assert 'action="/logout"' in app.text and current not in app.text
    assert client.get("/logout").status_code == 403
    logout = client.post("/logout", headers=SAME)
    assert logout.status_code == 303 and "Max-Age=0" in logout.headers["set-cookie"]
    assert COOKIE not in client.cookies
    for token in (old, current):
        assert client.get(CARDS, headers={"Cookie": COOKIE + "=" + token}).status_code == 401
    for response in (form, bad, result, app, logout):
        assert response.headers["cache-control"] == "no-store"
        assert "www-authenticate" not in response.headers
        for secret in credentials.values():
            assert secret not in response.text + repr(response.headers) + caplog.text


@pytest.mark.parametrize("origin", [None, "null", ORIGIN + ".evil.test", "http://study.test"])
def test_csrf(account, origin):
    client, credentials = account
    headers = {"Origin": origin} if origin else {}
    assert client.post("/login", data=credentials, headers=headers).status_code == 403
    assert client.post(URL, content="{").status_code == 401
    login(account)
    for path in (PRACTICE, URL, "/logout", "/api/v1/answer-arena/score"):
        assert client.post(path, json={}, headers=headers).status_code == 403
    assert client.patch(CARDS + "/1", json={}, headers=headers).status_code == 403
    assert client.get(CARDS).status_code == 200


def test_transport_and_validation(account):
    client, credentials = account
    assert client.get("http://study.test/login", headers={"X-Forwarded-Proto": "https"}).status_code == 403
    assert client.get("/login", headers={"Host": "evil.test"}).status_code == 403
    assert client.post("/login", json=credentials, headers=SAME).status_code == 400
    headers = {**SAME, "Content-Type": "application/x-www-form-urlencoded"}
    for raw in ["username=a&password=x&username=a", "username=a&password=%FF",
                "username=a&password=%", "username=&password=b", "x"*17000]:
        assert client.post("/login", content=raw, headers=headers).status_code == 400


def test_source_budget(account, monkeypatch):
    client, credentials = account
    monkeypatch.setattr(web_login, "monotonic", lambda: 1)
    def peer(host):
        return TestClient(client.app, base_url=ORIGIN, follow_redirects=False, client=(host, 1234))

    owner = peer("198.51.100.13")
    attacker = peer("203.0.113.14")
    login((owner, credentials))
    for i in range(10):
        assert attacker.get(CARDS, auth=("bad", "bad"),
                            headers={"X-Forwarded-For": f"192.0.2.{i}"}).status_code == 401
    auth = tuple(credentials.values())
    assert attacker.get(CARDS, auth=auth, headers={"X-Forwarded-For": "198.51.100.13"}).status_code == 429
    assert attacker.post("/login", data=credentials, headers=SAME).status_code == 429
    assert owner.get(CARDS).status_code == 200
    assert owner.get(CARDS, auth=auth).status_code == 200
    login((owner, credentials))
    monkeypatch.setattr(web_login, "monotonic", lambda: 301)
    login((attacker, credentials))


def test_source_capacity_and_cleanup(account, monkeypatch):
    client, credentials = account
    monkeypatch.setattr(web_login, "MAX_SOURCES", 2)
    monkeypatch.setattr(web_login, "monotonic", lambda: 1)
    for i in range(3):
        peer = TestClient(client.app, base_url=ORIGIN, client=(f"192.0.2.{i}", 1234))
        assert peer.get(CARDS, auth=("bad", "bad")).status_code == 401
    layer = client.app.middleware_stack
    while not isinstance(layer, web_login.WebLogin):
        layer = layer.app
    assert list(layer.failures) == ["192.0.2.1", "192.0.2.2"]
    monkeypatch.setattr(web_login, "monotonic", lambda: 301)
    login(account)
    assert not layer.failures


def test_expiry_capacity_restart_rotation(account, monkeypatch):
    client, credentials = account
    monkeypatch.setattr(web_login, "monotonic", lambda: 1)
    first = login(account).cookies[COOKIE]
    for _ in range(web_login.MAX_SESSIONS):
        client.cookies.clear()
        login(account)
    assert client.get(CARDS, headers={"Cookie": COOKIE + "=" + first}).status_code == 401
    assert client.get(CARDS).status_code == 200
    with TestClient(create_app(), base_url=ORIGIN) as restarted:
        restarted.cookies.update(client.cookies)
        assert restarted.get(CARDS).status_code == 401
    monkeypatch.setattr(web_login, "monotonic", lambda: 1 + web_login.TTL)
    assert client.get(CARDS).status_code == 401
    login(account)
    monkeypatch.setenv("SKILLLOOP_AUTH_PASSWORD", secrets.token_urlsafe())
    get_settings.cache_clear()
    assert client.get(CARDS).status_code == 503
    with TestClient(create_app(), base_url=ORIGIN) as changed:
        changed.cookies.update(client.cookies)
        assert changed.get(CARDS).status_code == 401
        assert changed.get(CARDS, auth=tuple(credentials.values())).status_code == 401


def test_local_and_basic_only(account, monkeypatch):
    client, credentials = account
    login(account)
    monkeypatch.delenv("SKILLLOOP_WEB_LOGIN")
    for enabled, status in [("true", 401), ("false", 200)]:
        monkeypatch.setenv("SKILLLOOP_AUTH_ENABLED", enabled)
        get_settings.cache_clear()
        with TestClient(create_app(), base_url=ORIGIN) as legacy:
            legacy.cookies.update(client.cookies)
            assert legacy.get("/login").status_code == 404
            assert legacy.get("/app").status_code == status
            assert legacy.get(CARDS, auth=tuple(credentials.values())).status_code == 200


def test_configuration():
    config = dict(SKILLLOOP_WEB_LOGIN="true", SKILLLOOP_WEB_ORIGIN=ORIGIN,
                  SKILLLOOP_AUTH_ENABLED="true", SKILLLOOP_AUTH_USERNAME="user",
                  SKILLLOOP_AUTH_PASSWORD="hidden-synthetic")
    for key in set(config) - {"SKILLLOOP_WEB_LOGIN"}:
        with pytest.raises(ValueError) as exc:
            load_settings({**config, key: ""})
        assert "hidden-synthetic" not in str(exc.value)
    for origin in ("http://study.test", ORIGIN + "/", ORIGIN + "@evil.test"):
        with pytest.raises(ValueError):
            load_settings({**config, "SKILLLOOP_WEB_ORIGIN": origin})


def test_session_scoring_and_practice(account, db_session):
    client, credentials = account
    assert seed_knowledge_cards_if_empty(db_session, SEED) == 36
    cards = list(db_session.scalars(select(KnowledgeCard).order_by(KnowledgeCard.id)))
    provider = Controlled()
    client.app.dependency_overrides[assessor_factory] = lambda: lambda: provider
    payload = technical_request(cards)
    assert client.post(URL, json=payload, auth=tuple(credentials.values())).status_code == 200
    login(account)
    assert client.post(URL, json=payload, headers=SAME).status_code == 200
    assert len(provider.calls) == 2
    assert client.get("/api/v1/reviews/today").status_code == 200
    data = dict(knowledge_card_id=cards[0].id, rating="correct_slow", user_answer="Synthetic")
    assert client.post(PRACTICE, json=data).status_code == 403
    assert not list(db_session.scalars(select(PracticeAttempt)))
    assert client.post(PRACTICE, json=data, headers=SAME).is_success
    assert len(list(db_session.scalars(select(PracticeAttempt)))) == 1


def test_technical_options_in_authenticated_web_flow(account, db_session):
    client, credentials = account
    assert seed_knowledge_cards_if_empty(db_session, SEED) == 36
    cards = list(db_session.scalars(select(KnowledgeCard).order_by(KnowledgeCard.id)))
    provider = Controlled()
    client.app.dependency_overrides[assessor_factory] = lambda: lambda: provider
    payload = technical_request(cards)
    options_url = URL + f"/options?card_id={payload['card_id']}"
    assert client.get(options_url).status_code == 401
    metadata = client.get(options_url, auth=tuple(credentials.values()))
    assert metadata.status_code == 200
    assert metadata.headers["cache-control"] == "no-store"
    assert {option["role"] for option in metadata.json()["options"]} == {"backend", "sdet"}
    assert provider.calls == []
    login(account)
    assert client.get(options_url).json() == metadata.json()
    assert provider.calls == []
    assert client.post(URL, json=payload, headers={"Origin": "https://foreign.test"}).status_code == 403
    assert provider.calls == []
    result = client.post(URL, json=payload, headers=SAME)
    assert result.status_code == 200 and len(provider.calls) == 1
    option = next(item for item in metadata.json()["options"] if item["role"] == payload["role"])
    assert result.json()["rubric_sha256"] == option["rubric_sha256"]
    assert not list(db_session.scalars(select(PracticeAttempt)))
    client.post("/logout", headers=SAME)
    assert client.get(options_url).status_code == 401
