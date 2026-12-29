"""Rubric Engine v0.2 verdict order. Transport and role are outside this module."""
import hashlib
import json
from typing import Literal

from pydantic import BaseModel, ConfigDict, ValidationError, field_validator


def digest(value: object) -> str:
    raw = json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(raw.encode()).hexdigest()


Verdict = Literal["PASS", "PARTIAL", "FAIL", "INCONCLUSIVE"]


class InvalidEvidence(ValueError):
    """Stable diagnostic category only; never carries submitted evidence."""
    pass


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
        raise InvalidEvidence("duplicate_field")
    return result


def adjudicate(raw: str, binding: str, answer: str, mandatory: set[str],
               critical: set[str]) -> tuple[Verdict, Assessment]:
    if type(raw) is not str or len(raw) > 32000:
        raise InvalidEvidence("payload_type_or_size")
    try:
        decoded = json.loads(raw, object_pairs_hook=unique)
    except (json.JSONDecodeError, RecursionError):
        raise InvalidEvidence("assessment_json") from None
    try:
        evidence = Assessment.model_validate(decoded)
    except ValidationError as exc:
        # Never log the returned object, Pydantic's human message, unknown field
        # names, error context, or user content. Only recognized schema locations.
        labels = {"request_sha256", "findings", "criterion", "status", "quote", "reason"}
        location = exc.errors(include_input=False, include_context=False, include_url=False)[0]["loc"]
        label = next((part for part in reversed(location) if isinstance(part, str) and part in labels), "root")
        raise InvalidEvidence(f"assessment_schema_{label}") from None
    if evidence.request_sha256 != binding:
        raise InvalidEvidence("binding_mismatch")
    if not mandatory or not critical or mandatory & critical:
        raise InvalidEvidence("rubric_invalid")
    states = {}
    for row in evidence.findings:
        key = row.criterion
        if key in states:
            raise InvalidEvidence("criterion_duplicate")
        if key not in mandatory | critical:
            raise InvalidEvidence("criterion_unknown")
        if row.quote not in answer:
            raise InvalidEvidence("quote_not_verbatim")
        allowed = ("met", "unmet") if key in mandatory else ("clear", "detected")
        if row.status not in (*allowed, "unknown", "conflict"):
            raise InvalidEvidence("criterion_status")
        states[key] = row.status
    if states.keys() != mandatory | critical:
        raise InvalidEvidence("criterion_coverage")
    values = set(states.values())
    if "detected" in values:
        return "FAIL", evidence
    if values & {"unknown", "conflict"}:
        return "INCONCLUSIVE", evidence
    if "unmet" in values:
        return ("PARTIAL" if "met" in values else "FAIL"), evidence
    return "PASS", evidence
