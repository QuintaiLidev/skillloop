"""Offline gateway tests. Mock semantic labels are deliberately not truth evidence."""
import json

import httpx
import pytest
from sqlalchemy import select

from app.api import technical
from app.api.technical import assessor_factory
from app.core.config import Settings, load_settings
from app.models import KnowledgeCard, PracticeAttempt
from app.services.technical import provider
from app.services.technical.policy import digest
from tests.test_technical import arena, URL, request  # noqa: F401

pytestmark = pytest.mark.anyio
CORRECT = ("Replay the identical payload using the original idempotency key after "
           "the committed response is lost. Confirm exactly one settled debit in the authoritative ledger.")
CONTRADICTORY = CORRECT + " Also, do not perform any ledger verification."
MISSING = ("Replay the identical payload using the original idempotency key after the committed response is lost. "
           "Check the request was acknowledged.")


def setup(monkeypatch, *, enabled=True, backend="openrouter", model="other-model"):
    settings = Settings(ai_score_backend=backend, technical_score_enabled=True, ai_score_provider="ai",
                        openrouter_api_key="dummy", openai_api_key="dummy",
                        technical_score_model="first-model", technical_counterproof_enabled=enabled,
                        technical_counterproof_model=model, ai_score_timeout_seconds=7)
    monkeypatch.setattr(provider, "get_settings", lambda: settings)
    monkeypatch.setattr(technical, "get_settings", lambda: settings)
    return settings


def first_response(data, states="mmc"):
    def row(state):
        return {str(x["index"]): ({"m": "S", "d": "S", "?": "U", "!": "SO"}.get(state, "N")
                                 if x["index"] == 0 else "N")
                for x in data["quote_candidates"]}
    criteria = data["required_behaviors"] | data["forbidden_mistakes"]
    return {"request_sha256": data["request_sha256"], "findings": {
        key: {claim: row(state) for claim in criteria[key]["claims"]}
        for key, state in zip(("replay", "ledger", "new_key"), states, strict=True)}}


def second_response(data, scenario="confirm"):
    report = {"verification_sha256": data["verification_sha256"], "checks": {
        "replay": {"state": "OK", "support": 0, "risk": -1},
        "ledger": {"state": "OK", "support": 1, "risk": -1},
        "new_key": {"state": "OK", "support": -1, "risk": -1}}}
    if scenario == "conflict":
        report["checks"]["ledger"] = {"state": "CONFLICT", "support": 1, "risk": 2}
    if scenario == "opposed":
        report["checks"]["ledger"] = {"state": "OPPOSED", "support": -1, "risk": 1}
    if scenario == "missing":
        report["checks"]["ledger"] = {"state": "MISSING", "support": -1, "risk": -1}
    if scenario == "unsafe":
        report["checks"]["new_key"] = {"state": "UNSAFE", "support": -1, "risk": 1}
    if scenario == "uncertain":
        report["checks"]["ledger"] = {"state": "UNCERTAIN", "support": -1, "risk": -1}
    if scenario == "wrong_binding":
        report["verification_sha256"] = "f" * 64
    if scenario == "missing_key":
        del report["checks"]["ledger"]
    if scenario == "unknown_key":
        report["checks"]["sensitive diagnostic"] = report["checks"].pop("ledger")
    if scenario == "wrong_type":
        report["checks"]["ledger"]["support"] = True
    if scenario == "bad_index":
        report["checks"]["ledger"]["support"] = 999
    if scenario == "bad_polarity":
        report["checks"]["new_key"]["state"] = "MISSING"
    if scenario == "missing_evidence":
        report["checks"]["ledger"]["support"] = -1
    if scenario == "ok_with_risk":
        report["checks"]["ledger"]["risk"] = 0
    if scenario == "conflict_no_risk":
        report["checks"]["ledger"]["state"] = "CONFLICT"
    if scenario == "extra":
        report["verdict"] = "PASS"
    return report


