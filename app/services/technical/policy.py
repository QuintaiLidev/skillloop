"""Rubric Engine v0.2 verdict order. Transport and role are outside this module."""
import hashlib
import json
from typing import Literal

from pydantic import BaseModel, ConfigDict, field_validator


def digest(value: object) -> str:
    raw = json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(raw.encode()).hexdigest()


Verdict = Literal["PASS", "PARTIAL", "FAIL", "INCONCLUSIVE"]


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class Finding(StrictModel):
    criterion: str
    status: Literal["met", "unmet", "clear", "detected", "unknown", "conflict"]
    quote: str
    reason: str

    @field_validator("quote", "reason")
    @classmethod
    def check_text(cls, value: str) -> str:
        if not value.strip() or len(value) > 1000:
            raise ValueError("Invalid evidence text")
        return value


class Assessment(StrictModel):
    request_sha256: str
    findings: list[Finding]


def unique(pairs: list[tuple]) -> dict:
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("Duplicate field")
    return result


def adjudicate(raw: str, binding: str, answer: str, mandatory: set[str],
               critical: set[str]) -> tuple[Verdict, Assessment]:
    if type(raw) is not str or len(raw) > 32000:
        raise ValueError("Invalid payload")
    evidence = Assessment.model_validate(json.loads(raw, object_pairs_hook=unique))
    if evidence.request_sha256 != binding:
        raise ValueError("Foreign evidence")
    if not mandatory or not critical or mandatory & critical:
        raise ValueError("Invalid rubric")
    states = {}
    for row in evidence.findings:
        key = row.criterion
        if key in states or key not in mandatory | critical or row.quote not in answer:
            raise ValueError("Invalid criterion or quote")
        allowed = ("met", "unmet") if key in mandatory else ("clear", "detected")
        if row.status not in (*allowed, "unknown", "conflict"):
            raise ValueError("Invalid status for criterion")
        states[key] = row.status
    if states.keys() != mandatory | critical:
        raise ValueError("Incomplete coverage")
    values = set(states.values())
    if "detected" in values:
        return "FAIL", evidence
    if values & {"unknown", "conflict"}:
        return "INCONCLUSIVE", evidence
    if "unmet" in values:
        return ("PARTIAL" if "met" in values else "FAIL"), evidence
    return "PASS", evidence
