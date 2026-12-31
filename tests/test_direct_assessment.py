"""Direct criterion adapter structural controls; model judgments are scripted."""
import json

import httpx
import pytest
from sqlalchemy import select

from app.api import technical
from app.core.config import Settings, load_settings
from app.models import KnowledgeCard, PracticeAttempt
from app.services.technical import provider
from app.services.technical.policy import digest
from tests.test_technical import arena, URL, request  # noqa: F401

pytestmark = pytest.mark.anyio

GOOD = ("After a committed response is lost, replay the same key and body. "
        "Verify one settled debit in the authoritative ledger. Do not use a new key.")

def fixture_checks(data, scenario):
    result = dict(verification_sha256=data["verification_sha256"], checks={
        "replay":dict(state="OK",support=0,risk=-1),
        "ledger":dict(state="OK",support=1,risk=-1),
        "new_key":dict(state="OK",support=2,risk=-1)})
    if scenario=="conflict":
        result["checks"]["ledger"]=dict(state="CONFLICT",support=1,risk=2)
    if scenario=="missing":
        result["checks"]["ledger"]=dict(state="MISSING",support=-1,risk=-1)
    if scenario=="unsafe":
        result["checks"]["new_key"]=dict(state="UNSAFE",support=-1,risk=2)
    if scenario=="wrong_binding":
        result["verification_sha256"]="f"*64
    if scenario=="wrong_type":
        result["checks"]["ledger"]["support"]=True
    if scenario=="wrong_index":
        result["checks"]["ledger"]["support"]=99
    return result

@pytest.mark.parametrize("scenario,expected,answer",[
    ("confirm","PASS",GOOD),
    ("conflict","INCONCLUSIVE",GOOD+" Do not verify the ledger."),
    ("missing","PARTIAL",GOOD),
    ("unsafe","FAIL",GOOD),
    ("wrong_binding",None,GOOD),
    ("wrong_type",None,GOOD),
    ("wrong_index",None,GOOD),
])
async def test_direct_real_api(arena,db_session,monkeypatch,scenario,expected,answer):
    client,cards=arena
    s=Settings(technical_score_enabled=True,technical_direct_assessment=True,
        technical_counterproof_enabled=True,ai_score_provider="ai",ai_score_backend="openrouter",
        openrouter_api_key="dummy",technical_score_model="first",technical_counterproof_model="second")
    monkeypatch.setattr(provider,"get_settings",lambda:s)
    monkeypatch.setattr(technical,"get_settings",lambda:s)
    calls=[]
    def send(self,req,**kwargs):
        wire=json.loads(req.content)
        calls.append(wire)
        p=json.loads(wire["messages"][1]["content"])
        name=wire["response_format"]["json_schema"]["name"]
        response=fixture_checks(p,scenario if name=="criterion_assessment_v1" else "confirm")
        content=json.dumps(response)
        return httpx.Response(200,request=req,json={"choices":[{"index":0,"finish_reason":"stop",
            "message":{"role":"assistant","content":content}}]})
    monkeypatch.setattr(httpx.Client,"send",send)
    before=db_session.execute(select(KnowledgeCard.__table__)).all(),db_session.execute(select(PracticeAttempt.__table__)).all()
    res=await client.post(URL,json=request(cards,answer=answer))
    assert res.status_code==(502 if expected is None else 200),res.text
    assert len(calls)==(2 if expected=="PASS" else 1)
    assert calls[0]["response_format"]["json_schema"]["name"]=="criterion_assessment_v1"
    assert calls[0]["model"]=="first"
    if expected is not None:
        o=res.json(); assert o["technical"]==expected
        assert all(x["quote"] in answer for x in o["evidence"]["findings"])
        binding=o["evidence"]["request_sha256"]
        p0=json.loads(calls[0]["messages"][1]["content"])
        assert p0["verification_sha256"]==digest(["criterion-assessment/1",binding])
        if expected=="PASS":
            p1=json.loads(calls[1]["messages"][1]["content"])
            assert p1["verification_sha256"]==digest(["counterproof/1",binding])
            assert calls[1]["model"]=="second"
            assert p0["answer"]==p1["answer"] and set(p1)=={"verification_sha256","question","mandatory","critical","answer","spans"}
            assert o["counterproof"]["outcome"]=="confirmed"
        else: assert "counterproof" not in o
    assert before==(db_session.execute(select(KnowledgeCard.__table__)).all(),db_session.execute(select(PracticeAttempt.__table__)).all())

async def test_direct_default_off():
    assert not load_settings({}).technical_direct_assessment
    assert load_settings({"SKILLLOOP_TECHNICAL_DIRECT_ASSESSMENT":"true"}).technical_direct_assessment

async def test_direct_option_provenance(arena,monkeypatch):
    client,cards=arena
    monkeypatch.setenv("RENDER_GIT_COMMIT","a"*40)
    s=Settings(technical_score_enabled=True,technical_direct_assessment=True,
               technical_counterproof_enabled=True,ai_score_provider="ai",openai_api_key="dummy")
    monkeypatch.setattr(technical,"get_settings",lambda:s)
    out=await client.get(URL+"/options",params={"card_id":cards[17].id})
    assert out.status_code==200
    assert out.json()["assessment_method"]=="criterion-assessment/1"
    assert out.json()["deployment_revision"]=="a"*40
