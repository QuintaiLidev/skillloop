"""Provider span-cell wire contract. Assertions are synthetic, not live LLM results."""
import json

import pytest

from app.services.technical.catalog import PACKS
from app.services.technical.dual_evidence import indexed_contract, restore_quotes
from app.services.technical.policy import InvalidEvidence, adjudicate, digest

A57 = ("Union all tagged rows by order and currency with conditional sums. "
       "Check 4+6 paid and 1+2+3 refunded yield 10 and 6.")
LABELS = {"N", "S", "O", "U", "SO", "SU", "OU", "SOU"}


def a57():
    pack = PACKS["order-totals"]
    binding = digest(["A57", A57])
    payload = json.dumps({"question": "Calculate order totals.", "answer": A57,
                          "mandatory": pack.mandatory, "critical": pack.critical,
                          "request_sha256": binding})
    body, schema, spans, plan = indexed_contract(payload)
    assert spans == [
        "Union all tagged rows by order and currency with conditional sums.",
        "Check 4+6 paid and 1+2+3 refunded yield 10 and 6.",
    ]
    # Hand-author the exact source-to-atomic-claim labels independently.
    wire = {"request_sha256": binding, "findings": {
        "grain": {"avoid_fanout": {"0": "S", "1": "N"},
                  "order_currency": {"0": "S", "1": "N"}},
        "oracle": {"known_totals": {"0": "N", "1": "S"},
                   "multiple_rows": {"0": "N", "1": "S"}},
        "distinct": {"distinct_amount": {"0": "N", "1": "N"},
                     "unchecked_join": {"0": "N", "1": "N"}},
    }}
    return pack, binding, body, schema, spans, plan, wire


def test_a57_schema_requires_every_span_cell_and_valid_wire_passes():
    pack, binding, body, schema, spans, plan, wire = a57()
    cell = schema["$defs"]["span_labels"]
    assert cell["required"] == ["0", "1"]
    assert cell["additionalProperties"] is False
    assert cell["properties"] == {"0": {"$ref": "#/$defs/polarity"},
                                  "1": {"$ref": "#/$defs/polarity"}}
    assert set(schema["$defs"]["polarity"]["enum"]) == LABELS
    assert all(prop == {"$ref": "#/$defs/span_labels"}
               for criterion in schema["properties"]["findings"]["properties"].values()
               for prop in criterion["properties"].values())
    assert json.loads(body)["quote_candidates"] == [
        {"index": i, "text": s} for i, s in enumerate(spans)]
    restored = restore_quotes(json.dumps(wire), spans, plan)
    verdict, evidence = adjudicate(restored, binding, A57, set(pack.mandatory), set(pack.critical))
    assert verdict == "PASS"
    assert [f.status for f in evidence.findings] == ["met", "met", "clear"]
    assert all(f.quote in A57 for f in evidence.findings)
    assert evidence.request_sha256 == binding


@pytest.mark.parametrize("mutation,error", [
    (lambda row: row.pop("1"), "provider_span_coverage"),
    (lambda row: row.update({"2": "N"}), "provider_quote_index"),
    (lambda row: row.update({"01": "N"}), "provider_quote_index"),
    (lambda row: row.update({"1": None}), "provider_index_schema"),
    (lambda row: row.update({"1": True}), "provider_index_schema"),
    (lambda row: row.update({"1": "NS"}), "provider_index_schema"),
    (lambda row: row.update({"1": "OS"}), "provider_index_schema"),
    (lambda row: row.update({"1": ""}), "provider_index_schema"),
    (lambda row: row.update({"1": ["S", "O"]}), "provider_index_schema"),
])
def test_a57_invalid_span_never_imputed_as_none(mutation, error):
    _, _, _, _, spans, plan, wire = a57()
    mutation(wire["findings"]["oracle"]["known_totals"])
    with pytest.raises(InvalidEvidence, match=error):
        restore_quotes(json.dumps(wire), spans, plan)


