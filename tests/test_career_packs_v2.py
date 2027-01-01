"""Cross-role catalog acceptance; controlled labels are not live model accuracy."""
from __future__ import annotations

import json
from pathlib import Path
import unicodedata

import httpx
import pytest
from sqlalchemy import select

from app.api.technical import assessor_factory
from app.main import app
from app.models import KnowledgeCard, PracticeAttempt
from app.schemas.knowledge_card import KnowledgeCardCreate
from app.services.technical.catalog import PACKS, PROFILES, card_digest, matching_options, rubric_digest

ROOT = Path(__file__).resolve().parents[1]
SEEDS = ROOT / "data_seed"
MANIFESTS = SEEDS / "technical_packs"
NEW_SEEDS = (
    SEEDS / "cards_seed_career_backend_v2.json",
    SEEDS / "cards_seed_career_product_manager_v1.json",
)
CASES = json.loads((ROOT / "scoring_eval/career_pack_holdouts_v2.json").read_text())
URL = "/api/v1/answer-arena/technical/v1"

def read_rows(path):
    return json.loads(path.read_text())

def norm(text):
    return "".join(c for c in unicodedata.normalize("NFKC", text).casefold() if c.isalnum())

def test_new_seeds_distinct_and_bound():
    rows = [r for p in NEW_SEEDS for r in read_rows(p)]
    assert [len(read_rows(p)) for p in NEW_SEEDS] == [16, 10]
    older = [r for p in SEEDS.glob("cards_seed_*.json") if p not in NEW_SEEDS for r in read_rows(p)]
    for field in ("title", "question"):
        known = {norm(r[field]) for r in older}
        for row in rows:
            key = norm(row[field])
            assert key and key not in known
            known.add(key)
    assert len(CASES) == 104 and len({c["id"] for c in CASES}) == 104
    assert len(PACKS) == 73
    assert {r:len(p.eligible) for r,p in PROFILES.items()} == {
        "sdet":39, "backend":32, "general":6, "product_manager":16
    }
    for row in rows:
        card = KnowledgeCard(**(KnowledgeCardCreate.model_validate(row).model_dump() | {"id":1, "is_active":True}))
        options = matching_options(card)
        assert len(options) == 1
        role,qid,pack = options[0]
        assert role == ("backend" if row["source_reference"]=="career-backend-v2" else "product_manager")
        assert card_digest(card) == pack.card_sha256
        assert {c["expected"] for c in CASES if c["question_id"] == qid} == {"PASS","FAIL","PARTIAL"}
        assert sum(c["question_id"] == qid for c in CASES) == 4

class Controlled:
    provider_name = "synthetic-career-v2"
    def __init__(self):
        self.case = None
        self.calls = 0
    def assess(self, raw):
        self.calls += 1
        payload = json.loads(raw)
        assert self.case["answer"] == payload["answer"]
        assert set(payload["mandatory"]) == {"m1", "m2"}
        assert set(payload["critical"]) == {"risk"}
        states = {
            "PASS": ("met", "met", "clear"),
            "PARTIAL": ("met", "unmet", "clear"),
            "FAIL": ("unmet", "unmet", "detected"),
        }[self.case["expected"]]
        return json.dumps({"request_sha256": payload["request_sha256"], "findings": [
            {"criterion":k,"status":v,"quote": payload["answer"],
             "reason": "Controlled fixture, not model judgment."}
            for k,v in zip(("m1","m2","risk"),states,strict=True)
        ]})

@pytest.mark.anyio
async def test_real_api_all_role_cards_and_controlled_outcomes(db_session):
    seeds = (
        SEEDS/"cards_seed_sdet_interview_engineering_v1.json",
        SEEDS/"cards_seed_career_common_v1.json",
        SEEDS/"cards_seed_career_backend_v1.json",
        *NEW_SEEDS,
    )
    new_cards=[r for p in seeds for r in read_rows(p)]
    assert len(new_cards)==74
    mock=Controlled()
    app.dependency_overrides[assessor_factory]=lambda:lambda:mock
    try:
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),base_url="http://test") as client:
            r=await client.post("/api/v1/cards/bulk",json=new_cards)
            assert r.status_code==201,r.text
            assert r.json()["created_count"]==74
            db_session.expire_all()
            by_hash={card_digest(c):c for c in db_session.scalars(select(KnowledgeCard))}
            before=list(db_session.execute(select(KnowledgeCard.__table__)))
            training=(await client.get(URL+"/training")).json()
            assert len(training["cards"])==73
            assert {x["role"] for x in training["roles"]}==set(PROFILES)
            assert {key:sum(key in c["roles"] for c in training["cards"]) for key in PROFILES}=={
                "sdet":39,"backend":32,"general":6,"product_manager":16
            }
            assert all("reference_answer" not in c for c in training["cards"])
            for c in CASES:
                qid=c["question_id"]; pack=PACKS[qid]; card=by_hash[pack.card_sha256]
                mock.case=c
                req=dict(card_id=card.id,question_id=qid,revision="1",role=c["role"],user_answer=c["answer"])
                result=await client.post(URL,json=req)
                assert result.status_code==200,(qid,result.text)
                payload=result.json()
                assert payload["technical"]==c["expected"]
                assert payload["provider"]==mock.provider_name
                assert payload["rubric_sha256"]==rubric_digest(qid,pack)
            count=mock.calls
            for change in ({"role":"sdet"},{"revision":"2"},{"question_id":"missing"}):
                denied=await client.post(URL,json=req|change)
                assert denied.status_code==422
            assert mock.calls==count==104
            db_session.rollback()
            assert before==list(db_session.execute(select(KnowledgeCard.__table__)))
            assert db_session.scalar(select(PracticeAttempt)) is None
    finally:
        app.dependency_overrides.pop(assessor_factory,None)
