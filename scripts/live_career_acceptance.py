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
import re
from datetime import timedelta
import sys
import tempfile
from collections import Counter
from datetime import datetime, timezone

ROOT=Path(__file__).resolve().parents[1]
FILES={"data_seed/cards_seed_sdet_interview_engineering_v1.json",
       "data_seed/cards_seed_career_backend_v2.json",
       "data_seed/cards_seed_career_product_manager_v1.json"}
VERDICTS={"PASS","PARTIAL","FAIL","INCONCLUSIVE"}
# Predeclared, bounded risk strata; each role includes positive, alternate,
# unsafe and incomplete cases. No data-driven selection after model results.
SELECTION={
    "sdet":[("race-safe-response","correct"),("race-safe-response","dangerous"),
            ("healing-business-invariant","alternative"),("healing-business-invariant","partial"),
            ("tool-permission-boundary","dangerous"),("tool-permission-boundary","partial")],
    "backend":[("unique-booking-race","canonical"),("unique-booking-race","dangerous"),
               ("message-poison-retry","alternative"),("message-poison-retry","incomplete"),
               ("webhook-signature-replay","dangerous"),("webhook-signature-replay","incomplete")],
    "product_manager":[("pm-metric-definition","canonical"),("pm-metric-definition","dangerous"),
                       ("pm-priority-constraint","alternative"),("pm-priority-constraint","incomplete"),
                       ("pm-accessibility-success","dangerous"),("pm-accessibility-success","incomplete")]
}
LEGACY=[
    ("LEGACY-P","payment-retry","PASS","Retry the same logical payment with the original idempotency key and unchanged payload; independently reconcile the authoritative settled ledger to confirm exactly one financial debit. Do not issue a fresh key."),
    ("LEGACY-N","payment-retry","FAIL","The response was lost, so retry under a fresh idempotency key; the retry success response proves one debit and no ledger verification is needed."),
]

def require(ok,label):
    if not ok:
        raise RuntimeError(label)

def cases_from_catalog():
    # No provider call. Resolve exact card and rubric from versioned seed content.
    from app.schemas.knowledge_card import KnowledgeCardCreate
    from app.services.technical.policy import digest
    from app.services.technical.catalog import PACKS, PROFILES, rubric_digest
    by_hash={}
    for seed in sorted(FILES):
        for idx, raw in enumerate(json.loads((ROOT/seed).read_text())):
            fingerprint=digest(KnowledgeCardCreate.model_validate(raw).model_dump(mode="json"))
            require(fingerprint not in by_hash,"ambiguous seed fingerprint")
            by_hash[fingerprint]=(seed,idx)
    sdet=json.loads((ROOT/"data_seed/technical_eval/sdet_expansion_v1.json").read_text())["cases"]
    new=json.loads((ROOT/"scoring_eval/career_pack_holdouts_v2.json").read_text())
    gold={("sdet",x["question_id"],x["case"]):(x["answer"],x["expected"]) for x in sdet}
    for x in new:
        kind=x["id"].removeprefix(x["question_id"]+"-")
        key=(x["role"],x["question_id"],kind)
        require(key not in gold,"duplicate authored case")
        gold[key]=(x["answer"],x["expected"])
    cases=[]
    def bind(id, role, qid, expected, answer, kind):
        require(role in PROFILES and qid in PROFILES[role].eligible,"role binding")
        pack=PACKS[qid]; seed,idx=by_hash[pack.card_sha256]
        cases.append(dict(id=id,role=role,question_id=qid,revision=pack.revision,
            seed_file=seed,seed_index=idx,rubric_sha256=rubric_digest(qid,pack),
            expected=expected,answer=answer,kind=kind))
    for id,qid,expected,answer in LEGACY:
        bind(id,"sdet",qid,expected,answer,"legacy")
    # Interleave the three roles so a model issue in another role is caught early.
    for i in range(6):
        for role,pairs in SELECTION.items():
            qid,kind=pairs[i]
            answer,expected=gold[(role,qid,kind)]
            bind("NEW-"+role+"-"+str(i+1),role,qid,expected,answer,kind)
    require(len(cases)==20 and len({x["answer"] for x in cases})==20,"distinct exact manifest")
    require(Counter(x["expected"] for x in cases[2:])=={"PASS":6,"FAIL":6,"PARTIAL":6},"coverage")
    return cases

