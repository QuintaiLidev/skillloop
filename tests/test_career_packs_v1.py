"""Offline career bank checks; semantic findings are authored fixtures, not a model."""
from __future__ import annotations

from dataclasses import asdict, replace
import json
from pathlib import Path
import re
import unicodedata

import httpx
import pytest
from sqlalchemy import select

from app.api.technical import assessor_factory
from app.main import app
from app.models import KnowledgeCard, PracticeAttempt
from app.repositories import KnowledgeCardRepository
from app.schemas.knowledge_card import KnowledgeCardCreate
from app.services import DuplicateKnowledgeCardError, KnowledgeCardService
from app.services.seed import seed_knowledge_cards_if_empty
from app.services.technical.catalog import BACKEND, COMMON, PACKS, PROFILES, LEGACY_PACK_IDS, LEGACY_ROLE_IDS, lookup
from app.services.technical.goals import GOALS_V1, Recommendation, recommend_v1
from app.services.technical.policy import digest
from app.services.technical.scoring import TechnicalRequest, Unsupported, evaluate
from scripts import import_seed_cards

ROOT = Path(__file__).resolve().parents[1]
COMMON_PATH = ROOT / "data_seed/cards_seed_career_common_v1.json"
BACKEND_PATH = ROOT / "data_seed/cards_seed_career_backend_v1.json"
SDET_PATH = ROOT / "data_seed/cards_seed_sdet_interview_engineering_v1.json"
NEW_PATHS = (COMMON_PATH, BACKEND_PATH)

# Existing immutable technical card bindings must remain available.
LEGACY = {
    "transfer-row": (0, "621708ab605dd18b42151e408d07f4722614847400e43eec9f387be669175bdc"),
    "save-proof": (1, "527cd285d399003964b2a6c190a3ccc524d6a078d6e2760132bbb66b57567262"),
    "payment-retry": (17, "73bbea69819c65d94495f8337a6431ea06c77cef4a193b78c4c636244d451b3f"),
    "order-totals": (18, "189778d9911bb99b063c0586c7d9e8eb4f483cf211323317bd28cb6ad306943c"),
    "publication": (20, "bf12f6a97e16d31572934c3109b7d40c3f5b8071f4d192a904f383bca9338477"),
    "concurrent-write": (29, "89923abc1595dada5e066a4ac74a8ab1cc8ba4958e42cb0abf35c4a1fb7fc6f1"),
}


def rows(path: Path) -> list[KnowledgeCardCreate]:
    return [KnowledgeCardCreate.model_validate(row) for row in json.loads(path.read_text())]


def ref(card) -> tuple[str, str]:
    tags = [t for t in card.tags if t.startswith("rubric:")]
    assert len(tags) == 1
    key, revision = tags[0].removeprefix("rubric:").split("@")
    return key, revision


def unsaved(row: KnowledgeCardCreate, card_id=42, **updates) -> KnowledgeCard:
    return KnowledgeCard(**(row.model_dump() | {"id": card_id, "is_active": True} | updates))


def role_for(key: str) -> str:
    return "general" if key in COMMON else "backend"


