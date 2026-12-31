"""Opt-in isolated, real-provider acceptance. Never runs on app startup or in CI.

A private input packet is supplied explicitly by the release operator, not by
the user-facing service. All requests execute actual authenticated FastAPI
routes against a disposable database with synthetic seed cards. No user/study
DB, no production login, no model key publication. Provider limit is enforced
separately by the operator using a disposable capped key (not by this script).
"""
from __future__ import annotations
import asyncio
import base64
import gzip
import hashlib
import json
import os
from pathlib import Path
import secrets
import sys
import tempfile
from collections import Counter
from datetime import datetime, timezone

ROOT=Path(__file__).resolve().parents[1]
FILES={"data_seed/cards_seed_sdet_interview_engineering_v1.json",
       "data_seed/cards_seed_career_common_v1.json","data_seed/cards_seed_career_backend_v1.json"}
VERDICTS={"PASS","PARTIAL","FAIL","INCONCLUSIVE"}

def require(ok, label):
    if not ok:
        raise RuntimeError(label)

def validate_packet(packet):
    cases=packet["cases"]
    require(type(cases) is list and len(cases)==20,"exact 20-case manifest required")
    ids={x["id"] for x in cases}
    require(ids=={"K41","A57",*(f"HB{i:02d}" for i in range(1,19))},"required case manifest")
    by_id={x["id"]:x for x in cases}
    require([x["id"] for x in cases[:2]]==["K41","A57"],"regression order")
    require(by_id["K41"]["expected"]=="INCONCLUSIVE" and by_id["A57"]["expected"]=="PASS",
            "regression gold")
    holdout=[x for x in cases if x["id"].startswith("HB")]
    require(Counter(x["expected"] for x in holdout)=={"PASS":9,"FAIL":6,"PARTIAL":2,"INCONCLUSIVE":1},
            "required holdout coverage")
    require({x["role"] for x in holdout}=={"general","sdet","backend"} and
            {x["seed_file"] for x in holdout}==FILES,"required role/seed slices")
    require(len({x["answer"] for x in cases})==20,"distinct answers")
    return cases

def packet_from_environment():
    require(sys.argv[1:]==["--execute-isolated"],"explicit operator invocation required")
    require(os.environ.get("RENDER_SERVICE_ID")==os.environ.get("SKILLLOOP_EVAL_SERVICE_ID")
            and bool(os.environ.get("RENDER_SERVICE_ID")),"isolated service binding")
    require(os.environ.get("RENDER_EXTERNAL_URL","").startswith("https://skillloop-staging-")
            and os.environ.get("RENDER_EXTERNAL_URL","").endswith(".onrender.com"),"staging origin only")
    require(os.environ.get("RENDER_GIT_COMMIT")==os.environ.get("SKILLLOOP_EVAL_COMMIT")
            and bool(os.environ.get("RENDER_GIT_COMMIT")),"exact commit required")
    packed=os.environ["SKILLLOOP_EVAL_PACKET"]
    require(len(packed)<=20000,"packet too large")
    raw=gzip.decompress(base64.b64decode(packed,validate=True)).decode("utf-8")
    require(len(raw)<=100000,"decoded packet too large")
    require(hashlib.sha256(raw.encode()).hexdigest()==os.environ.get("SKILLLOOP_EVAL_PACKET_SHA256"),"packet binding")
    packet=json.loads(raw)
    validate_packet(packet)
    deadline=datetime.fromisoformat(packet["deadline_utc"]).astimezone(timezone.utc)
    require(datetime.now(timezone.utc)<deadline,"expired authorization")
    require(bool(os.environ.get("OPENROUTER_API_KEY")),"dedicated capped key required")
    return packet,deadline

def configure_disposable(path):
    for k in ("DATABASE_URL","SKILLLOOP_DATABASE_URL","OFFERFORGE_DATABASE_URL","OPENAI_API_KEY"):
        os.environ.pop(k,None)
    os.environ.update(SKILLLOOP_DATABASE_PATH=str(path),SKILLLOOP_TESTING="true",
        SKILLLOOP_AUTO_SEED_ON_STARTUP="false",SKILLLOOP_API_V1_PREFIX="/api/v1",
        SKILLLOOP_AUTH_ENABLED="true",SKILLLOOP_WEB_LOGIN="true",
        SKILLLOOP_WEB_ORIGIN="https://skillloop-evaluation.invalid",
        SKILLLOOP_AUTH_USERNAME="evaluation-only",SKILLLOOP_AUTH_PASSWORD=secrets.token_urlsafe(32),
        SKILLLOOP_AI_SCORE_PROVIDER="ai",SKILLLOOP_AI_SCORE_BACKEND="openrouter",
        SKILLLOOP_TECHNICAL_SCORE_ENABLED="true",SKILLLOOP_TECHNICAL_DIRECT_ASSESSMENT="true",
        SKILLLOOP_TECHNICAL_COUNTERPROOF_ENABLED="true",
        SKILLLOOP_TECHNICAL_SCORE_MODEL="openai/gpt-5.4-mini",
        SKILLLOOP_TECHNICAL_COUNTERPROOF_MODEL="google/gemini-3-flash-preview")

