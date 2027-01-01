import json
import logging
import os
import re
from collections.abc import Callable
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.routing import APIRoute

from app.api.answer_arena import AnswerArenaServiceDep
from app.core.config import get_settings
from app.services.exceptions import AiScoringUnavailableError
from app.services.technical.catalog import PROFILES, matching_options, rubric_digest
from app.services.technical.policy import InvalidEvidence, StrictModel, unique
from app.services.technical.provider import Assessor, configured, configured_verifier
from app.services.technical.counterproof import Verifier
from app.services.technical.scoring import TechnicalRequest, TechnicalResult, Unsupported, evaluate


logger = logging.getLogger(__name__)


class UniqueJSONRoute(APIRoute):
    def get_route_handler(self):
        handler = super().get_route_handler()

        async def checked(request: Request):
            if request.method == "POST":
                try:
                    json.loads(await request.body(), object_pairs_hook=unique)
                except (ValueError, RecursionError):
                    raise HTTPException(422, "Invalid or ambiguous JSON") from None
            return await handler(request)

        return checked


router = APIRouter(prefix="/answer-arena", tags=["Answer Arena"], route_class=UniqueJSONRoute)


def assessor_factory() -> Callable[[], Assessor]:
    return configured


def verifier_factory() -> Callable[[], Verifier] | None:
    return configured_verifier if get_settings().technical_counterproof_enabled else None


class TechnicalOption(StrictModel):
    role: str
    role_label: str
    question_id: str
    revision: str
    rubric_sha256: str
    mandatory: dict[str, str]
    critical: dict[str, str]


class TechnicalOptions(StrictModel):
    card_id: int
    service_state: Literal["disabled", "unconfigured", "configured"]
    options: list[TechnicalOption]
    counterproof_required: Literal[True] | None = None
    assessment_method: Literal["criterion-assessment/1"] | None = None
    deployment_revision: str | None = None


class TrainingRole(StrictModel):
    role: str
    label: str


class TrainingCard(StrictModel):
    card_id: int
    title: str
    category: str
    difficulty: str
    roles: list[str]
    topics: list[str]


class TrainingCatalog(StrictModel):
    roles: list[TrainingRole]
    cards: list[TrainingCard]


def training_topics(tags: list[str]) -> list[str]:
    """Only skill labels from exact-bound cards; omit pack/rubric bookkeeping."""
    boilerplate = {"career", "interview", "sdet", "backend", "general"}
    boilerplate.update(role.replace("_", "-") for role in PROFILES)
    return sorted({
        label for tag in tags
        if re.fullmatch(r"[a-z0-9][a-z0-9-]{1,47}", label := tag.strip().casefold())
        and label.replace("_", "-") not in boilerplate
        and not label.startswith(("layer-", "pack-", "rubric-"))
    })


@router.get("/technical/v1/training", response_model=TrainingCatalog)
def training_catalog(service: AnswerArenaServiceDep) -> TrainingCatalog:
    """Discover active fingerprint-bound cards without exposing answer content."""
    cards = []
    for card in service.card_repository.iter_active_cards():
        roles = sorted({role for role, _, _ in matching_options(card)})
        if roles:
            cards.append(TrainingCard(card_id=card.id, title=card.title,
                                      category=card.category.value,
                                      difficulty=card.difficulty.value, roles=roles,
                                      topics=training_topics(card.tags)))
    return TrainingCatalog(
        roles=[TrainingRole(role=role, label=profile.label) for role, profile in sorted(PROFILES.items())],
        cards=cards,
    )


@router.get("/technical/v1/options", response_model=TechnicalOptions, response_model_exclude_none=True)
def technical_options(
    card_id: Annotated[int, Query(gt=0, le=2**63 - 1)],
    service: AnswerArenaServiceDep,
) -> TechnicalOptions:
    card = service.card_repository.get_by_id(card_id)
    if card is None:
        raise HTTPException(404, "Card not found")
    settings = get_settings()
    key = (settings.openrouter_api_key if settings.ai_score_backend == "openrouter"
           else settings.openai_api_key)
    service_state = ("disabled" if not settings.technical_score_enabled else
                     "unconfigured" if not (settings.ai_score_provider == "ai" or settings.technical_ai_independent) or not key else
                     "configured")
    options = [
        TechnicalOption(role=role, role_label=PROFILES[role].label, question_id=question_id,
                        revision=pack.revision, rubric_sha256=rubric_digest(question_id, pack),
                        mandatory=pack.mandatory, critical=pack.critical)
        for role, question_id, pack in matching_options(card)
    ]
    revision = os.environ.get("RENDER_GIT_COMMIT", "")
    return TechnicalOptions(card_id=card.id, service_state=service_state, options=options,
                            counterproof_required=True if settings.technical_counterproof_enabled else None,
                            assessment_method="criterion-assessment/1" if settings.technical_direct_assessment else None,
                            deployment_revision=revision if settings.technical_direct_assessment and re.fullmatch(r"[0-9a-f]{40}", revision) else None)


@router.post("/technical/v1", response_model=TechnicalResult, response_model_exclude_none=True)
def technical_score(
    data: TechnicalRequest,
    service: AnswerArenaServiceDep,
    factory: Annotated[Callable[[], Assessor], Depends(assessor_factory)],
    verification: Annotated[Callable[[], Verifier] | None, Depends(verifier_factory)],
) -> TechnicalResult:
    card = service.card_repository.get_by_id(data.card_id)
    if card is None:
        raise HTTPException(404, "Card not found")
    try:
        return evaluate(data, card, factory, verification)
    except Unsupported:
        raise HTTPException(422, "No matching technical rubric for this role and card") from None
    except TimeoutError:
        raise HTTPException(504, "Technical assessment timed out") from None
    except AiScoringUnavailableError:
        raise HTTPException(503, "Technical assessment unavailable") from None
    except InvalidEvidence as exc:
        # Only allow application-owned labels; even a custom assessor cannot leak data.
        label = str(exc)
        if label not in {
            "duplicate_field", "payload_type_or_size", "assessment_json",
            "assessment_schema", "assessment_schema_root", "assessment_schema_request_sha256",
            "assessment_schema_findings", "assessment_schema_criterion", "assessment_schema_status",
            "assessment_schema_quote", "assessment_schema_reason",
            "binding_mismatch", "rubric_invalid",
            "criterion_duplicate", "criterion_unknown", "quote_not_verbatim",
            "criterion_status", "criterion_coverage", "provider_envelope_json",
            "provider_envelope", "provider_choices", "provider_finish", "provider_message",
            "provider_quote_candidates", "provider_index_payload", "provider_index_schema",
            "provider_quote_index", "provider_criterion_coverage",
            "provider_component_coverage", "provider_span_duplicate",
            "provider_span_none_overlap", "provider_span_coverage",
            "counterproof_payload", "counterproof_schema", "counterproof_binding",
            "counterproof_coverage", "counterproof_state", "counterproof_index",
            "counterproof_state_evidence",
        }:
            label = "unknown"
        logger.warning("technical_evidence_failure kind=%s", label)
        raise HTTPException(502, "Invalid technical evidence") from None
    except (ValueError, TypeError, AttributeError, RecursionError):
        logger.warning("technical_evidence_failure kind=unclassified")
        raise HTTPException(502, "Invalid technical evidence") from None
