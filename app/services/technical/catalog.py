"""Versioned packs pinned to immutable seed content, independent of local PKs."""
from dataclasses import dataclass

from app.models import KnowledgeCard
from app.schemas.knowledge_card import KnowledgeCardCreate
from .policy import digest


@dataclass(frozen=True)
class Pack:
    card_sha256: str
    mandatory: dict[str, str]
    critical: dict[str, str]
    revision: str = "1"


PACKS = {
    "transfer-row": Pack(
        "621708ab605dd18b42151e408d07f4722614847400e43eec9f387be669175bdc",
        {"resolution": "Explain locator re-resolution after reorder.",
         "identity": "Explain why position no longer identifies the intended transfer."},
        {"position": "Claim actionability or first position guarantees business identity."},
    ),
    "save-proof": Pack(
        "527cd285d399003964b2a6c190a3ccc524d6a078d6e2760132bbb66b57567262",
        {"fresh": "Distinguish this change with a new value or version.",
         "persisted": "Verify durable state by reload, independent read or equivalent."},
        {"toast": "Accept the existing Saved indicator alone as proof."},
    ),
    "payment-retry": Pack(
        "73bbea69819c65d94495f8337a6431ea06c77cef4a193b78c4c636244d451b3f",
        {"replay": "After post-commit response loss, retry the same intent with unchanged key and payload.",
         "ledger": "Verify a single financial effect in authoritative settled state."},
        {"new_key": "Recommend retrying the ambiguous debit under a fresh key without reconciliation."},
    ),
    "order-totals": Pack(
        "189778d9911bb99b063c0586c7d9e8eb4f483cf211323317bd28cb6ad306943c",
        {"grain": "Avoid fanout by separate aggregation, tagged union or equivalent per order and currency.",
         "oracle": "Test both totals against independently known sums with multiple rows on both sides."},
        {"distinct": "Recommend deduplicating by amount or summing the unchecked many-to-many join."},
    ),
    "publication": Pack(
        "bf12f6a97e16d31572934c3109b7d40c3f5b8071f4d192a904f383bca9338477",
        {"identity": "Identify provider, run, case variant and attempt or equivalent unique result identity.",
         "enforce": "Enforce idempotency by unique insert or equivalent atomic deduplication."},
        {"collapse": "Discard genuine reruns as duplicates or count replay as a new attempt."},
    ),
    "concurrent-write": Pack(
        "89923abc1595dada5e066a4ac74a8ab1cc8ba4958e42cb0abf35c4a1fb7fc6f1",
        {"atomic": "Atomically check version at write or serialize and revalidate against current state.",
         "stale": "Stop stale writes for reconciliation or recompute safely."},
        {"overwrite": "Allow unconditional overwrite or blind retry of stale content."},
    ),
}


@dataclass(frozen=True)
class Profile:
    label: str
    eligible: frozenset[str]


SHARED = frozenset({"payment-retry", "order-totals"})
PROFILES = {
    "sdet": Profile("SDET", SHARED | {"transfer-row", "save-proof"}),
    "backend": Profile("Backend", SHARED | {"publication", "concurrent-write"}),
}


def lookup(role: str, question_id: str, revision: str, card: KnowledgeCard) -> Pack | None:
    profile = PROFILES.get(role)
    pack = PACKS.get(question_id)
    if not profile or question_id not in profile.eligible or not pack or revision != pack.revision:
        return None
    content = KnowledgeCardCreate.model_validate(card, from_attributes=True)
    if card.is_active and digest(content.model_dump(mode="json")) == pack.card_sha256:
        return pack
    return None
