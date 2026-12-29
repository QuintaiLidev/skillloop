"""Offline tests. Only the synthetic capture controls use hand-set totals."""
import json
from datetime import timedelta

import pytest

from scoring_eval import benchmark as bench
from scoring_eval import run

SUITES = ["v0.1", "v0.2"]


@pytest.fixture(params=SUITES)
def sample(request, tmp_path):
    version = request.param
    ticket_path = tmp_path / "ticket.json"
    capture_path = tmp_path / "capture.json"
    output = tmp_path / "report.json"
    base = ["--suite", version, "--output"]
    assert bench.main([*base, str(ticket_path), "--issue"]) == 0
    ticket = bench.parse(ticket_path.read_bytes())
    # Positive controls solely to test rejection of otherwise-green evidence.
    values = {
        "v0.1": [80, 35, 60, 40, 75, 55, 70, 30, 85, 45, 42, 38, 78, 50, 90],
        "v0.2": [60, 85, 30, 40, 76, 35, 30, 78, 55, 84, 76, 58, 85, 25, 42,
                 82, 55, 35, 78, 28, 20, 45, 59, 84, 76],
    }
    rows = []
    for (key, item), total in zip(ticket["inputs"].items(), values[version], strict=True):
        response = run.Response(provider="openai", total_score=total,
                                dimension_scores=dict.fromkeys(run.ANSWER_SCORE_DIMENSIONS, 6),
                                strengths=[], problems=[], suggestions=[], risk_expressions=[],
                                memory_labels=[], optimized_answer_30s="synthetic").model_dump()
        rows.append(dict(id=key, input=item, response=response))
    payload = dict(dataset_sha256=ticket["binding"]["dataset_sha256"],
                   capture_id=ticket["nonce"], provider="openai", mode="ai_deep",
                   model="synthetic-control", rows=rows)
    args = [*base, str(output), "--ticket", str(ticket_path), "--capture", str(capture_path)]
    return args, ticket, payload, output, ticket_path, capture_path


def test_single_use_and_output_integrity(sample):
    args, ticket, payload, output, _, path = sample
    path.write_bytes(bench.canonical(bench.seal(ticket, payload)))
    assert bench.main(args) == 0
    raw = output.read_bytes()
    report = bench.parse(raw)
    assert report["source"] == "external-unverified" and report["quality"] == "PASS"
    assert not report["live_llm_run"]
    assert report["evidence_sha256"] == bench.digest(bench.canonical(payload))
    assert bench.main(args) == 2 and output.read_bytes() == raw
    other = output.with_name("second.json")
    args[3] = str(other)
    assert bench.main(args) == 2 and not other.exists()


@pytest.mark.parametrize("fault", [
    "cross-suite", "version", "rubric", "stale", "future", "other-ticket",
    "nonce", "digest", "missing", "unknown", "duplicate", "wrong-input", "wrong-type",
    "swap", "provider", "total", "dimension", "incomplete", "extra", "duplicate-key",
    "truncated", "nonfinite", "missing-file", "mode", "tampered-ticket",
])
def test_fail_closed(sample, fault):
    args, ticket, payload, output, ticket_path, path = sample
    rows = payload["rows"]
    first = rows[0]
    response = first["response"]
    other = next(v for v in SUITES if v != args[1])
    match fault:
        case "cross-suite": args[1] = other
        case "version": ticket["binding"]["version"] = other
        case "rubric": ticket["binding"]["rubric"] = "old"
        case "stale": ticket["issued_at"] = (bench.now() - timedelta(days=2)).isoformat()
        case "future": ticket["issued_at"] = (bench.now() + timedelta(hours=1)).isoformat()
        case "nonce": payload["capture_id"] = "not-this-run"
        case "digest": payload["dataset_sha256"] = bench.load_suite(other)[0]["dataset_sha256"]
        case "missing": rows.pop()
        case "unknown": first["id"] = "unknown"
        case "duplicate": rows.append(first)
        case "wrong-input": first["input"] = rows[1]["input"]
        case "wrong-type": first["input"]["card"]["id"] = True
        case "provider": response["provider"] = "rule"
        case "total": response["total_score"] = "80"
        case "dimension": response["dimension_scores"]["structure"] = -1
        case "incomplete": del response["complete_answer"]
        case "extra": first["label"] = "strong"
        case "mode": payload["mode"] = "rule"
        case "tampered-ticket": ticket["inputs"] = {}
    ticket_path.write_bytes(bench.canonical(ticket))
    capture = bench.seal(ticket, payload)
    if fault == "other-ticket":
        capture["ticket_sha256"] = "unrelated"
    if fault == "swap":
        first["response"], rows[1]["response"] = rows[1]["response"], first["response"]
    raw = bench.canonical(capture)
    if fault == "duplicate-key":
        raw = b'{"payload":null,' + raw[1:]
    if fault == "truncated":
        raw = raw[:80]
    if fault == "nonfinite":
        raw = raw.replace(b'"structure":6', b'"structure":NaN')
    if fault != "missing-file":
        path.write_bytes(raw)
    assert bench.main(args) == 2
    assert not output.exists()


def test_holdout_cannot_hide_behind_average(sample):
    args, ticket, payload, output, _, path = sample
    if args[1] == "v0.2":
        # Three holdout band errors, no extreme errors. Global agreement is still 88%.
        for index in (15, 18, 23):
            payload["rows"][index]["response"]["total_score"] = 68
    else:
        payload["rows"][1]["response"]["total_score"] = 90
    path.write_bytes(bench.canonical(bench.seal(ticket, payload)))
    assert bench.main(args) == 1
    report = bench.parse(output.read_bytes())
    assert report["quality"] == "FAIL"
    if args[1] == "v0.2":
        assert report["splits"]["dev"]["quality"] == "PASS"
        assert report["splits"]["holdout"]["agreement"] == [7, 10]
        assert report["pooled_within_version"]["quality"] == "PASS"
    else:
        assert report["splits"]["historical"]["false_high"] == ["1b"]


@pytest.mark.parametrize("version", SUITES)
def test_real_service_and_fresh_reports(version, tmp_path, monkeypatch):
    original = run.AnswerArenaService.score_answer
    calls = []

    def trace(self, **kwargs):
        response = original(self, **kwargs)
        calls.append((kwargs, response.model_dump()))
        return response

    monkeypatch.setattr(run.AnswerArenaService, "score_answer", trace)
    binding, inputs, _, groups = bench.load_suite(version)
    reports = []
    for i in range(2):
        calls.clear()
        output = tmp_path / f"{i}.json"
        status = bench.main(["--suite", version, "--output", str(output)])
        report = json.loads(output.read_text())
        reports.append(report)
        assert report["source"] == "local-rule" and report["binding"] == binding
        assert status == (0 if report["quality"] == "PASS" else 1)
        assert len(calls) == len(groups) * 5
        for row, (key, item), (kwargs, response) in zip(
                report["evidence"]["rows"], inputs.items(), calls, strict=True):
            assert kwargs == dict(card_id=item["card"]["id"], user_answer=item["user_answer"], mode="rule")
            assert row == dict(id=key, input=item, response=response)
    assert reports[0]["run_id"] != reports[1]["run_id"]
    assert reports[0]["groups"] == reports[1]["groups"]
    if version == "v0.2":
        assert len(report["matched"]) == 5
        dev, hold = report["splits"]["dev"], report["splits"]["holdout"]
        assert not set(dev["groups"]) & set(hold["groups"])
        assert (dev["ordered"][1], hold["ordered"][1]) == (24, 16)
        assert all(p["lengths"][0] == p["lengths"][1] for p in report["matched"].values())
