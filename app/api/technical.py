import json
from collections.abc import Callable
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.routing import APIRoute

from app.api.answer_arena import AnswerArenaServiceDep
from app.services.exceptions import AiScoringUnavailableError
from app.services.technical.policy import unique
from app.services.technical.provider import Assessor, configured
from app.services.technical.scoring import TechnicalRequest, TechnicalResult, Unsupported, evaluate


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
    except (ValueError, TypeError, AttributeError, RecursionError):
        raise HTTPException(502, "Invalid technical evidence") from None
