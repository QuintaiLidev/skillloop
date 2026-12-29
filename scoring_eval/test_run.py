"""Synthetic controls never supply predictions to the rule run."""
import json

import pytest

from app.schemas.answer_arena import ANSWER_SCORE_DIMENSIONS
from app.services.answer_arena import AnswerArenaService
from scoring_eval import run


@pytest.fixture
def control():
    inputs, _ = run.dataset()
    # Hand-set positive control for testing the gate only.
    values = [80, 35, 60, 40, 75, 55, 70, 30, 85, 45, 42, 38, 78, 50, 90]
    rows = []
    for key, value in zip(inputs, values, strict=True):
        response = dict(provider="openai", total_score=value,
                        dimension_scores=dict.fromkeys(ANSWER_SCORE_DIMENSIONS, 6),
                        strengths=[], problems=[], suggestions=[], risk_expressions=[],
                        memory_labels=[], optimized_answer_30s="synthetic control")
        rows.append(dict(id=key, input=inputs[key], response=response))
    return dict(dataset_sha256=run.VERSION, capture_id="fixture", model="stub",
                provider="openai", mode="ai_quick", rows=rows)


def invoke(tmp_path, capsys, payload):
    path = tmp_path / "capture.json"
    path.write_text(json.dumps(payload) if isinstance(payload, dict) else payload)
    status = run.main(["--capture", str(path)])
    result = capsys.readouterr()
    if status == 2:
        assert not result.out and "INVALID" in result.err
        return status, None
    return status, json.loads(result.out)


def test_real_route(monkeypatch, capsys):
    original = AnswerArenaService.score_answer
    calls = []

    def spy(self, **kwargs):
        result = original(self, **kwargs)
        calls.append((kwargs, result.total_score))
        return result

    monkeypatch.setattr(AnswerArenaService, "score_answer", spy)
    code = run.main([])
    report = json.loads(capsys.readouterr().out)
    inputs, _ = run.dataset()
    assert len(calls) == len(inputs) == 15
    for (key, item), (kwargs, total) in zip(inputs.items(), calls, strict=True):
        assert kwargs == dict(mode="rule", card_id=item["card"]["id"], user_answer=item["user_answer"])
        assert report["cases"][key]["score"] == total
    assert report["source"] == "local-rule"
    assert code == (0 if report["quality"] == "PASS" else 1)


def test_control_and_regression(control, tmp_path, capsys):
    code, report = invoke(tmp_path, capsys, control)
    assert code == 0 and report["agreement"] == [15, 15] and report["ordered"] == [24, 24]
    assert report["source"] == "external-unverified" and not report["live_llm_run"]
    control["rows"][1]["response"]["total_score"] = 95
    code, report = invoke(tmp_path, capsys, control)
    assert code == 1 and report["false_high"] == ["1b"]
    assert report["ordered"] == [21, 24] and report["agreement"] == [14, 15]


def test_low_and_ties(control, tmp_path, capsys):
    control["rows"][0]["response"]["total_score"] = 49
    code, report = invoke(tmp_path, capsys, control)
    assert code == 1 and report["false_low"] == ["1a"]
    for row in control["rows"]:
        row["response"]["total_score"] = 60
    code, report = invoke(tmp_path, capsys, control)
    assert code == 1 and report["ordered"] == [0, 24] and report["agreement"] == [3, 15]


@pytest.mark.parametrize("fault", [
    "missing", "duplicate", "unknown", "answer", "card", "version", "provider", "mode",
    "dimension", "range", "bool", "score", "absent", "truncated", "duplicate_key", "extra"
])
def test_invalid(control, tmp_path, capsys, fault):
    rows = control["rows"]
    first = rows[0]
    response = first["response"]
    match fault:
        case "missing": rows.pop()
        case "duplicate": rows.append(first)
        case "unknown": first["id"] = "99"
        case "answer": first["input"]["user_answer"] = "unrelated"
        case "card": first["input"]["card"]["question"] = "other"
        case "version": control["dataset_sha256"] = "stale"
        case "provider": response["provider"] = "rule"
        case "mode": control["mode"] = "rule"
        case "dimension": response["dimension_scores"].pop("structure")
        case "range": response["dimension_scores"]["structure"] = 11
        case "bool": response["total_score"] = True
        case "score": response["total_score"] = 101
        case "absent": del response["total_score"]
        case "truncated": control = "{"
        case "duplicate_key": control = '{"model":"stub",' + json.dumps(control)[1:]
        case "extra": response["gold"] = 88
    assert invoke(tmp_path, capsys, control) == (2, None)