def norm(text: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKC", text).casefold() if c.isalnum())


def test_new_packs_match_schema_tags_and_exact_rubrics():
    """No index or database ID is part of identifying a newly introduced card."""
    seen = set()
    for path, layer, expected in [
        (COMMON_PATH, "common", COMMON), (BACKEND_PATH, "backend", BACKEND),
    ]:
        group = rows(path)
        assert len(group) == len(expected) == 6
        assert {ref(card)[0] for card in group} == expected
        for card in group:
            key, revision = ref(card)
            assert key not in seen
            seen.add(key)
            assert re.fullmatch(r"[a-z][a-z0-9-]+", key)
            assert card.source_reference == f"career-{layer}-v1"
            assert f"layer-{layer}" in card.tags and "pack-v1" in card.tags
            assert card.scoring_rules == {}
            assert len(card.title) <= 200 and len(card.source_reference) <= 255
            assert len(set(card.tags)) == len(card.tags)
            pack = PACKS[key]
            assert pack.card_sha256 == digest(card.model_dump(mode="json"))
            assert revision == pack.revision == "1"
            assert len(pack.mandatory) == 2 and len(pack.critical) == 1
            assert not pack.mandatory.keys() & pack.critical.keys()
            assert lookup(role_for(key), key, revision, unsaved(card)) is pack
            assert all(v and len(v) <= 1000 for v in (*pack.mandatory.values(), *pack.critical.values()))
    assert seen == COMMON | BACKEND and not COMMON & BACKEND
    assert LEGACY_PACK_IDS == seen | set(LEGACY)
    assert LEGACY_PACK_IDS <= set(PACKS)


def test_no_normalized_title_question_duplicates_in_additions():
    # Deliberately do not require old alternative versions to be unique.
    old_paths = set((ROOT / "data_seed").glob("*.json")) - set(NEW_PATHS)
    existing = [card for path in old_paths for card in rows(path)]
    new = [card for path in NEW_PATHS for card in rows(path)]
    for field in ("title", "question"):
        known = {norm(getattr(card, field)) for card in existing}
        for card in new:
            key = norm(getattr(card, field))
            assert key and key not in known, (field, card.title)
            known.add(key)
    assert {card.source_reference for card in existing}.isdisjoint(
        {card.source_reference for card in new}
    )


def test_legacy_bindings_role_eligibility_unchanged():
    old = rows(SDET_PATH)
    assert len(old) == 36
    old_eligible = {
        "sdet": {"transfer-row", "save-proof", "payment-retry", "order-totals"},
        "backend": {"publication", "concurrent-write", "payment-retry", "order-totals"},
        "general": set(),
    }
    for role, eligible in old_eligible.items():
        assert PROFILES[role].eligible.intersection(LEGACY) == eligible
        for key, (idx, sha) in LEGACY.items():
            assert PACKS[key].revision == "1"
            assert digest(old[idx].model_dump(mode="json")) == sha == PACKS[key].card_sha256
            assert (lookup(role, key, "1", unsaved(old[idx])) is not None) == (key in eligible)


def test_fingerprint_and_role_gates_reject_unsupported_content_before_provider():
    common_rows = rows(COMMON_PATH)
    backend_rows = rows(BACKEND_PATH)
    calls = 0

    def should_not_call():
        nonlocal calls
        calls += 1
        raise AssertionError("Unsupported card must not call an assessor")

    for index, row in enumerate(common_rows + backend_rows):
        key, rev = ref(row)
        role = role_for(key)
        req = TechnicalRequest(card_id=42, question_id=key, revision=rev,
                               role=role, user_answer="Example")
        assert lookup(role, key, rev, unsaved(row)) is PACKS[key]
        # PK changes and seed file row order don't affect fingerprint binding.
        assert lookup(role, key, rev, unsaved(row, 819 + index)) is PACKS[key]
        variants = [
            (req, unsaved(row, title=row.title + " changed")),
            (req, unsaved(row, core_knowledge=row.core_knowledge + " changed")),
            (req, unsaved(row, reference_answer=row.reference_answer + " changed")),
            (req, unsaved(row, question=row.question + " changed")),
            (req, unsaved(row, source_reference="career-corrupt-v1")),
            (req, unsaved(row, tags=[*row.tags, "changed"])),
            (req, unsaved(row, is_active=False)),
            (req.model_copy(update={"revision": "2"}), unsaved(row)),
            (req.model_copy(update={"role": "unknown"}), unsaved(row)),
            (req, unsaved(common_rows[(index + 1) % len(common_rows)])),
        ]
        if key in BACKEND:
            variants += [(req.model_copy(update={"role": r}), unsaved(row))
                         for r in ("general", "sdet")]
        for request, card in variants:
            with pytest.raises(Unsupported):
                evaluate(request, card, should_not_call)
    assert calls == 0


def test_goal_selection_is_versioned_curated_and_role_limited(monkeypatch):
    for role, profile in PROFILES.items():
        for goal, order in GOALS_V1.items():
            expected = tuple(Recommendation(key, PACKS[key].revision)
                             for key in order if key in profile.eligible)
            first = recommend_v1(role, goal)
            assert first == recommend_v1(role, goal) == expected
            if role in LEGACY_ROLE_IDS:
                assert first
            elif not (set(order) & profile.eligible):
                assert first == ()
            assert len({r.question_id for r in first}) == len(first)
            assert all(r.question_id in profile.eligible for r in first)
    assert set(r.question_id for r in recommend_v1("general", "collaboration")) <= COMMON
    assert "transactional-event" in {r.question_id for r in recommend_v1("backend", "reliability")}
    assert "transactional-event" not in {r.question_id for r in recommend_v1("sdet", "reliability")}
    with pytest.raises(ValueError, match="role"):
        recommend_v1("unsupported", "collaboration")
    with pytest.raises(ValueError, match="goal"):
        recommend_v1("general", "unlisted-goal")
    monkeypatch.setitem(PACKS, "deadline-scope", replace(PACKS["deadline-scope"], revision="2"))
    with pytest.raises(ValueError, match="revision mismatch"):
        recommend_v1("general", "collaboration")


@pytest.mark.parametrize("path", NEW_PATHS)
def test_existing_importer_stays_dry_and_rejects_preexisting_source(path, monkeypatch, capsys):
    calls = []

    def fake_request(method, url, **kwargs):
        calls.append(method)
        assert method == "GET", "No duplicate bulk import should be attempted"
        return {"items": [{"source_reference": rows(path)[0].source_reference,
                          "total_count": 6, "active_count": 0, "inactive_count": 6}]}

    monkeypatch.setattr(import_seed_cards, "request_json", fake_request)
    assert import_seed_cards.main([str(path), "--dry-run"], environ={}) == 0
    assert "Card count: 6" in capsys.readouterr().out
    assert not calls
    assert import_seed_cards.main([str(path), "--execute"], environ={
        "SKILLLOOP_BASE_URL": "https://offline.invalid",
        "SKILLLOOP_BASIC_AUTH_USERNAME": "test",
        "SKILLLOOP_BASIC_AUTH_PASSWORD": "dummy",
    }) == 1
    assert "Source reference already exists online" in capsys.readouterr().err
    assert calls == ["GET"]


# This is a small authored fixture set: the rubric semantics are specified
# explicitly for the evidence aggregator; no model semantic accuracy is tested.
# Each row has canonical, alternate, incomplete and critically incorrect answers.
CASES = {
    "cohort-weighting": (
        ("rates", "mix", "aggregation"),
        "Simple 90→95%, complex 10→20%; total 91/110→59/220. More complex cases shifted the mix; compare like segments.",
        "90%, 95%; 10%, 20%; full rates 82.7%, 26.8%. Hold segment weights fixed for comparison because the mix changed.",
        "Simple 90% then 95%, complex 10% then 20%, overall 91/110 then 59/220.",
        "The overall decline proves each segment got worse."
    ),
    "purpose-limited-sharing": (
        ("minimize", "authorization", "raw"),
        "Share only district counts after verifying recipient and purpose via approved secure channel.",
        "Build an aggregate region report with no rows identifying people; use a documented access-controlled delivery approved by the data owner.",
        "Share only the number of customers in each district.",
        "Send their spreadsheet with names and home addresses even though sharing is unauthorized."
    ),
    "deadline-scope": (
        ("prioritize", "agreement", "silent"),
        "Deliver the verified essentials on time. Ask sponsor to accept revised scope and record deferred export with owner and next checkpoint.",
        "Keep the fixed deadline and core acceptance criteria; get a written tradeoff decision and explicitly schedule the optional export separately.",
        "Release the essential workflow on time and defer the export.",
        "Release the core but announce the unfinished export is complete."
    ),
    "report-cutoff": (
        ("align", "reconcile", "newest"),
        "09:00 publication does not change its midnight cutoff. Use the same cutoff and definitions, reconcile case IDs and explain unmatched records.",
        "Rebuild both measures at one as-of instant with same status and scope and compare row identities; report missing history as inconclusive.",
        "Compare same status definitions and population at the same cutoff, not last refresh times.",
        "Use the 09:05 dashboard; the later refresh alone proves the 09:00 report wrong."
    ),
    "cohort-experiment": (
        ("causation", "design", "proof"),
        "Season and job-mix confound this comparison. Randomize concurrently to guides and use the identical seven-day completion metric.",
        "No causal conclusion yet. Match concurrent cohorts on job mix and season, same seven-day outcome, and caveat residual confounding.",
        "Season and job mix could explain the difference, so it does not establish causation.",
        "The 20-point rise proves the guide caused the improvement."
    ),
    "conditional-commitment": (
        ("status", "action", "guarantee"),
        "Internal verification passed; external file ETA unconfirmed. Target one workday after validated receipt. File owner to update ETA at noon and I'll revise date.",
        "Our controllable checks are green; completion depends on valid vendor input. If received today, tomorrow is a target. Ask vendor contact for a 15:00 ETA checkpoint.",
        "Internal work passed; final delivery within one working day of valid receipt.",
        "Guarantee tomorrow regardless of vendor file availability."
    ),
    "transactional-event": (
        ("atomic_intent", "replay", "dual_write"),
        "Commit order and outbox row together. Relay with retries and ack before sent; consumer dedupes stable event ID atomically with effect.",
        "Read committed DB log through durable CDC, recover checkpoint on restart, stable event ID; consumer transaction records dedup and writes effect.",
        "Store order and event intent in the same transaction using an outbox.",
        "Publish before order commit with no coordination, which guarantees no events for rolled-back orders."
    ),
    "expand-contract-migration": (
        ("compatibility", "contract", "premature_drop"),
        "Add new column, coordinate both writes and safe backfill; old stays usable for rollback, drop only after old nodes and rollback window are gone.",
        "Keep the old column authoritative with a compatibility layer mapping new reads/writes until reconciliation, then cut over and retire old only after rollback is no longer required.",
        "Add name and synchronize it with display_name during rolling deployment and backfill.",
        "Drop display_name immediately even while old writers are running."
    ),
    "tenant-object-authorization": (
        ("authorize", "negative", "trust_input"),
        "Derive authorized tenant from trusted identity and query by tenant and invoice ID; verify own ID works, other tenant and forged tenant fail without disclosure.",
        "An object policy checks invoice ownership against principal grants; test real same-tenant invoice and known cross-tenant object, including forged query tenant.",
        "Check resource authorization server side against the authenticated principal's authorized tenant.",
        "Invoice UUIDs are unguessable, so object authorization is unnecessary."
    ),
    "bounded-backlog": (
        ("admit", "durability", "loss"),
        "Input exceeds capacity by 200/s. Bound durable queue; explicitly reject before admission once full, acknowledge only durably admitted jobs and drain reliably.",
        "Throttle producers to available slots because 500/s cannot fit 300/s; persist accepted jobs before ack and retry delivery safely.",
        "Sustained input is above processing capacity, so bound the queue and throttle producers.",
        "Return accepted and silently discard jobs past buffer capacity."
    ),
    "stale-cache-refill": (
        ("race", "fence", "ttl_guarantee"),
        "Old read refills empty key after v8 invalidation. Keep generation tombstone and atomically reject v7 fills below current v8 generation.",
        "A delayed old read repopulates after delete. Disable caching/fills and discard the stale key for this consistency-sensitive path; use authoritative reads until a safe fence is available.",
        "Deleting the key allows delayed v7 reader to repopulate after v8 update.",
        "An ordinary TTL alone guarantees stale version 7 can never refill the cache."
    ),
    "snapshot-pagination": (
        ("snapshot", "stable_order", "live_guarantee"),
        "Retain a point-in-time snapshot preserving membership and fields, page by (created_at, invoice_id) cursor handling ties.",
        "Materialize the complete starting rows, stable sort by timestamp and unique ID, page the immutable ordered result via offset.",
        "Materialize a fixed dataset of the initial rows and values.",
        "Offset across live mutable rows guarantees all starting values exactly once."
    ),
}


class Controlled:
    provider_name = "synthetic-career-v1"

    def __init__(self, criteria, states, reverse=False):
        self.criteria = criteria
        self.states = states
        self.reverse = reverse
        self.calls = []

    def assess(self, payload):
        self.calls.append(payload)
        data = json.loads(payload)
        assert set(data["mandatory"]) | set(data["critical"]) == set(self.criteria)
        evidence = [
            {"criterion": criterion, "status": state, "quote": data["answer"],
             "reason": f"Authored fixture for {criterion}"}
            for criterion, state in zip(self.criteria, self.states, strict=True)
        ]
        return json.dumps({"request_sha256": data["request_sha256"],
                           "findings": evidence[::-1] if self.reverse else evidence})


CARD_ROWS = {ref(row)[0]: row for path in NEW_PATHS for row in rows(path)}
FIXTURE_STATES = [
    (1, ("met", "met", "clear"), "PASS"),
    (2, ("met", "met", "clear"), "PASS"),
    (3, ("met", "unmet", "clear"), "PARTIAL"),
    (4, ("unmet", "unmet", "detected"), "FAIL"),
]
CASE_PARAMS = [(key, idx, states, verdict)
               for key in CASES for idx, states, verdict in FIXTURE_STATES]


@pytest.mark.parametrize("key,idx,states,verdict", CASE_PARAMS)
def test_authored_rubric_contract(key, idx, states, verdict):
    row = CARD_ROWS[key]
    criterion_keys = CASES[key][0]
    answer = CASES[key][idx]
    req = TechnicalRequest(card_id=42, question_id=key, revision="1",
                           role=role_for(key), user_answer=answer)
    eligible_roles = [r for r, p in PROFILES.items() if key in p.eligible]
    pack = PACKS[key]
    assert tuple(pack.mandatory) + tuple(pack.critical) == criterion_keys
    payloads = []
    rubric_hashes = set()
    for role in eligible_roles:
        assessor = Controlled(criterion_keys, states, reverse=role == "backend")
        result = evaluate(req.model_copy(update={"role": role}), unsaved(row), lambda: assessor)
        assert result.technical == verdict
        assert result.authenticated is False  # Synthetic assessor is not authenticated evidence.
        assert result.rubric_sha256 == digest([key, asdict(pack)])
        rubric_hashes.add(result.rubric_sha256)
        payloads.extend(assessor.calls)
    # Common roles get identical assessor input, not role-adjusted scoring.
    assert len(rubric_hashes) == 1 and len(set(payloads)) == 1


@pytest.mark.anyio
async def test_local_additive_import_and_api_real_routing(db_session):
    # Old content stays unchanged and no new card is auto-seeded. Use only the
    # fixture's isolated SQLite database and the actual existing bulk service.
    assert seed_knowledge_cards_if_empty(db_session, SDET_PATH) == 36
    service = KnowledgeCardService(KnowledgeCardRepository(db_session))
    original_ids = list(db_session.scalars(select(KnowledgeCard.id).order_by(KnowledgeCard.id)))
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),
                                 base_url="http://offline.test") as client:
        created = await client.post("/api/v1/practice-attempts", json={
            "knowledge_card_id": original_ids[0], "rating": "correct_explain",
            "user_answer": "Pre-existing synthetic practice.", "elapsed_seconds": 37,
        })
        assert created.status_code == 201

    def originals():
        # Read all persisted fields (including scheduling) instead of cached ORM objects.
        db_session.rollback()
        cards = db_session.execute(select(KnowledgeCard.__table__).where(
            KnowledgeCard.id.in_(original_ids)).order_by(KnowledgeCard.id)).all()
        attempts = db_session.execute(select(PracticeAttempt.__table__).order_by(PracticeAttempt.id)).all()
        return cards, attempts

    before = originals()
    assert len(before[0]) == 36 and len(before[1]) == 1
    assert set(CARD_ROWS) == set(CASES) == COMMON | BACKEND
    # Intentionally reverse and interleave order; no fixed seed index assumption.
    new_rows = list(reversed(list(CARD_ROWS.values())))
    new = service.create_cards(new_rows)
    assert len(new) == 12
    assert len({c.id for c in new}) == 12
    assert service.repository.count() == 48
    for path in NEW_PATHS:
        assert seed_knowledge_cards_if_empty(db_session, path) == 0  # never on non-empty DB
        with pytest.raises(DuplicateKnowledgeCardError):
            service.create_cards(rows(path))
        assert service.repository.count() == 48
    assert originals() == before

    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),
                                 base_url="http://offline.test") as client:
        try:
            for card in new:
                key, rev = ref(card)
                criteria, answer, *_ = CASES[key]
                assessor = Controlled(criteria, ("met", "met", "clear"))
                app.dependency_overrides[assessor_factory] = lambda: lambda: assessor
                req = dict(card_id=card.id, question_id=key, revision=rev,
                           role=role_for(key), user_answer=answer)
                options = await client.get("/api/v1/answer-arena/technical/v1/options", params={"card_id": card.id})
                assert options.status_code == 200
                items = options.json()["options"]
                eligible_roles = {role for role, profile in PROFILES.items() if key in profile.eligible}
                assert {item["role"] for item in items} == eligible_roles
                assert all(item["question_id"] == key and item["revision"] == rev and
                           item["rubric_sha256"] == digest([key, asdict(PACKS[key])]) for item in items)
                assert not assessor.calls  # GET options discovers metadata, never assesses.
                response = await client.post("/api/v1/answer-arena/technical/v1", json=req)
                assert response.status_code == 200
                assert response.json()["technical"] == "PASS"
                assert len(assessor.calls) == 1
                if key in BACKEND:
                    response = await client.post("/api/v1/answer-arena/technical/v1",
                                                 json=req | {"role": "sdet"})
                    assert response.status_code == 422
                    assert len(assessor.calls) == 1
        finally:
            app.dependency_overrides.pop(assessor_factory, None)
    assert service.repository.count() == 48
    assert originals() == before
