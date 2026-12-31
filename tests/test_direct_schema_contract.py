import json
import pytest
from app.services.technical import counterproof
from app.services.technical.direct_assessment import PROTOCOL
from app.services.technical.policy import InvalidEvidence

def test_direct_schema_and_validator_are_equivalent():
    payload=json.dumps(dict(request_sha256="a"*64,question="fixture",mandatory={"m":"Required behavior"},
                            critical={"c":"Forbidden action"},answer="One sentence. Another sentence."))
    c=counterproof.prepare(payload,namespace=PROTOCOL)
    n=len(c.spans)
    assert set(c.schema)=={"type","additionalProperties","properties","required"}
    for k,required in [("m",True),("c",False)]:
        variants=c.schema["properties"]["checks"]["properties"][k]["anyOf"]
        expected=counterproof.REQUIRED_STATES if required else counterproof.FORBIDDEN_STATES
        assert {v["properties"]["state"]["enum"][0] for v in variants}==set(expected)
        for state in counterproof.REQUIRED_STATES+counterproof.FORBIDDEN_STATES:
            for s in range(-2,n+1):
                for r in range(-2,n+1):
                    parsed=counterproof.Row(state=state,support=s,risk=r)
                    def ok(v):
                        p=v["properties"]
                        return state in p["state"]["enum"] and p["support"]["minimum"]<=s<=p["support"]["maximum"] and p["risk"]["minimum"]<=r<=p["risk"]["maximum"]
                    try:counterproof._validate_indices(parsed,required,n); valid=True
                    except InvalidEvidence:valid=False
                    assert any(ok(v) for v in variants)==valid,(k,state,s,r)
    # The independent Gemini counterproof previously worked; unchanged wire schema.
    legacy=counterproof.prepare(payload)
    assert "anyOf" not in legacy.schema["properties"]["checks"]["properties"]["m"]
    assert legacy.verification_binding!=c.verification_binding
