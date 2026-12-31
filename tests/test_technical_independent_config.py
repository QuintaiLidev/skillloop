import json
import httpx
import pytest
from app.api import technical
from app.core.config import Settings,load_settings
from app.services.technical import provider
from app.services.exceptions import AiScoringUnavailableError
from tests.test_technical import arena,URL,request
from tests.test_direct_assessment import GOOD,fixture_checks

pytestmark=pytest.mark.anyio
@pytest.mark.parametrize("independent,enabled,expected",[
    (False,True,503),(True,False,503),(True,True,200),
])
async def test_technical_ai_independent_of_legacy_rule(arena,monkeypatch,independent,enabled,expected):
    client,cards=arena
    s=Settings(ai_score_provider="rule",ai_score_backend="openrouter",openrouter_api_key="dummy",
        technical_score_enabled=enabled,technical_ai_independent=independent,
        technical_direct_assessment=True,technical_counterproof_enabled=True,
        technical_score_model="first",technical_counterproof_model="second")
    monkeypatch.setattr(provider,"get_settings",lambda:s)
    monkeypatch.setattr(technical,"get_settings",lambda:s)
    calls=[]
    def send(self,req,**kwargs):
        wire=json.loads(req.content);calls.append(wire)
        p=json.loads(wire["messages"][1]["content"])
        result=fixture_checks(p,"confirm")
        return httpx.Response(200,request=req,json={"choices":[{"index":0,"finish_reason":"stop",
          "message":{"role":"assistant","content":json.dumps(result)}}]})
    monkeypatch.setattr(httpx.Client,"send",send)
    opt=await client.get(URL+"/options",params={"card_id":cards[17].id})
    assert opt.status_code==200
    assert opt.json()["service_state"]==("configured" if expected==200 else "disabled" if not enabled else "unconfigured")
    res=await client.post(URL,json=request(cards,answer=GOOD))
    assert res.status_code==expected
    assert len(calls)==(2 if expected==200 else 0)
    if expected==200:assert res.json()["technical"]=="PASS"
    assert s.ai_score_provider=="rule"

async def test_independent_flag_default_off():
    assert not load_settings({}).technical_ai_independent
    assert load_settings({"SKILLLOOP_TECHNICAL_AI_INDEPENDENT":"true"}).technical_ai_independent