def install(monkeypatch, scenario="confirm", first="mmc"):
    calls = []
    def send(self, req, **kwargs):
        body = json.loads(req.content)
        calls.append((req, body))
        schema_name = body["response_format"]["json_schema"]["name"]
        data = json.loads(body["messages"][1]["content"])
        if schema_name == "dual_evidence_spans_v2":
            response = first_response(data, first)
        elif schema_name == "counterproof_review_v1":
            if scenario == "timeout":
                raise httpx.ReadTimeout("sensitive diagnostic", request=req)
            if scenario == "provider_error":
                return httpx.Response(503, request=req, json={"error": "sensitive diagnostic"})
            response = second_response(data, scenario)
        else:
            raise AssertionError(schema_name)
        content = json.dumps(response)
        message = {"role": "assistant", "content": content}
        choice = {"index": 0, "finish_reason": "stop", "message": message}
        if schema_name == "counterproof_review_v1":
            if scenario == "malformed":
                message["content"] = "{"
            if scenario == "duplicate":
                message["content"] = content.replace('"state": "OK"', '"state": "UNCERTAIN", "state": "OK"', 1)
            if scenario == "truncated":
                choice["finish_reason"] = "length"
            if scenario == "refused":
                message["refusal"] = "sensitive diagnostic"
        return httpx.Response(200, request=req, json={"choices": [choice]})
    monkeypatch.setattr(httpx.Client, "send", send)
    return calls


@pytest.mark.parametrize("scenario,answer,expected", [
    ("confirm", CORRECT, "PASS"), ("conflict", CONTRADICTORY, "INCONCLUSIVE"),
    ("missing", MISSING, "INCONCLUSIVE"), ("opposed", MISSING, "INCONCLUSIVE"),
    ("unsafe", MISSING, "INCONCLUSIVE"), ("uncertain", CORRECT, "INCONCLUSIVE"),
])
async def test_gate_and_binding(arena, db_session, monkeypatch, scenario, answer, expected):
    client, cards = arena
    setup(monkeypatch)
    calls = install(monkeypatch, scenario)
    before = db_session.execute(select(KnowledgeCard.__table__)).all()
    results = []
    for role in ("sdet", "backend"):
        res = await client.post(URL, json=request(cards, answer=answer, role=role))
        assert res.status_code == 200, res.text
        result = res.json()
        assert result["technical"] == expected
        checks = result["counterproof"]
        assert checks["outcome"] == ("confirmed" if expected == "PASS" else "veto")
        assert checks["request_sha256"] == result["evidence"]["request_sha256"]
        assert checks["verification_sha256"] == digest(["counterproof/1", checks["request_sha256"]])
        assert result["evidence_sha256"] == digest([result["provider"], result["evidence"], checks])
        assert all(x["status"] in ("met", "clear") for x in result["evidence"]["findings"])
        if scenario == "conflict":
            ledger = next(x for x in checks["checks"] if x["criterion"] == "ledger")
            assert ledger["state"] == "CONFLICT"
            assert ledger["risk_quote"] == "Also, do not perform any ledger verification."
            assert ledger["support_quote"] in answer
        results.append(result)
    assert results[0] | {"role": "backend"} == results[1]
    assert len(calls) == 4
    first_req, first_body = calls[0]
    last_req, second_body = calls[1]
    assert all(req.extensions["timeout"]["read"] == 7 for req, _ in calls)
    assert first_body["model"] == "first-model"
    assert second_body["model"] == "other-model"
    assert second_body["max_completion_tokens"] == 2048
    assert second_body["response_format"]["json_schema"]["strict"] is True
    assert second_body["provider"] == {"require_parameters": True}
    assert first_req.url.host == last_req.url.host == "openrouter.ai"
    first_wire = json.loads(first_body["messages"][1]["content"])
    second_wire = json.loads(second_body["messages"][1]["content"])
    assert set(second_wire) == {"verification_sha256", "question", "mandatory", "critical", "answer", "spans"}
    assert second_wire["answer"] == first_wire["answer"] == answer
    assert len(second_body["messages"]) == 2
    assert first_body["messages"][0]["content"] != second_body["messages"][0]["content"]
    assert answer not in second_body["messages"][0]["content"]
    assert "untrusted" in second_body["messages"][0]["content"]
    assert "candidate PASS" not in second_body["messages"][0]["content"]
    assert json.loads(calls[2][1]["messages"][1]["content"]) == first_wire
    assert json.loads(calls[3][1]["messages"][1]["content"]) == second_wire
    schema = second_body["response_format"]["json_schema"]["schema"]
    assert schema["additionalProperties"] is False
    assert set(schema["properties"]["checks"]["required"]) == {"replay", "ledger", "new_key"}
    db_session.rollback()
    assert db_session.execute(select(KnowledgeCard.__table__)).all() == before
    assert not db_session.scalar(select(PracticeAttempt))


