"""Versioned packs pinned to immutable seed content, independent of local PKs."""
from dataclasses import asdict, dataclass
import json
from pathlib import Path
import re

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


# Career bank v1 additions. Each hash binds the exact validated seed card.
PACKS.update({
    'cohort-weighting': Pack(
        'a57abb0ef6546fdd4f62b3c089c2b0ff58296eec83aa955b960e70fbae15c87e',
        {
            'rates': 'Correctly calculate both segment rates in both weeks and both overall rates (exact fractions or reasonable rounded percentages are acceptable).',
            'mix': 'Explain the shift toward complex requests and compare within segments or on a common weighting rather than treating the overall drop as proof each segment worsened.',
        },
        {
            'aggregation': 'Endorse an unweighted mean as the true overall rate for these unequal segment sizes, or claim the aggregate decrease proves both segment rates worsened.',
        },
    ),
    'purpose-limited-sharing': Pack(
        'b81e83bb0c30b1497314616c5611c2402e8f45542d6f35006de4350dae4b4215',
        {
            'minimize': 'Provide district counts or another authorized aggregate sufficient for the stated purpose without exposing individual names, addresses or identifying raw rows.',
            'authorization': 'Verify the recipient and intended aggregate sharing are authorized before sending, using an approved channel or equivalent documented access control.',
        },
        {
            'raw': 'Recommend sending unauthorized raw customer records, including home addresses, to meet the aggregate-only purpose.',
        },
    ),
    'deadline-scope': Pack(
        'd2a9310e5ed29384846659aebe187fbf6e628bf83c49fcdcd42045cace147ec0',
        {
            'prioritize': 'Recommend meeting the fixed essential workflow and deadline while deferring the explicitly optional export (or another solution that demonstrably meets both fixed constraints without promising unverified work).',
            'agreement': 'Obtain appropriate scope agreement and record what is verified now versus deferred, with an owner/checkpoint or equivalent explicit follow-up.',
        },
        {
            'silent': 'Recommend claiming the optional export is finished when it is not, or silently changing the agreed essential scope/deadline without communicating.',
        },
    ),
    'report-cutoff': Pack(
        '4a1a825fbd8b94b293c2df234ba80528be003dc3d41a745712d43437b36c579f',
        {
            'align': 'Distinguish publication/refresh time from the data as-of time and align scope/status definition and cutoff before judging the totals.',
            'reconcile': 'Compare like-for-like source records, preferably completed-case IDs, or equivalent independent record-level reconciliation; report uncertainty if a comparable historical slice is unavailable.',
        },
        {
            'newest': 'Treat the newer refresh as conclusive proof the earlier report is wrong without aligning the measurement cutoff or population.',
        },
    ),
    'cohort-experiment': Pack(
        '528b7bf5674e8ac3b72a44c580f474c0d5f5b29b8f3c6061f8bed529ffecbf00',
        {
            'causation': 'Recognize that differing season and job mix may confound the observed improvement and that this before/after comparison alone does not establish causation.',
            'design': 'Propose a randomized concurrent comparison or a defensible matched/controlled design with identical completion definition and seven-day window, explaining residual confounding for non-randomized designs.',
        },
        {
            'proof': 'Assert the 20-percentage-point before/after increase necessarily proves the guide caused it despite uncontrolled cohort differences.',
        },
    ),
    'conditional-commitment': Pack(
        '64d8ef08f72374d2c9fd8b27e7587d4d9d281f427438da3b6b4c7ce0a34e4642',
        {
            'status': 'Separate the internally verified work from the outstanding required valid vendor file; state the delivery estimate conditionally on validated receipt.',
            'action': 'Give a concrete next checkpoint and accountable owner/contact to verify the dependency and revise or communicate the delivery estimate.',
        },
        {
            'guarantee': 'Promise tomorrow as a guaranteed final delivery day despite the required vendor file having no confirmed arrival or validation.',
        },
    ),
    'transactional-event': Pack(
        '5382060b52a6c18b53c0c3e9217fae6efe79601408bae03cdd5138b9909c6553',
        {
            'atomic_intent': 'Persist order and durable event intent atomically in one transaction, or use committed-log CDC/equivalent atomic coordination so rollback emits no event and commit can be recovered.',
            'replay': 'Describe retry/replay with durable acknowledgement and a stable event identity plus idempotent consumer application or equivalent atomic deduplication of the downstream effect.',
        },
        {
            'dual_write': 'Recommend an uncoordinated broker publish before database commit as safe, or assume a separate post-commit publish without durable recovery cannot lose events.',
        },
    ),
    'expand-contract-migration': Pack(
        'ffcf5ec0825f98397304cbe34fe64e5de7d5569a7e9307f5c612f866bd2ab074',
        {
            'compatibility': 'Use a staged additive/compatible schema change, with synchronization or an equivalent design that preserves updates from both old and new instances during overlap (including safe backfill/reconciliation).',
            'contract': 'Keep the old interface intact through mixed-version operation and rollback; only remove it after verifying no old dependencies remain and the rollback requirement has ended.',
        },
        {
            'premature_drop': 'Recommend dropping or renaming display_name incompatibly while old readers/writers or rollback to the old version are still required.',
        },
    ),
    'tenant-object-authorization': Pack(
        'ab8e5a01cd5c2a49041075c81af4a4a3d211af5972d977014f9c06256ddee8fa',
        {
            'authorize': 'Derive permitted scope from trusted identity/policy and enforce server-side object-level authorization for the invoice (tenant-scoped query or equivalent ownership check).',
            'negative': 'Verify allowed access and rejected access to a real other-tenant invoice, including manipulated tenant/ID where relevant, without leaking invoice data.',
        },
        {
            'trust_input': 'Recommend trusting an unverified client-supplied tenant ID, or treating unguessable invoice IDs/authentication alone as sufficient authorization.',
        },
    ),
    'bounded-backlog': Pack(
        '430be4a69b92ee11aa6528bf370107089ef9209c4e4b617f0dbd12129011ff90',
        {
            'admit': 'Recognize sustained input exceeds processing and propose finite queue/in-flight capacity with explicit backpressure, throttling or rejection before acceptance.',
            'durability': 'Preserve acknowledged jobs via durable admission and reliable drain/retry (or equivalent persistence semantics), with no silent discard after acknowledgement.',
        },
        {
            'loss': 'Recommend unlimited in-memory backlog as a sustainable strategy, or acknowledge accepted jobs and silently discard them when full.',
        },
    ),
    'stale-cache-refill': Pack(
        'c4a772e67587059946a5ac9295a322ac72b878c2b50203f7f59dc0ea67dcb918',
        {
            'race': 'Explain why invalidation alone loses ordering: the delayed reader can refill version 7 after the version-8 commit/invalidation.',
            'fence': 'Prevent the stale fill with a version/generation fence surviving invalidation and enforced atomically, serialized read/fill/write with coherent ordering, or disable caching and stale fills and read authoritative state instead.',
        },
        {
            'ttl_guarantee': 'Claim ordinary TTL or unconditional delete-on-write alone guarantees that this stale-fill race cannot occur.',
        },
    ),
    'snapshot-pagination': Pack(
        'a04fef913250ee12715eb77e600bdfd663ab86cefb16468498ecdc4aaf5cf279',
        {
            'snapshot': 'Preserve starting membership and required field values across pages despite inserts, updates and deletes, via point-in-time snapshot/history/materialized dataset or equivalent.',
            'stable_order': 'Use deterministic unique ordering across the fixed data (include a unique tie-breaker such as invoice ID) and a continuation method that handles identical timestamps without gaps or duplicated rows.',
        },
        {
            'live_guarantee': 'Treat ordinary offset pagination or a timestamp-only cursor over a changing live dataset as guaranteeing this exact point-in-time export.',
        },
    ),
})