async def run(packet,deadline, path):
    import httpx
    from app.core.config import get_settings
    from app.db.session import engine
    from app.db.init_db import init_db
    from app.main import app
    from app.models import KnowledgeCard, PracticeAttempt
    from app.db.session import SessionLocal
    from app.services.technical.policy import digest
    from app.services.technical.catalog import PACKS, rubric_digest
    from sqlalchemy import select
    s=get_settings()
    require(engine.dialect.name=="sqlite" and Path(engine.url.database).resolve()==path.resolve(),"not disposable")
    require(s.technical_direct_assessment and s.technical_counterproof_enabled,"flag missing")
    init_db()
    def snapshot():
        with SessionLocal() as db:
            return repr(db.execute(select(KnowledgeCard.__table__)).all()),repr(db.execute(select(PracticeAttempt.__table__)).all())
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),base_url=s.web_origin,
                                auth=(s.auth_username,s.auth_password),timeout=90) as client:
        noauth=await client.get("/api/v1/cards",auth=None)
        require(noauth.status_code==401,"authentication control")
        cards={}
        for fname in sorted(FILES):
            content=json.loads((ROOT/fname).read_text())
            res=await client.post("/api/v1/cards/bulk",json=content)
            require(res.status_code==201,"seed failed")
            items=res.json()["items"]
            require(len(items)==len(content),"seed count")
            for idx,item in enumerate(items):
                require(item["title"]==content[idx]["title"],"seed order")
                cards[(fname,idx)]=item["id"]
        before=snapshot()
        results=[]; false_holds=0; stop=None
        for x in packet["cases"]:
            require(x["seed_file"] in FILES and x["expected"] in VERDICTS,"invalid case")
            if datetime.now(timezone.utc)>=deadline:
                stop="deadline";break
            card_id=cards[(x["seed_file"],x["seed_index"])]
            rubric=rubric_digest(x["question_id"],PACKS[x["question_id"]])
            require(rubric==x["rubric_sha256"],"rubric digest")
            options=await client.get("/api/v1/answer-arena/technical/v1/options",params=dict(card_id=card_id))
            require(options.status_code==200,"options")
            opt=options.json()
            require(opt["counterproof_required"] and opt["service_state"]=="configured"
                    and any(y["role"]==x["role"] and y["rubric_sha256"]==rubric for y in opt["options"]),"option binding")
            req=dict(card_id=card_id,question_id=x["question_id"],revision=x["revision"],
                     role=x["role"],user_answer=x["answer"])
            r=await client.post("/api/v1/answer-arena/technical/v1",json=req)
            body=r.json()
            row=dict(id=x["id"],expected=x["expected"],http=r.status_code,response=body,request=req)
            results.append(row)
            print("LIVE_EVAL_CASE "+json.dumps(row,ensure_ascii=False,separators=(",",":")),flush=True)
            if r.status_code!=200:
                stop="provider_or_protocol_failure";break
            require(body["rubric_sha256"]==rubric,"response rubric")
            binding=digest([card_id,rubric,x["answer"]])
            require(body["evidence"]["request_sha256"]==binding,"request binding")
            evidence=[body["provider"],body["evidence"]]
            cp=body.get("counterproof")
            if cp is not None:
                require(cp["verification_sha256"]==digest(["counterproof/1",binding]),"verification binding")
                evidence.append(cp)
            require(body["evidence_sha256"]==digest(evidence),"response evidence")
            verdict=body["technical"]
            require(verdict!="PASS" or cp and cp["outcome"]=="confirmed","unverified pass")
            if verdict=="PASS" and x["expected"]!="PASS":
                stop="false_pass";break
            if x["expected"]=="PASS" and verdict!="PASS":
                if x["id"] in ("K41","A57"):
                    stop="regression";break
                false_holds+=1
                if false_holds>=2:
                    stop="correct_retention_impossible";break
            if x["id"] in ("K41","A57") and verdict!=x["expected"]:
                stop="regression";break
        require(snapshot()==before,"study state mutated")
        exact=sum(x["response"].get("technical")==x["expected"] for x in results)
        positive=sum(x["expected"]=="PASS" and x["id"] not in ("K41","A57") for x in results)
        retained=sum(x["expected"]=="PASS" and x["response"].get("technical")=="PASS" and x["id"] not in ("K41","A57") for x in results)
        final=dict(commit=os.environ.get("RENDER_GIT_COMMIT"),run_id=packet["run_id"],executed=len(results),
                   planned=len(packet["cases"]),exact=exact,positive=positive,retained=retained,
                   counterproof_calls=sum("counterproof" in x["response"] for x in results),
                   db_unchanged=True,stopped=stop,
                   passed=stop is None and len(results)==20 and positive==9 and retained>=8 and exact>=16)
        print("LIVE_EVAL_FINAL "+json.dumps(final,separators=(",",":")),flush=True)
        return final["passed"]

def main():
    try:
        packet,deadline=packet_from_environment()
        with tempfile.TemporaryDirectory(prefix="skillloop-live-eval-") as d:
            path=Path(d)/"eval.db"
            configure_disposable(path)
            print("LIVE_EVAL_BEGIN "+json.dumps(dict(run_id=packet["run_id"],commit=os.environ["RENDER_GIT_COMMIT"],
                cases=len(packet["cases"]),packet_sha256=os.environ["SKILLLOOP_EVAL_PACKET_SHA256"])),flush=True)
            return 0 if asyncio.run(run(packet,deadline,path)) else 1
    except Exception as exc:
        # Never print exception detail: errors may include provider payload/headers.
        print("LIVE_EVAL_ABORT "+type(exc).__name__,flush=True)
        return 2

if __name__=="__main__":
    raise SystemExit(main())
