"""Explicit one-shot post-deploy smoke, using normal authenticated HTTPS API.

Run in the approved isolated Render service, in a separate process beside
Uvicorn. Never run on app startup or production unless an operator expressly
configures the isolated start command. No credential value is read by the
operator, printed or forwarded away from its matching staging service.
"""
import json
import os
import time
from datetime import datetime, timezone

import httpx
from scripts.live_technical_acceptance import packet_from_environment, require
from app.services.technical.policy import digest

def main():
    try:
        packet,deadline=packet_from_environment()
        target=os.environ["RENDER_EXTERNAL_URL"]
        commit=os.environ["RENDER_GIT_COMMIT"]
        src=os.environ.get("SKILLLOOP_AUTH_USERNAME") or os.environ.get("OFFERFORGE_AUTH_USERNAME")
        pw=os.environ.get("SKILLLOOP_AUTH_PASSWORD") or os.environ.get("OFFERFORGE_AUTH_PASSWORD")
        require(bool(src and pw),"test account unavailable")
        # Requests use exact staging origin and existing configured service auth.
        with httpx.Client(base_url=target,auth=(src,pw),follow_redirects=False,timeout=90) as client:
            first=None
            for _ in range(60):
                if datetime.now(timezone.utc)>=deadline: raise RuntimeError("deadline")
                try:
                    r=client.get("/api/v1/answer-arena/technical/v1/options",params=dict(card_id=18),timeout=8)
                except httpx.TransportError:
                    time.sleep(2);continue
                if r.status_code==401: raise RuntimeError("auth rejected")
                if r.status_code==200:
                    opt=r.json()
                    if opt.get("deployment_revision")==commit and opt.get("assessment_method")=="criterion-assessment/1" and opt.get("counterproof_required"):
                        first=opt;break
                time.sleep(2)
            require(first is not None,"exact revision not ready")
            require(client.get("/api/v1/health",auth=None).status_code==200,"health")
            require(client.get("/api/v1/cards",auth=None).status_code==401,"auth control")
            def state():
                cards=client.get("/api/v1/cards",params={"limit":100}).json()
                history=client.get("/api/v1/reviews/history",params={"limit":50}).json()
                require(cards["total"]==36 and not history["items"],"disposable baseline required")
                rows=cards["items"]
                require(len(rows)==36 and all(x["mastery_level"]=="new" and x["consecutive_correct_count"]==0 and x["total_error_count"]==0 for x in rows),"disposable state")
                return rows,history
            before=state()
            for x in packet["cases"][:2]:
                require(datetime.now(timezone.utc)<deadline,"deadline")
                card_id=x["seed_index"]+1
                opts=client.get("/api/v1/answer-arena/technical/v1/options",params={"card_id":card_id}).json()
                require(opts["deployment_revision"]==commit and any(o["rubric_sha256"]==x["rubric_sha256"] and o["role"]==x["role"] for o in opts["options"]),"exact deployed rubric")
                req=dict(card_id=card_id,question_id=x["question_id"],revision=x["revision"],role=x["role"],user_answer=x["answer"])
                res=client.post("/api/v1/answer-arena/technical/v1",json=req)
                body=res.json()
                print("STAGING_SMOKE_CASE "+json.dumps(dict(id=x["id"],http=res.status_code,expected=x["expected"],actual=body.get("technical"),response=body,request=req),ensure_ascii=False,separators=(",",":")),flush=True)
                require(res.status_code==200 and body["technical"]==x["expected"],"semantic smoke failure")
                require(body["rubric_sha256"]==x["rubric_sha256"],"rubric binding")
                binding=digest([card_id,x["rubric_sha256"],x["answer"]])
                require(body["evidence"]["request_sha256"]==binding,"request binding")
                evidence=[body["provider"],body["evidence"]]
                cp=body.get("counterproof")
                if body["technical"]=="PASS":
                    require(cp and cp["outcome"]=="confirmed" and cp["verification_sha256"]==digest(["counterproof/1",binding]),"counterproof pass gate")
                if cp:evidence.append(cp)
                require(body["evidence_sha256"]==digest(evidence),"evidence digest")
                require(all(x["reason"].startswith("criterion-assessment/1:") for x in body["evidence"]["findings"]),"direct route")
            require(state()==before,"state changed")
        print("STAGING_SMOKE_FINAL "+json.dumps(dict(commit=commit,passed=True,requests=2,db_unchanged=True,legacy_provider=os.environ.get("SKILLLOOP_AI_SCORE_PROVIDER"),independent_technical=os.environ.get("SKILLLOOP_TECHNICAL_AI_INDEPENDENT"))),flush=True)
        return 0
    except Exception as exc:
        print("STAGING_SMOKE_ABORT "+type(exc).__name__,flush=True)
        return 1

if __name__=="__main__": raise SystemExit(main())
