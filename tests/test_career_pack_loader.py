"""Reviewed, data-only catalog extension controls. No model or live database."""
from copy import deepcopy
import json
from pathlib import Path

import pytest

from app.models import KnowledgeCard
from app.schemas.knowledge_card import KnowledgeCardCreate
from app.services.technical import catalog, dual_evidence
from app.services.technical.policy import digest, InvalidEvidence
from app.services.technical.scoring import TechnicalRequest, evaluate


def test_unchanged_legacy_contract_fingerprints_and_roles():
    # Baseline captured before extension: all 18 rubric digests and 3 role plans.
    assert len(catalog.LEGACY_PACK_IDS) == 18
    assert digest({k: catalog.rubric_digest(k, catalog.PACKS[k])
                   for k in catalog.LEGACY_PACK_IDS}) == (
        "93134e4dd7a77c0a599be1036adaa962fe1fea0b6ceb1245d00c194980e6901a"
    )
    assert digest({k: [catalog.PROFILES[k].label, sorted(
        catalog.PROFILES[k].eligible & catalog.LEGACY_PACK_IDS)]
        for k in catalog.LEGACY_ROLE_IDS}) == (
        "acf0a14829ba1bb08df55185d245a6abcbf82a7d1c41271112f46728cd9d7bdb"
    )


@pytest.fixture
def files(tmp_path):
    seed = tmp_path / "seed"
    pack = seed / "technical_packs"
    pack.mkdir(parents=True)
    row = dict(title="Fictional rollout decision", category="real_business_case",
               difficulty="medium", question_type="knowledge",
               core_knowledge="Decision gate", question="What is the shipping gate?",
               reference_answer="Verify the gate.", source_reference="test-fixture")
    fingerprint = digest(KnowledgeCardCreate.model_validate(row).model_dump(mode="json"))
    path = seed / "cards_seed_test.json"
    path.write_text(json.dumps([row]))
    data = {"schema_version": 1, "roles": {"new_role": "Example occupation"},
            "questions": [{"question_id": "fictional-rollout", "card_sha256": fingerprint,
                           "revision": "1", "roles": ["new_role"],
                           "mandatory": {"verify": "Verify the synthetic gate."},
                           "critical": {"unsafe": "Ship with a known failed gate."}}]}
    return seed, pack, path, row, data


def load(files):
    seed, pack, _, _, _ = files
    return catalog.load_extensions(pack, seed, catalog.PACKS, catalog.PROFILES)


def test_valid_role_and_rubric_only_from_manifest(files, monkeypatch):
    _, directory, _, row, data = files
    (directory / "valid.json").write_text(json.dumps(data))
    packs, profiles = load(files)
    key = "fictional-rollout"
    assert key not in catalog.PACKS and "new_role" not in catalog.PROFILES
    assert all(packs[k] is v for k, v in catalog.PACKS.items())
    assert all(profiles[k] == v for k, v in catalog.PROFILES.items())
    monkeypatch.setitem(catalog.PACKS, key, packs[key])
    monkeypatch.setitem(catalog.PROFILES, "new_role", profiles["new_role"])
    card = KnowledgeCard(**(KnowledgeCardCreate.model_validate(row).model_dump()
                            | {"id": 99, "is_active": True}))
    assert catalog.matching_options(card) == [("new_role", key, packs[key])]
    assert catalog.lookup("sdet", key, "1", card) is None
    assert catalog.lookup("new_role", key, "2", card) is None
    card.question += " changed"
    assert catalog.matching_options(card) == []
    card.question = row["question"]
    card.is_active = False
    assert catalog.matching_options(card) == []
    card.is_active = True

    monkeypatch.setattr(dual_evidence, "EXTENSION_DESCRIPTIONS", frozenset(
        ("Verify the synthetic gate.", "Ship with a known failed gate.")))
    plan = dual_evidence.build_plan(packs[key].mandatory, packs[key].critical)
    assert plan["verify"].components == {"whole": "Verify the synthetic gate."}
    with pytest.raises(InvalidEvidence):
        dual_evidence.build_plan({"verify": "unreviewed"}, packs[key].critical)

    class ControlledAssessor:
        provider_name = "authored-fixture-not-model"
        def assess(self, payload):
            binding = json.loads(payload)["request_sha256"]
            return json.dumps({"request_sha256": binding, "findings": [
                {"criterion": "verify", "status": "met", "quote": "Verify the gate.",
                 "reason": "authored control"},
                {"criterion": "unsafe", "status": "clear", "quote": "Verify the gate.",
                 "reason": "authored control"},
            ]})
    response = evaluate(TechnicalRequest(card_id=99, question_id=key, revision="1",
                                         role="new_role", user_answer="Verify the gate."),
                        card, ControlledAssessor)
    assert response.technical == "PASS"


