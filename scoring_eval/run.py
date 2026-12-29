"""Run from repository root with python -m scoring_eval.run."""
import argparse
import asyncio
import hashlib
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from fastapi import FastAPI
import httpx
from pydantic import BaseModel, ConfigDict, Field

from app.api.answer_arena import router
from app.api.deps import get_answer_arena_service
from app.core.config import Settings
from app.models import KnowledgeCard
from app.models.enums import KnowledgeCategory
from app.schemas.answer_arena import ANSWER_SCORE_DIMENSIONS, AnswerScoreRequest, AnswerScoreResponse
from app.services.answer_arena import AnswerArenaService

DATA = Path(__file__).with_name("cases.json")
VERSION = "32629d1440e74da2d7651d704e7b1452ab058b800045e2413d06f0c03557a82e"
RANK = {"wrong": 0, "off": 0, "partial": 1, "strong": 2}


def unique(items):
    obj = dict(items)
    if len(items) != len(obj):
        raise ValueError("duplicate JSON key")
    return obj


def dataset():
    raw = DATA.read_bytes().replace(b"\r\n", b"\n")
    if hashlib.sha256(raw).hexdigest() != VERSION:
        raise ValueError("unexpected benchmark version")
    inputs, labels = {}, {}
    for number, group in enumerate(json.loads(raw, object_pairs_hook=unique), 1):
        card = dict(id=number, title=group["title"], category=group["category"],
                    question=group["question"], core_knowledge=group["rubric"],
                    reference_answer=group["rubric"], tags=[])
        for suffix, label, answer, reason in group["cases"]:
            key = f"{number}{suffix}"
            request = AnswerScoreRequest(card_id=number, user_answer=answer)
            inputs[key] = dict(card=card, user_answer=request.user_answer)
            labels[key] = (label, reason)
    return inputs, labels


async def rule_outputs(inputs):
    cards = {}
    for item in inputs.values():
        card = KnowledgeCard(**item["card"])
        card.category = KnowledgeCategory(card.category)
        cards[card.id] = card

    class LocalCards:
        def get_by_id(self, card_id):
            return cards.get(card_id)

    settings = Settings(testing=True, auto_seed_on_startup=False)
    service = AnswerArenaService(LocalCards(), settings=settings)
    app = FastAPI()
    app.include_router(router, prefix=settings.api_v1_prefix)
    app.dependency_overrides[get_answer_arena_service] = lambda: service
    rows = []
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        for key, item in inputs.items():
            response = await client.post("/api/v1/answer-arena/score", json={
                "card_id": item["card"]["id"], "user_answer": item["user_answer"], "mode": "rule"
            })
            response.raise_for_status()
            rows.append(dict(id=key, input=item, response=response.json()))
    return rows


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class Response(AnswerScoreResponse):
    model_config = ConfigDict(extra="forbid", strict=True)


class Row(StrictModel):
    id: str
    input: dict
    response: Response


class Capture(StrictModel):
    dataset_sha256: str
    capture_id: str = Field(pattern=r"\S")
    model: str = Field(pattern=r"\S")
    provider: str
    mode: str
    rows: list[Row]


def checked_scores(payload, inputs, *, external):
    capture = Capture.model_validate(payload)
    if capture.dataset_sha256 != VERSION:
        raise ValueError("dataset mismatch")
    if external:
        if capture.provider not in ("openai", "openrouter") or capture.mode not in ("ai_quick", "ai_deep"):
            raise ValueError("expected a supported AI provider and explicit depth")
    elif (capture.provider, capture.mode) != ("rule", "rule"):
        raise ValueError("expected rule output")
    scores = {}
    for row in capture.rows:
        if row.id in scores or row.id not in inputs:
            raise ValueError(f"duplicate or unknown case {row.id}")
        if json.dumps(row.input, sort_keys=True) != json.dumps(inputs[row.id], sort_keys=True):
            raise ValueError(f"input mismatch for {row.id}")
        response = row.response
        dim = response.dimension_scores
        if (response.provider != capture.provider or set(dim) != set(ANSWER_SCORE_DIMENSIONS)
                or any(not 0 <= value <= 10 for value in dim.values())):
            raise ValueError(f"invalid provider or dimensions for {row.id}")
        if not external and response.total_score != round(sum(dim.values()) / 70 * 100):
            raise ValueError(f"inconsistent rule total for {row.id}")
        scores[row.id] = response.total_score
    if scores.keys() != inputs.keys():
        raise ValueError("incomplete coverage")
    return scores


def evaluate(scores, labels):
    if not labels or labels.keys() != scores.keys():
        raise ValueError("incomplete labels or scores")
    cases, inversions = {}, []
    pairs = matches = 0
    high, low = [], []
    for key, (label, reason) in labels.items():
        rank = RANK[label]
        value = scores[key]
        band = 2 if value >= 70 else 1 if value >= 50 else 0
        matches += rank == band
        cases[key] = dict(label=label, reason=reason, score=value,
                          observed=["weak", "partial", "strong"][band], match=rank == band)
        if rank == 0 and band == 2:
            high.append(key)
        if rank == 2 and band == 0:
            low.append(key)
        for other, (other_label, _) in labels.items():
            if key[:-1] == other[:-1] and rank > RANK[other_label]:
                pairs += 1
                if value <= scores[other]:
                    inversions.append([key, other])
    ordered = pairs - len(inversions)
    passed = (pairs > 0 and ordered >= .8 * pairs and matches >= .8 * len(labels)
              and not high and not low)
    return dict(quality="PASS" if passed else "FAIL", agreement=[matches, len(labels)],
                ordered=[ordered, pairs], false_high=high, false_low=low,
                failed_pairs=inversions, cases=cases)


def main(argv=None):
    parser = argparse.ArgumentParser()
    options = parser.add_mutually_exclusive_group()
    options.add_argument("--capture", type=Path)
    options.add_argument("--inputs", action="store_true")
    args = parser.parse_args(argv)
    run_id = str(uuid4())
    try:
        inputs, labels = dataset()
        if args.inputs:
            print(json.dumps(dict(dataset_sha256=VERSION, inputs=inputs), ensure_ascii=False, indent=2))
            return 0
        if args.capture:
            payload = json.loads(args.capture.read_text(encoding="utf8"), object_pairs_hook=unique)
        else:
            payload = dict(dataset_sha256=VERSION, capture_id=run_id, model="rule",
                           provider="rule", mode="rule", rows=asyncio.run(rule_outputs(inputs)))
        scores = checked_scores(payload, inputs, external=bool(args.capture))
        report = evaluate(scores, labels)
    except (ValueError, OSError, RuntimeError, httpx.HTTPError) as exc:
        print(f"INVALID {run_id}: {exc}", file=sys.stderr)
        return 2
    metadata = {k: v for k, v in payload.items() if k != "rows"}
    report.update(metadata, run_id=run_id, evaluated_at=datetime.now(timezone.utc).isoformat(),
                  source="external-unverified" if args.capture else "local-rule",
                  live_llm_run=False)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report["quality"] == "PASS" else 1


if __name__ == "__main__":
    sys.exit(main())