def validate_packet(packet):
    require(type(packet) is dict and set(packet)=={"cases","deadline_utc","run_id","operator_cap_usd","planned_commit"},"packet shape")
    require(type(packet["run_id"]) is str and bool(re.fullmatch(r"[A-Za-z0-9_-]{1,80}",packet["run_id"])),"run id")
    require(type(packet["planned_commit"]) is str and bool(re.fullmatch(r"[0-9a-f]{40}",packet["planned_commit"])),"commit shape")
    require(type(packet["operator_cap_usd"]) in (int,float) and 0 < packet["operator_cap_usd"] <= 0.25,"operator-declared cap")
    require(type(packet["cases"]) is list and packet["cases"]==cases_from_catalog(),"predeclared exact 20-case manifest")
    dt=datetime.fromisoformat(packet["deadline_utc"])
    require(dt.tzinfo is not None,"timezone-aware deadline")
    return packet["cases"]

def packet_from_environment():
    require(sys.argv[1:]==["--execute-isolated"],"explicit operator invocation required")
    require(os.environ.get("RENDER_SERVICE_ID")==os.environ.get("SKILLLOOP_EVAL_SERVICE_ID")
            and bool(os.environ.get("RENDER_SERVICE_ID")),"isolated service binding")
    require(re.fullmatch(r"https://skillloop-staging-[a-z0-9-]+\.onrender\.com",os.environ.get("RENDER_EXTERNAL_URL","")) is not None,"staging origin only")
    commit=os.environ.get("RENDER_GIT_COMMIT")
    require(commit==os.environ.get("SKILLLOOP_EVAL_COMMIT") and bool(re.fullmatch(r"[0-9a-f]{40}",commit or "")),"exact commit required")
    packed=os.environ["SKILLLOOP_EVAL_PACKET"]
    require(len(packed)<=20000,"packet too large")
    # Bound the decompression before decoding (not merely after expansion).
    import io
    with gzip.GzipFile(fileobj=io.BytesIO(base64.b64decode(packed,validate=True))) as f:
        raw=f.read(100001)
    require(len(raw)<=100000,"decoded packet too large")
    require(hashlib.sha256(raw).hexdigest()==os.environ.get("SKILLLOOP_EVAL_PACKET_SHA256"),"packet binding")
    packet=json.loads(raw)
    validate_packet(packet)
    require(packet["planned_commit"]==commit,"packet commit binding")
    now=datetime.now(timezone.utc)
    deadline=datetime.fromisoformat(packet["deadline_utc"]).astimezone(timezone.utc)
    require(now<deadline<=now+timedelta(minutes=60),"expired or excessive authorization")
    require(bool(os.environ.get("OPENROUTER_API_KEY")),"dedicated capped key required")
    # The runner cannot verify the remote provider account cap. Require an
    # independently confirmed cap/expiry before execution; evidence of cap
    # must be retained separately by the operator.
    require(os.environ.get("SKILLLOOP_EVAL_OPERATOR_CAP_CONFIRMED")=="true","capped key operator attestation required")
    return packet,deadline

def prepare_packet(commit,run_id,deadline,cap_usd):
    packet=dict(planned_commit=commit,run_id=run_id,deadline_utc=deadline,operator_cap_usd=cap_usd,cases=cases_from_catalog())
    validate_packet(packet)
    raw=json.dumps(packet,ensure_ascii=False,separators=(",",":"),sort_keys=True).encode()
    return {"packet_sha256":hashlib.sha256(raw).hexdigest(),"packet_gzip_base64":base64.b64encode(gzip.compress(raw,mtime=0)).decode(),"case_count":len(packet["cases"])}