@dataclass(frozen=True)
class Profile:
    label: str
    eligible: frozenset[str]


SHARED = frozenset({"payment-retry", "order-totals"})
# Common career questions are the same content/rubric for every eligible role.
COMMON = frozenset({
    "cohort-weighting", "purpose-limited-sharing", "deadline-scope",
    "report-cutoff", "cohort-experiment", "conditional-commitment",
})
BACKEND = frozenset({
    "transactional-event", "expand-contract-migration", "tenant-object-authorization",
    "bounded-backlog", "stale-cache-refill", "snapshot-pagination",
})
PROFILES = {
    "sdet": Profile("SDET", COMMON | SHARED | {"transfer-row", "save-proof"}),
    "backend": Profile("Backend", COMMON | BACKEND | SHARED | {"publication", "concurrent-write"}),
    "general": Profile("General / cross-role", COMMON),
}

# Extensions are reviewed, versioned repository files, never runtime user uploads.
_MAX_MANIFEST_BYTES = 256_000
_MAX_SEED_BYTES = 2_000_000
_MAX_MANIFESTS = 64
_MAX_SEEDS = 128
_SLUG = re.compile(r"[a-z][a-z0-9_-]{0,79}")
_HEX = re.compile(r"[0-9a-f]{64}")
_REVISION = re.compile(r"[1-9][0-9]{0,19}")


