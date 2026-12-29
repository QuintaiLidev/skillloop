import json
import logging
from collections.abc import Callable
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.routing import APIRoute

from app.api.answer_arena import AnswerArenaServiceDep
from app.services.exceptions import AiScoringUnavailableError
from app.services.technical.policy import InvalidEvidence, unique
from app.services.technical.provider import Assessor, configured
from app.services.technical.scoring import TechnicalRequest, TechnicalResult, Unsupported, evaluate


logger = logging.getLogger(__name__)


class UniqueJSONRoute(APIRoute):
    def get_route_handler(self):
        handler = super().get_route_handler()

        async def checked(request: Request):
            try:
                json.loads(await request.body(), object_pairs_hook=unique)
            except (ValueError, RecursionError):
                raise HTTPException(422, "Invalid or ambiguous JSON") from None
            return await handler(request)

        return checked


router = APIRouter(prefix="/answer-arena", tags=["Answer Arena"], route_class=UniqueJSONRoute)


def assessor_factory() -> Callable[[], Assessor]:
    return configured


@router.post("/technical/v1", response_model=TechnicalResult)
def technical_score(
    data: TechnicalRequest,
    service: AnswerArenaServiceDep,
    factory: Annotated[Callable[[], Assessor], Depends(assessor_factory)],
) -> TechnicalResult:
    card = service.card_repository.get_by_id(data.card_id)
    if card is None:
        raise HTTPException(404, "Card not found")
    try:
        return evaluate(data, card, factory)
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
        }:
            label = "unknown"
        logger.warning("technical_evidence_failure kind=%s", label)
        raise HTTPException(502, "Invalid technical evidence") from None
    except (ValueError, TypeError, AttributeError, RecursionError):
        logger.warning("technical_evidence_failure kind=unclassified")
        raise HTTPException(502, "Invalid technical evidence") from None
