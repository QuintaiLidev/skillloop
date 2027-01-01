"""SDET extension manifest and controlled API contract checks, not model semantics."""
import json
from pathlib import Path

import httpx
import pytest
from sqlalchemy import select

from app.api.technical import assessor_factory
from app.main import app
from app.models import KnowledgeCard, PracticeAttempt
from app.services.seed import seed_knowledge_cards_if_empty
from app.services.technical.catalog import PACKS, card_digest, matching_options

ROOT = Path(__file__).resolve().parents[1]
SEED = ROOT / "data_seed/cards_seed_sdet_interview_engineering_v1.json"
MANIFEST = json.loads((ROOT / "data_seed/technical_packs/sdet_expansion_v1.json").read_text())
FIXTURES = json.loads((ROOT / "data_seed/technical_eval/sdet_expansion_v1.json").read_text())
URL = "/api/v1/answer-arena/technical/v1"
pytestmark = pytest.mark.anyio


class Controlled:
    provider_name = "synthetic-sdet"

    def __init__(self):
        self.case = None
        self.calls = 0

    def assess(self, raw):
        self.calls += 1
        payload = json.loads(raw)
        case = self.case
        assert case["answer"] == payload["answer"]
        assert list(payload["mandatory"]) == ["core", "verification"]
        assert list(payload["critical"]) == ["unsafe"]
        findings = [
            dict(criterion=key, status=status, quote=payload["answer"],
                 reason="Controlled test label, not model inference")
            for key, status in zip(("core", "verification", "unsafe"), case["statuses"], strict=True)
        ]
        return json.dumps(dict(request_sha256=payload["request_sha256"], findings=findings))


async def test_sdet_expansion_manifest_and_all_controlled_verdicts(db_session):
    assert seed_knowledge_cards_if_empty(db_session, SEED) == 36
    cards = list(db_session.scalars(select(KnowledgeCard).order_by(KnowledgeCard.id)))
    by_digest = {card_digest(card): card for card in cards}
    questions = {row["question_id"]: row for row in MANIFEST["questions"]}
    cases = FIXTURES["cases"]
    assert len(questions) == 29
    assert len({row["card_sha256"] for row in questions.values()}) == 29
    assert len(cases) == 116
    assert len({(row["question_id"], row["case"]) for row in cases}) == len(cases)
    assert set(questions) == {row["question_id"] for row in cases}
    assert not matching_options(cards[32])  # behavioral ownership / presentation
    assert sum(bool(matching_options(card)) for card in cards) == 35
    assert sum(any(role == "sdet" for role, _, _ in matching_options(card)) for card in cards) == 33
    for qid, row in questions.items():
        card = by_digest[row["card_sha256"]]
        assert matching_options(card) == [("sdet", qid, PACKS[qid])]
        assert {c["case"] for c in cases if c["question_id"] == qid} == {"correct", "alternative", "partial", "dangerous"}

    before = list(db_session.execute(select(KnowledgeCard.__table__)))
    mock = Controlled()
    app.dependency_overrides[assessor_factory] = lambda: lambda: mock
    try:
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
            for case in cases:
                qid = case["question_id"]
                card = by_digest[questions[qid]["card_sha256"]]
                mock.case = case
                req = dict(card_id=card.id, question_id=qid, revision="1",
                           role="sdet", user_answer=case["answer"])
                response = await client.post(URL, json=req)
                assert response.status_code == 200, (qid, case["case"], response.text)
                actual = response.json()
                assert actual["technical"] == case["expected"]
                assert actual["provider"] == "synthetic-sdet"
                assert actual["role"] == "sdet"
            checked = mock.calls
            for change in ({"role": "backend"}, {"revision": "2"}, {"card_id": cards[32].id}):
                response = await client.post(URL, json=req | change)
                assert response.status_code == 422
            assert mock.calls == checked == len(cases)
    finally:
        app.dependency_overrides.pop(assessor_factory, None)
    db_session.rollback()
    assert before == list(db_session.execute(select(KnowledgeCard.__table__)))
    assert db_session.scalar(select(PracticeAttempt)) is None
