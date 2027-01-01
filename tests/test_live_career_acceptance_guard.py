import base64
import copy
import gzip
import hashlib
import json
import sys
from collections import Counter
from datetime import datetime, timedelta, timezone

import pytest

from scripts import live_career_acceptance as gate

COMMIT = "a" * 40

def packet():
    return dict(planned_commit=COMMIT, run_id="offline-validator",
                deadline_utc=(datetime.now(timezone.utc)+timedelta(minutes=20)).isoformat(),
                operator_cap_usd=0.10, cases=gate.cases_from_catalog())

def setenv(monkeypatch,p):
    raw=json.dumps(p,separators=(",",":"),sort_keys=True).encode()
    for key,val in {
        "RENDER_SERVICE_ID":"synthetic-isolated","SKILLLOOP_EVAL_SERVICE_ID":"synthetic-isolated",
        "RENDER_EXTERNAL_URL":"https://skillloop-staging-local-fixture.onrender.com",
        "RENDER_GIT_COMMIT":COMMIT,"SKILLLOOP_EVAL_COMMIT":COMMIT,
        "SKILLLOOP_EVAL_PACKET":base64.b64encode(gzip.compress(raw)).decode(),
        "SKILLLOOP_EVAL_PACKET_SHA256":hashlib.sha256(raw).hexdigest(),
        "OPENROUTER_API_KEY":"not-a-real-key", "SKILLLOOP_EVAL_OPERATOR_CAP_CONFIRMED":"true"
    }.items(): monkeypatch.setenv(key,val)
    monkeypatch.setattr(sys,"argv",["test","--execute-isolated"])

def test_exact_risk_strata_deterministic():
    p=packet(); assert gate.validate_packet(p)==gate.cases_from_catalog()
    assert len(p["cases"])==20
    assert Counter(x["expected"] for x in p["cases"][2:])=={"PASS":6,"FAIL":6,"PARTIAL":6}
    assert Counter(x["role"] for x in p["cases"][2:])=={"sdet":6,"backend":6,"product_manager":6}
    assert all({x["expected"] for x in p["cases"][2:] if x["role"]==role}=={"PASS","FAIL","PARTIAL"} for role in gate.SELECTION)
    assert len({x["question_id"] for x in p["cases"][2:]})==9
    assert p["cases"][0]["kind"]=="legacy" and p["cases"][1]["kind"]=="legacy"
    args=[COMMIT,p["run_id"],p["deadline_utc"],0.1]
    x=gate.prepare_packet(*args); assert x==gate.prepare_packet(*args)
    raw=gzip.decompress(base64.b64decode(x["packet_gzip_base64"]))
    assert hashlib.sha256(raw).hexdigest()==x["packet_sha256"]
    assert json.loads(raw)==p

@pytest.mark.parametrize("mutation",[
    lambda p:p["cases"].pop(),
    lambda p:p["cases"].reverse(),
    lambda p:p["cases"][3].update(expected="FAIL"),
    lambda p:p["cases"][3].update(answer="substitute"),
    lambda p:p["cases"][3].update(seed_index=17),
    lambda p:p["cases"][3].update(rubric_sha256="b"*64),
    lambda p:p["cases"][3].update(role="general"),
    lambda p:p.update(planned_commit="not-a-sha"),
    lambda p:p.update(operator_cap_usd=0.26),
    lambda p:p.update(operator_cap_usd=True),
    lambda p:p.update(deadline_utc="2027-01-01T12:00:00"),
])
def test_mutated_packet_refused(mutation):
    p=packet(); mutation(p)
    with pytest.raises((RuntimeError,ValueError)): gate.validate_packet(p)

def test_operator_guard_valid_without_call(monkeypatch):
    p=packet(); setenv(monkeypatch,p); assert gate.packet_from_environment()[0]==p

@pytest.mark.parametrize("key,value",[
    ("RENDER_SERVICE_ID","wrong"),
    ("RENDER_EXTERNAL_URL","https://offerforge-oteq.onrender.com"),
    ("RENDER_EXTERNAL_URL","https://skillloop-staging-fixture.evil.onrender.com"),
    ("RENDER_GIT_COMMIT","c"*40),
    ("SKILLLOOP_EVAL_COMMIT","b"*40),
    ("OPENROUTER_API_KEY",""),
    ("SKILLLOOP_EVAL_OPERATOR_CAP_CONFIRMED","false"),
    ("SKILLLOOP_EVAL_PACKET_SHA256","0"*64),
])
def test_execution_guard_denies_wrong_scope(monkeypatch,key,value):
    p=packet(); setenv(monkeypatch,p); monkeypatch.setenv(key,value)
    with pytest.raises(RuntimeError): gate.packet_from_environment()

@pytest.mark.parametrize("minutes",[-1,61])
def test_deadline_denies_expired_or_excessive(monkeypatch,minutes):
    p=packet(); p["deadline_utc"]=(datetime.now(timezone.utc)+timedelta(minutes=minutes)).isoformat(); setenv(monkeypatch,p)
    with pytest.raises(RuntimeError):gate.packet_from_environment()