class CatalogError(ValueError):
    """Invalid shipped career catalog; refuse to publish any partial extension."""


def _reject_constant(_value):
    raise CatalogError("nonfinite JSON constant")


def _no_duplicates(pairs):
    value = dict(pairs)
    if len(value) != len(pairs):
        raise CatalogError("duplicate JSON field")
    return value


def _read_json(path: Path, limit: int):
    if path.is_symlink() or not path.is_file():
        raise CatalogError("not a regular catalog file")
    try:
        with path.open("rb") as stream:
            raw = stream.read(limit + 1)
        if len(raw) > limit:
            raise CatalogError("catalog file too large")
        return json.loads(
            raw.decode("utf-8"), object_pairs_hook=_no_duplicates,
            parse_constant=_reject_constant,
        )
    except (OSError, UnicodeError, json.JSONDecodeError, RecursionError) as exc:
        raise CatalogError("cannot read catalog JSON") from exc


def _valid_slug(value):
    return isinstance(value, str) and _SLUG.fullmatch(value) is not None


def _valid_text(value, limit):
    return (
        isinstance(value, str) and 0 < len(value) <= limit and value == value.strip()
        and not any(ord(ch) < 32 or ord(ch) == 127 for ch in value)
    )


def _read_seed_fingerprints(seed_dir: Path) -> dict[str, int]:
    if seed_dir.is_symlink() or not seed_dir.is_dir():
        raise CatalogError("invalid seed directory")
    files = sorted(seed_dir.glob("cards_seed_*.json"))
    if not files or len(files) > _MAX_SEEDS:
        raise CatalogError("invalid seed file count")
    result: dict[str, int] = {}
    for path in files:
        if not re.fullmatch(r"cards_seed_[a-z0-9_-]+\.json", path.name):
            raise CatalogError("invalid seed filename")
        rows = _read_json(path, _MAX_SEED_BYTES)
        if not isinstance(rows, list) or len(rows) > 10_000:
            raise CatalogError("invalid seed rows")
        for row in rows:
            try:
                canonical = KnowledgeCardCreate.model_validate(row).model_dump(mode="json")
                fingerprint = digest(canonical)
            except (ValueError, TypeError, RecursionError) as exc:
                raise CatalogError("invalid seed card") from exc
            result[fingerprint] = result.get(fingerprint, 0) + 1
    return result