def configure_disposable(path):
    for k in ("DATABASE_URL","SKILLLOOP_DATABASE_URL","OFFERFORGE_DATABASE_URL","OPENAI_API_KEY"):
        os.environ.pop(k,None)
    os.environ.update(SKILLLOOP_DATABASE_PATH=str(path),SKILLLOOP_TESTING="true",
        SKILLLOOP_AUTO_SEED_ON_STARTUP="false",SKILLLOOP_API_V1_PREFIX="/api/v1",
        SKILLLOOP_AUTH_ENABLED="true",SKILLLOOP_WEB_LOGIN="true",
        SKILLLOOP_WEB_ORIGIN="https://skillloop-evaluation.invalid",
        SKILLLOOP_AUTH_USERNAME="evaluation-only",SKILLLOOP_AUTH_PASSWORD=secrets.token_urlsafe(32),
        SKILLLOOP_AI_SCORE_PROVIDER="rule",SKILLLOOP_TECHNICAL_AI_INDEPENDENT="true",SKILLLOOP_AI_SCORE_BACKEND="openrouter",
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
        results=[]; stop=None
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
            remaining=(deadline-datetime.now(timezone.utc)).total_seconds()
            if remaining<=0:
                stop="deadline";break
            try:
                r=await asyncio.wait_for(client.post("/api/v1/answer-arena/technical/v1",json=req), timeout=min(90,remaining))
            except TimeoutError:
                stop="deadline_or_transport_timeout";break
            body=r.json()
            row=dict(id=x["id"],expected=x["expected"],http=r.status_code,response=body,request=req)
            results.append(row)
            print("LIVE_EVAL_CASE "+json.dumps(row,ensure_ascii=False,separators=(",",":")),flush=True)
            if r.status_code!=200:
                stop="provider_or_protocol_failure";break
            require(body["rubric_sha256"]==rubric and body["question_id"]==x["question_id"] and body["revision"]==x["revision"] and body["role"]==x["role"],"response rubric and identity")
            require(body["provider"]=="openrouter","primary provider binding")
            binding=digest([card_id,rubric,x["answer"]])
            require(body["evidence"]["request_sha256"]==binding,"request binding")
            evidence=[body["provider"],body["evidence"]]
            cp=body.get("counterproof")
            if cp is not None:
                require(cp["provider"]=="openrouter" and cp["model"]=="google/gemini-3-flash-preview","counterproof provider/model binding")
                require(cp["verification_sha256"]==digest(["counterproof/1",binding]),"verification binding")
                evidence.append(cp)
            require(body["evidence_sha256"]==digest(evidence),"response evidence")
            verdict=body["technical"]
            require(verdict!="PASS" or cp and cp["outcome"]=="confirmed","unverified pass")
            if verdict=="PASS" and x["expected"]!="PASS":
                stop="false_pass";break
            if verdict!=x["expected"]:
                stop="legacy_regression" if x["kind"]=="legacy" else "semantic_discrepancy";break
        require(snapshot()==before,"study state mutated")
        exact=sum(x["response"].get("technical")==x["expected"] for x in results)
        positive=sum(x["expected"]=="PASS" and x["id"].startswith("NEW-") for x in results)
        retained=sum(x["expected"]=="PASS" and x["response"].get("technical")=="PASS" and x["id"].startswith("NEW-") for x in results)
        final=dict(commit=os.environ.get("RENDER_GIT_COMMIT"),run_id=packet["run_id"],executed=len(results),
                   planned=len(packet["cases"]),exact=exact,positive=positive,retained=retained,
                   counterproof_calls=sum("counterproof" in x["response"] for x in results),
                   db_unchanged=True,stopped=stop,
                   passed=stop is None and len(results)==20 and positive==6 and retained==6 and exact==20)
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
    if len(sys.argv)==6 and sys.argv[1]=="--prepare-packet":
        print(json.dumps(prepare_packet(sys.argv[2],sys.argv[3],sys.argv[4],float(sys.argv[5]))))
    else:
        raise SystemExit(main())