def test_duplicate_span_key_cannot_overwrite_opposing_label():
    _, _, _, _, spans, plan, wire = a57()
    raw = json.dumps(wire).replace('"0": "S"', '"0": "O", "0": "S"', 1)
    with pytest.raises(InvalidEvidence, match="duplicate_field"):
        restore_quotes(raw, spans, plan)


def test_old_sparse_arrays_are_not_accepted_as_new_contract():
    _, _, _, _, spans, plan, wire = a57()
    wire["findings"]["oracle"]["known_totals"] = {
        "support": [1], "opposition": [], "uncertain": [], "none": [0]}
    with pytest.raises(InvalidEvidence, match="provider_index_schema"):
        restore_quotes(json.dumps(wire), spans, plan)


@pytest.mark.parametrize("label,expected", [
    ("N", "absent"), ("S", "support"), ("O", "opposition"),
    ("U", "unknown"), ("SO", "conflict"), ("SU", "unknown"),
    ("OU", "unknown"), ("SOU", "conflict"),
])
def test_same_span_all_polarity_combinations_are_preserved(label, expected):
    _, _, _, _, spans, plan, wire = a57()
    wire["findings"]["grain"]["avoid_fanout"]["0"] = label
    restored = json.loads(restore_quotes(json.dumps(wire), spans, plan))
    reason = restored["findings"][0]["reason"]
    assert f"avoid_fanout={expected}" in reason
    if expected == "conflict":
        assert "Support span 0; opposition span 0" in reason


@pytest.mark.parametrize("finish_reason", ["stop", "length"])
def test_maximum_span_provider_output_cap_and_truncation_are_fail_closed(monkeypatch, finish_reason):
    import httpx
    from app.core.config import Settings
    from app.services.technical import provider
    from app.services.technical.dual_evidence import build_plan

    pack = max(PACKS.values(), key=lambda p: sum(
        len(c.components) for c in build_plan(p.mandatory, p.critical).values()))
    answer = ("x" * 99 + ".") * 80
    binding = digest(answer)
    payload = json.dumps({"question": "test", "answer": answer,
                          "mandatory": pack.mandatory, "critical": pack.critical,
                          "request_sha256": binding})
    _, _, spans, plan = indexed_contract(payload)
    rows = {criterion: {claim: {str(i): "SOU" for i in range(80)}
                        for claim in spec.components}
            for criterion, spec in plan.items()}
    wire = {"request_sha256": binding, "findings": rows}
    settings = Settings(ai_score_backend="openrouter", technical_score_enabled=True,
                        ai_score_provider="ai", openrouter_api_key="dummy",
                        technical_score_model="openai/gpt-5.4-mini")
    monkeypatch.setattr(provider, "get_settings", lambda: settings)
    calls = []

    def send(self, request, **kwargs):
        calls.append(request)
        body = json.loads(request.content)
        assert body["max_completion_tokens"] == 4096
        assert body["response_format"]["json_schema"]["strict"] is True
        assert body["provider"] == {"require_parameters": True}
        schema = body["response_format"]["json_schema"]["schema"]
        assert schema["$defs"]["span_labels"]["required"] == [str(i) for i in range(80)]
        assert len(json.loads(body["messages"][1]["content"])["quote_candidates"]) == len(spans) == 80
        return httpx.Response(200, request=request, json={"choices": [{
            "index": 0, "finish_reason": finish_reason, "message": {
                "role": "assistant", "content": json.dumps(wire, separators=(",", ":"))}}]})

    monkeypatch.setattr(httpx.Client, "send", send)
    if finish_reason == "length":
        # Even a valid-looking, fully populated body marked truncated must
        # refuse a verdict; do not retry or increase the provider budget.
        with pytest.raises(InvalidEvidence, match="provider_finish"):
            provider.configured().assess(payload)
    else:
        raw = provider.configured().assess(payload)
        verdict, evidence = adjudicate(raw, binding, answer, set(pack.mandatory), set(pack.critical))
        assert verdict == "INCONCLUSIVE"
        assert all(f.status == "conflict" for f in evidence.findings)
    assert len(calls) == 1