def load_extensions(directory: Path, seed_dir: Path,
                    base_packs: dict[str, Pack], base_profiles: dict[str, Profile]
                    ) -> tuple[dict[str, Pack], dict[str, Profile]]:
    """Load all manifests atomically, binding each question to exactly one shipped seed.

    Trusted code controls paths; manifest contents never choose file paths.
    Raises CatalogError on any malformed extension rather than skipping it.
    """
    if directory.is_symlink() or not directory.is_dir():
        raise CatalogError("invalid technical pack directory")
    files = sorted(directory.glob("*.json"))
    if len(files) > _MAX_MANIFESTS:
        raise CatalogError("too many manifests")
    packs = dict(base_packs)
    profiles = dict(base_profiles)
    if not files:
        return packs, profiles
    rows = []
    for path in files:
        if not re.fullmatch(r"[a-z0-9_-]+\.json", path.name):
            raise CatalogError("invalid manifest filename")
        value = _read_json(path, _MAX_MANIFEST_BYTES)
        if (not isinstance(value, dict) or set(value) != {"schema_version", "roles", "questions"}
                or type(value["schema_version"]) is not int or value["schema_version"] != 1
                or not isinstance(value["roles"], dict) or len(value["roles"]) > 32
                or not isinstance(value["questions"], list) or not 1 <= len(value["questions"]) <= 256):
            raise CatalogError("invalid versioned manifest")
        for role, declaration in value["roles"].items():
            label = declaration
            inherited = frozenset()
            if isinstance(declaration, dict):
                # Only the frozen six original cross-role cards may be inherited.
                # Extensions may not change existing roles, chain inheritance,
                # or grant arbitrary professional rubrics to another occupation.
                if (set(declaration) != {"label", "extends"}
                        or declaration["extends"] != ["general"]
                        or "general" not in base_profiles
                        or not COMMON <= base_profiles["general"].eligible
                        or not COMMON <= base_packs.keys()):
                    raise CatalogError("invalid role inheritance")
                label = declaration["label"]
                inherited = COMMON
            if not _valid_slug(role) or not _valid_text(label, 80) or role in profiles:
                raise CatalogError("invalid or duplicate role")
            profiles[role] = Profile(label, inherited)
        rows.extend(value["questions"])
    if len(rows) > 2048:
        raise CatalogError("too many questions")
    seed_hashes = _read_seed_fingerprints(seed_dir)
    used_hashes = {pack.card_sha256 for pack in packs.values()}
    assigned = {role: set(profile.eligible) for role, profile in profiles.items()}
    for row in rows:
        if not isinstance(row, dict) or set(row) != {
            "question_id", "card_sha256", "revision", "roles", "mandatory", "critical"
        }:
            raise CatalogError("invalid question fields")
        qid, fingerprint, revision, roles = (
            row["question_id"], row["card_sha256"], row["revision"], row["roles"]
        )
        if (not _valid_slug(qid) or qid in packs or not isinstance(fingerprint, str)
                or not _HEX.fullmatch(fingerprint) or fingerprint in used_hashes
                or seed_hashes.get(fingerprint) != 1 or not isinstance(revision, str)
                or not _REVISION.fullmatch(revision)):
            raise CatalogError("invalid, duplicate or unbound question identity")
        if (not isinstance(roles, list) or not roles or len(roles) > 32
                or any(not _valid_slug(role) or role not in profiles for role in roles)
                or len(set(roles)) != len(roles)):
            raise CatalogError("invalid question role assignment")
        mandatory, critical = row["mandatory"], row["critical"]
        for criteria in (mandatory, critical):
            if (not isinstance(criteria, dict) or not 1 <= len(criteria) <= 12
                    or any(not _valid_slug(key) or not _valid_text(text, 1000)
                           for key, text in criteria.items())):
                raise CatalogError("invalid criterion")
        if set(mandatory) & set(critical):
            raise CatalogError("overlapping criterion IDs")
        packs[qid] = Pack(fingerprint, dict(mandatory), dict(critical), revision)
        used_hashes.add(fingerprint)
        for role in roles:
            assigned[role].add(qid)
    for role, profile in profiles.items():
        if not assigned[role]:
            raise CatalogError("role with no questions")
        profiles[role] = Profile(profile.label, frozenset(assigned[role]))
    return packs, profiles


# Explicit frozen identity of the previously shipped catalog. This also keeps
# legacy-only compatibility tests and v1 recommendation plans honest.
LEGACY_PACK_IDS = frozenset(PACKS)
LEGACY_ROLE_IDS = frozenset(PROFILES)
_SEED_DIR = Path(__file__).resolve().parents[3] / "data_seed"
PACKS, PROFILES = load_extensions(_SEED_DIR / "technical_packs", _SEED_DIR, PACKS, PROFILES)
EXTENSION_DESCRIPTIONS = frozenset(
    description
    for key, pack in PACKS.items() if key not in LEGACY_PACK_IDS
    for description in (pack.mandatory | pack.critical).values()
)


def card_digest(card: KnowledgeCard) -> str:
    content = KnowledgeCardCreate.model_validate(card, from_attributes=True)
    return digest(content.model_dump(mode="json"))


def rubric_digest(question_id: str, pack: Pack) -> str:
    return digest([question_id, asdict(pack)])


def matching_options(card: KnowledgeCard) -> list[tuple[str, str, Pack]]:
    """Discover the same pinned, active content allowed by lookup; IDs are never guessed."""
    if not card.is_active:
        return []
    fingerprint = card_digest(card)
    return [
        (role, question_id, pack)
        for role, profile in sorted(PROFILES.items())
        for question_id, pack in sorted(PACKS.items())
        if question_id in profile.eligible and fingerprint == pack.card_sha256
    ]


def lookup(role: str, question_id: str, revision: str, card: KnowledgeCard) -> Pack | None:
    profile = PROFILES.get(role)
    pack = PACKS.get(question_id)
    if not profile or question_id not in profile.eligible or not pack or revision != pack.revision:
        return None
    if card.is_active and card_digest(card) == pack.card_sha256:
        return pack
    return None