@pytest.mark.parametrize("mutate", [
    lambda d: d.update(schema_version=True),
    lambda d: d.update(schema_version=2),
    lambda d: d.update(other=1),
    lambda d: d.update(roles={"sdet":"Changed"}),
    lambda d: d.update(roles={"../bad":"Bad"}),
    lambda d: d.update(roles={"new_role":" "}),
    lambda d: d["questions"][0].update(question_id="payment-retry"),
    lambda d: d["questions"][0].update(question_id="../bad"),
    lambda d: d["questions"][0].update(card_sha256="0"*64),
    lambda d: d["questions"][0].update(revision="0"),
    lambda d: d["questions"][0].update(roles=["unknown"]),
    lambda d: d["questions"][0].update(roles=["new_role","new_role"]),
    lambda d: d["questions"][0].update(roles=[]),
    lambda d: d["questions"][0].update(mandatory={}),
    lambda d: d["questions"][0].update(critical={"verify":"Conflicting ID"}),
    lambda d: d["questions"][0].update(critical={"bad":"\n"}),
    lambda d: d["questions"][0].update(unexpected="file path"),
    lambda d: d["questions"].append(deepcopy(d["questions"][0])),
    lambda d: d["roles"].update(orphan="No questions"),
])
def test_invalid_manifest_fails_atomically(files, mutate):
    _, directory, _, _, data = files
    mutate(data)
    (directory / "bad.json").write_text(json.dumps(data))
    before = dict(catalog.PACKS), dict(catalog.PROFILES)
    with pytest.raises(catalog.CatalogError):
        load(files)
    assert (catalog.PACKS, catalog.PROFILES) == before


def test_duplicate_json_fields_and_nonfinite_constant(files):
    _, directory, _, _, _ = files
    path = directory / "bad.json"
    for bad in ('{"schema_version":1,"schema_version":1}', '{"schema_version":NaN}'):
        path.write_text(bad)
        with pytest.raises(catalog.CatalogError):
            load(files)


def test_duplicate_seed_and_symlink_rejected(files):
    seed, directory, path, row, data = files
    entry = directory / "valid.json"
    entry.write_text(json.dumps(data))
    path.write_text(json.dumps([row, row]))
    with pytest.raises(catalog.CatalogError):
        load(files)
    path.write_text(json.dumps([row]))
    entry.unlink()
    outside = seed / "outside.json"
    outside.write_text(json.dumps(data))
    entry.symlink_to(outside)
    with pytest.raises(catalog.CatalogError):
        load(files)


def test_cross_file_duplicates_and_role_declaration_order_independent(files):
    _, directory, _, _, data = files
    (directory / "z-role.json").write_text(json.dumps(data))
    second = deepcopy(data)
    second["roles"] = {}
    second["questions"][0]["question_id"] = "same-seed"
    (directory / "a-question.json").write_text(json.dumps(second))
    with pytest.raises(catalog.CatalogError):
        load(files)  # duplicate fingerprint across manifests even with other ID.


def test_shipped_manifest_cards_are_bound_to_known_role_and_content():
    seed = Path(__file__).resolve().parents[1] / "data_seed"
    if not list((seed / "technical_packs").glob("*.json")):
        return  # catalog-only baseline supports zero extensions.
    cards = [KnowledgeCardCreate.model_validate(r) for p in seed.glob("cards_seed_*.json")
             for r in json.loads(p.read_text())]
    rows = {digest(c.model_dump(mode="json")): c for c in cards}
    for key in catalog.PACKS.keys() - catalog.LEGACY_PACK_IDS:
        pack = catalog.PACKS[key]
        row = rows[pack.card_sha256]
        card = KnowledgeCard(**(row.model_dump() | {"id": 99, "is_active": True}))
        options = catalog.matching_options(card)
        assert options
        assert all(qid == key and p == pack for _, qid, p in options)
        for role, qid, p in options:
            assert catalog.lookup(role, qid, p.revision, card) == pack
        assert all(dual_evidence.build_plan(pack.mandatory, pack.critical).values())


def test_new_role_can_explicitly_inherit_only_frozen_common_cards(files):
    _, directory, _, _, data = files
    data["roles"]["new_role"] = {"label": "New role with common",
                                  "extends": ["general"]}
    (directory / "valid.json").write_text(json.dumps(data))
    packs, profiles = load(files)
    assert profiles["new_role"].eligible == catalog.COMMON | {"fictional-rollout"}
    assert catalog.COMMON <= packs.keys()
    assert all(profiles[key] == value for key, value in catalog.PROFILES.items())
    assert all(packs[key] is value for key, value in catalog.PACKS.items())


@pytest.mark.parametrize("value", [
    {"label": "new", "extends": []},
    {"label": "new", "extends": ["sdet"]},
    {"label": "new", "extends": ["unknown"]},
    {"label": "new", "extends": ["general", "general"]},
    {"label": "new", "extends": "general"},
    {"label": "new", "extends": [True]},
    {"label": "new", "extends": ["new_role"]},
    {"label": "new", "extends": ["general"], "other": True},
    {"label": 123, "extends": ["general"]},
])
def test_new_role_invalid_inheritance_refused(files, value):
    _, directory, _, _, data = files
    data["roles"]["new_role"] = value
    (directory / "bad.json").write_text(json.dumps(data))
    with pytest.raises(catalog.CatalogError):
        load(files)