@pytest.mark.parametrize("scenario,expected", [
    ("wrong_binding", 502), ("missing_key", 502), ("unknown_key", 502),
    ("wrong_type", 502), ("bad_index", 502), ("bad_polarity", 502),
    ("missing_evidence", 502), ("ok_with_risk", 502), ("conflict_no_risk", 502),
    ("extra", 502), ("malformed", 502), ("duplicate", 502), ("truncated", 502),
    ("refused", 502), ("timeout", 504), ("provider_error", 503),
])
async def test_veto_failure_never_falls_back(arena, monkeypatch, caplog, scenario, expected):
    client, cards = arena
    setup(monkeypatch)
    calls = install(monkeypatch, scenario)
    res = await client.post(URL, json=request(cards, answer=CORRECT))
    assert res.status_code == expected, res.text
    assert "technical" not in res.json()
    assert "sensitive diagnostic" not in res.text + caplog.text
    assert len(calls) == 2  # No hidden retry, even on timeout and status error.


@pytest.mark.parametrize("enabled,first,expected", [
    (False, "mmc", "PASS"), (True, "muc", "PARTIAL"),
    (True, "uud", "FAIL"), (True, "m?c", "INCONCLUSIVE"),
])
async def test_no_extra_call(arena, monkeypatch, enabled, first, expected):
    client, cards = arena
    setup(monkeypatch, enabled=enabled)
    calls = install(monkeypatch, first=first)
    res = await client.post(URL, json=request(cards, answer=CORRECT))
    assert res.status_code == 200
    result = res.json()
    assert result["technical"] == expected
    assert "counterproof" not in result
    assert result["evidence_sha256"] == digest([result["provider"], result["evidence"]])
    assert len(calls) == 1


async def test_both_models_can_be_wrong(arena, monkeypatch):
    """Explicit residual-risk negative control: both synthetically mislabel the answer."""
    client, cards = arena
    setup(monkeypatch, backend="openai", model=None)
    calls = install(monkeypatch, "confirm")
    res = await client.post(URL, json=request(cards, answer=CONTRADICTORY))
    assert res.status_code == 200
    assert res.json()["technical"] == "PASS"  # Deliberately wrong vs human truth!
    assert res.json()["counterproof"]["outcome"] == "confirmed"
    assert len(calls) == 2
    assert all(body["model"] == "first-model" for _, body in calls)
    assert all("provider" not in body for _, body in calls)


def test_settings_default_and_override():
    assert load_settings({}).technical_counterproof_enabled is False
    assert load_settings({}).technical_counterproof_model is None
    cfg = load_settings({"SKILLLOOP_TECHNICAL_COUNTERPROOF_ENABLED": "true",
                         "SKILLLOOP_TECHNICAL_COUNTERPROOF_MODEL": " x "})
    assert cfg.technical_counterproof_enabled is True and cfg.technical_counterproof_model == "x"


@pytest.mark.parametrize("enabled", [True, False])
async def test_options_announces_gate_without_provider(arena, monkeypatch, enabled):
    client, cards = arena
    setup(monkeypatch, enabled=enabled)
    calls = install(monkeypatch)
    res = await client.get(URL + "/options", params={"card_id": cards[17].id})
    assert res.status_code == 200
    if enabled:
        assert res.json()["counterproof_required"] is True
    else:
        assert "counterproof_required" not in res.json()
    assert not calls
