from collections.abc import Callable
from dataclasses import asdict
import json
from typing import Literal

from pydantic import Field, field_validator

from app.models import KnowledgeCard
from .catalog import lookup
from .policy import Assessment, StrictModel, Verdict, adjudicate, digest
from .provider import Assessor


class TechnicalRequest(StrictModel):
    card_id: int = Field(gt=0, le=2**63 - 1)
    question_id: str = Field(min_length=1, max_length=80)
    revision: str = Field(min_length=1, max_length=20)
    role: str = Field(min_length=1, max_length=80)
    user_answer: str = Field(min_length=1, max_length=8000)

    @field_validator("user_answer")
    @classmethod
    def nonblank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Blank answer")
        return value


class TechnicalResult(StrictModel):
    technical: Verdict
    policy: Literal["0.2"] = "0.2"
    question_id: str
    revision: str
    role: str
    provider: str
    authenticated: Literal[False] = False
    rubric_sha256: str
    evidence_sha256: str
    evidence: Assessment


class Unsupported(ValueError):
    pass


def evaluate(data: TechnicalRequest, card: KnowledgeCard,
             factory: Callable[[], Assessor]) -> TechnicalResult:
    pack = lookup(data.role, data.question_id, data.revision, card)
    if not pack:
        raise Unsupported
    rubric = asdict(pack)
    rubric_hash = digest([data.question_id, rubric])
    binding = digest([data.card_id, rubric_hash, data.user_answer])
    payload = json.dumps({
        "request_sha256": binding,
        "question": card.question,
        "mandatory": pack.mandatory,
        "critical": pack.critical,
        "answer": data.user_answer,
    }, ensure_ascii=False)
    assessor = factory()
    verdict, evidence = adjudicate(
        assessor.assess(payload), binding, data.user_answer,
        set(pack.mandatory), set(pack.critical),
    )
    return TechnicalResult(
        technical=verdict, question_id=data.question_id, revision=data.revision,
        role=data.role, provider=assessor.provider_name, rubric_sha256=rubric_hash,
        evidence_sha256=digest([assessor.provider_name, evidence.model_dump()]),
        evidence=evidence,
    )
