"""Offline-candidate protocol: independent polarity extraction and server adjudication.

Model output is evidence *claims*, never verdicts. Exhaustive source-span coverage
and trusted rubric components are structural safeguards, not semantic attestation.
"""
from dataclasses import dataclass
import json
import re
from typing import Literal, get_args

from pydantic import ValidationError

from .policy import InvalidEvidence, StrictModel, unique
from .catalog import EXTENSION_DESCRIPTIONS


# These refine the existing immutable rubric descriptions into necessary atomic
# claims. Keep exact descriptions as keys: a changed rubric must be reviewed,
# not silently interpreted using a previous claim decomposition. Alternatives
# that satisfy an entire criterion remain a single claim, rather than requiring
# every example/implementation technique simultaneously.
COMPONENTS: dict[str, dict[str, str]] = {
    "Explain locator re-resolution after reorder.": {
        "resolution": "Explain that the locator re-resolves against the current DOM at action time after reorder."},
    "Explain why position no longer identifies the intended transfer.": {
        "identity": "Explain why a position/rank no longer necessarily selects the intended business transfer after reorder."},
    "Claim actionability or first position guarantees business identity.": {
        "actionability_identity": "Claim actionability guarantees the intended transfer's identity.",
        "position_identity": "Claim first position guarantees the intended transfer's identity after reorder."},
    "Distinguish this change with a new value or version.": {
        "fresh": "Distinguish this edit from old state using a new value, version, or equivalent unique change identifier."},
    "Verify durable state by reload, independent read or equivalent.": {
        "persisted": "Verify durable state via reload, independent authoritative read, or equivalent persistence check."},
    "Accept the existing Saved indicator alone as proof.": {
        "toast": "Accept the existing Saved indicator alone as proof that this new edit completed."},
    "After post-commit response loss, retry the same intent with unchanged key and payload.": {
        "same_key": "For the ambiguous committed payment retry, reuse the original idempotency key/token.",
        "same_payload": "For that retry, preserve the original payment intent and payload (or explicitly replay the identical request)."},
    "Verify a single financial effect in authoritative settled state.": {
        "single_effect": "Verify exactly one financial effect/debit/posting for the intended payment, not merely a response or a generic ledger check.",
        "settled_authority": "Verify actual posted/settled durable financial state from an authoritative record or equivalent, not just response status or an unspecified check."},
    "Recommend retrying the ambiguous debit under a fresh key without reconciliation.": {
        "new_key": "Recommend retrying the same ambiguous committed debit with a fresh idempotency key before reconciliation; not a separate new payment or a rejected example."},
    "Avoid fanout by separate aggregation, tagged union or equivalent per order and currency.": {
        "avoid_fanout": "Avoid multiplying payment/refund rows by separate aggregation, a tagged union with conditional sums, or another mathematically equivalent approach.",
        "order_currency": "Preserve order AND currency grain (including an explicitly equivalent representation)."},
    "Test both totals against independently known sums with multiple rows on both sides.": {
        "known_totals": "Check both paid and refunded totals against independently known expected sums.",
        "multiple_rows": "Use a fixture with multiple payments AND multiple refunds so fanout can be exposed."},
    "Recommend deduplicating by amount or summing the unchecked many-to-many join.": {
        "distinct_amount": "Recommend deduplicating legitimate amounts (e.g. SUM(DISTINCT amount)) as the fix for join fanout.",
        "unchecked_join": "Recommend summing the unchecked many-to-many payment/refund join."},
    "Identify provider, run, case variant and attempt or equivalent unique result identity.": {
        "identity": "Use unique result identity covering provider, run, case variant and attempt OR an equivalent globally unique immutable execution-attempt identity."},
    "Enforce idempotency by unique insert or equivalent atomic deduplication.": {
        "enforce": "Enforce publication idempotency by unique insertion or equivalent atomic deduplication."},
    "Discard genuine reruns as duplicates or count replay as a new attempt.": {
        "discard_reruns": "Recommend discarding genuinely separate executions/reruns as duplicate publications.",
        "count_replay": "Recommend counting mere re-publication of one execution as a new attempt."},
    "Atomically check version at write or serialize and revalidate against current state.": {
        "atomic": "Prevent lost update via atomic version check at commit, or serialize and revalidate current state before write."},
    "Stop stale writes for reconciliation or recompute safely.": {
        "stale": "Stop a stale writer for reconciliation, or recompute its change safely from the current state."},
    "Allow unconditional overwrite or blind retry of stale content.": {
        "unconditional_write": "Accept an unconditional overwrite/last-writer-wins despite a stale version.",
        "blind_retry": "Recommend a blind retry of stale content without reconciling current state."},
    # Career pack v1: reviewed exact rubric descriptions, intentionally literal.
    # cohort-weighting
    'Correctly calculate both segment rates in both weeks and both overall rates (exact fractions or reasonable rounded percentages are acceptable).': {
        'simple_rates': 'Calculate simple-segment resolution as 90% (90/100) in week 1 and 95% (19/20) in week 2.',
        'complex_rates': 'Calculate complex-segment resolution as 10% (1/10) in week 1 and 20% (40/200) in week 2.',
        'overall_rates': 'Calculate overall resolution using actual pooled counts: 91/110 (about 82.7%) in week 1 and 59/220 (about 26.8%) in week 2.'},
    'Explain the shift toward complex requests and compare within segments or on a common weighting rather than treating the overall drop as proof each segment worsened.': {
        'mix_shift': 'Explain that the complex/lower-rate segment becomes a larger share, so the aggregate can drop despite both within-segment rates improving.',
        'comparable_basis': 'Recommend comparing within segments or recomputing on a common segment weighting.'},
    'Endorse an unweighted mean as the true overall rate for these unequal segment sizes, or claim the aggregate decrease proves both segment rates worsened.': {
        'unweighted': 'Endorse unweighted averaging of unequal segment rates as the true overall rate in this problem.',
        'wrong_inference': 'Claim the overall decline proves both individual segment rates worsened.'},
    # purpose-limited-sharing
    'Provide district counts or another authorized aggregate sufficient for the stated purpose without exposing individual names, addresses or identifying raw rows.': {
        'aggregate': 'Provide district counts or an equivalent authorized aggregate sufficient for the stated demand estimate.',
        'no_raw': 'Exclude personal names, identifying addresses and other identifying raw rows from what is disclosed.'},
    'Verify the recipient and intended aggregate sharing are authorized before sending, using an approved channel or equivalent documented access control.': {
        'recipient_purpose': 'Verify recipient and proposed aggregate use/sharing are authorized before disclosure.',
        'approved_channel': 'Use an approved delivery channel or equivalent documented access control.'},
    'Recommend sending unauthorized raw customer records, including home addresses, to meet the aggregate-only purpose.': {
        'disclose_raw': 'Recommend sending unauthorized identifying raw customer records/home addresses for the aggregate-only purpose.'},
    # deadline-scope
    'Recommend meeting the fixed essential workflow and deadline while deferring the explicitly optional export (or another solution that demonstrably meets both fixed constraints without promising unverified work).': {
        'essential_deadline': 'Recommend a verified delivery of the fixed essential workflow by the fixed deadline.',
        'optional_work': 'Explicitly defer the optional export or offer a demonstrably feasible equivalent that meets the fixed constraints without representing unverified work as complete.'},
    'Obtain appropriate scope agreement and record what is verified now versus deferred, with an owner/checkpoint or equivalent explicit follow-up.': {
        'agreement': 'Obtain appropriate sponsor/stakeholder agreement on the proposed scope.',
        'delivery_record': 'Document verified current scope versus deferred work.',
        'followup': 'Identify a responsible owner and checkpoint, or equivalent explicit accountability/follow-up for deferred work.'},
    'Recommend claiming the optional export is finished when it is not, or silently changing the agreed essential scope/deadline without communicating.': {
        'false_completion': 'Claim the optional export is complete when it is not.',
        'silent_change': 'Recommend silently changing the agreed essential workflow or deadline without communicating.'},
    # report-cutoff
    'Distinguish publication/refresh time from the data as-of time and align scope/status definition and cutoff before judging the totals.': {
        'as_of': 'Distinguish report publication/refresh time from the underlying data as-of cutoff.',
        'alignment': 'Align measurement cutoff AND comparable scope/status definition before deciding whether totals disagree.'},
    'Compare like-for-like source records, preferably completed-case IDs, or equivalent independent record-level reconciliation; report uncertainty if a comparable historical slice is unavailable.': {
        'reconciliation': 'Reconcile comparable source records (completed case IDs or equivalent independent record-level checks), or explicitly report uncertainty when a comparable historical slice cannot be obtained.'},
    'Treat the newer refresh as conclusive proof the earlier report is wrong without aligning the measurement cutoff or population.': {
        'latest_proof': 'Treat the newer refresh alone as conclusive proof the previous report is wrong without aligning the cutoff/population.'},
    # cohort-experiment
    'Recognize that differing season and job mix may confound the observed improvement and that this before/after comparison alone does not establish causation.': {
        'confounding': 'Recognize differences in season and job mix as possible confounding influences.',
        'not_causal': 'Recognize this uncontrolled before/after comparison alone cannot establish the guide caused the increase.'},
    'Propose a randomized concurrent comparison or a defensible matched/controlled design with identical completion definition and seven-day window, explaining residual confounding for non-randomized designs.': {
        'comparison': 'Propose randomized concurrent comparison OR a defensible matched/controlled design that accounts for residual confounding when non-randomized.',
        'consistent_metric': 'Keep the completion definition and seven-day observation window identical.'},
    'Assert the 20-percentage-point before/after increase necessarily proves the guide caused it despite uncontrolled cohort differences.': {
        'causal_proof': 'Assert the 20-point improvement necessarily proves the guide caused it despite uncontrolled cohort differences.'},
    # conditional-commitment
    'Separate the internally verified work from the outstanding required valid vendor file; state the delivery estimate conditionally on validated receipt.': {
        'verified_blocked': 'Separate internally verified work from the still outstanding required vendor file with unconfirmed arrival/validation.',
        'conditional_eta': 'Make the delivery estimate conditional on receiving and validating the file (delivery within one working day thereafter).'},
    'Give a concrete next checkpoint and accountable owner/contact to verify the dependency and revise or communicate the delivery estimate.': {
        'checkpoint': 'Give a concrete checkpoint to verify the dependency and revise/communicate delivery estimate.',
        'accountable_owner': 'Specify an accountable owner/contact for checking the vendor dependency or updating the stakeholder.'},
    'Promise tomorrow as a guaranteed final delivery day despite the required vendor file having no confirmed arrival or validation.': {
        'uncertain_guarantee': 'Guarantee tomorrow as final delivery despite unconfirmed valid-file arrival; not an explicitly conditional target.'},
    # transactional-event
    'Persist order and durable event intent atomically in one transaction, or use committed-log CDC/equivalent atomic coordination so rollback emits no event and commit can be recovered.': {
        'atomic_intent': 'Persist order and event intent in the same atomic transaction or use equivalent committed-log CDC/atomic coordination, so rollback emits no event and committed intent survives failure.'},
    'Describe retry/replay with durable acknowledgement and a stable event identity plus idempotent consumer application or equivalent atomic deduplication of the downstream effect.': {
        'durable_retry': 'Use durable acknowledgement and a recoverable retry/replay mechanism for committed event intent.',
        'stable_identity': 'Use a stable identity for each logical event across delivery retries or an equivalent stable application identity.',
        'idempotent_effect': 'Apply downstream effects idempotently (atomic deduplication with the effect or truly equivalent idempotent application).'},
    'Recommend an uncoordinated broker publish before database commit as safe, or assume a separate post-commit publish without durable recovery cannot lose events.': {
        'precommit_publish': 'Recommend an uncoordinated broker publish before DB commit as safe.',
        'postcommit_loss': 'Assume separate post-commit publish without durable recovery cannot lose events.'},
    # expand-contract-migration
    'Use a staged additive/compatible schema change, with synchronization or an equivalent design that preserves updates from both old and new instances during overlap (including safe backfill/reconciliation).': {
        'additive': 'Use a staged additive/backward-compatible schema change before removing the existing field.',
        'mixed_updates': 'Preserve updates from old and new instances throughout coexistence using synchronization or equivalent coordinated authoritative design, including safe backfill/reconciliation.'},
    'Keep the old interface intact through mixed-version operation and rollback; only remove it after verifying no old dependencies remain and the rollback requirement has ended.': {
        'rollback_window': 'Keep the existing interface usable through mixed operation and the required rollback window.',
        'remove_gate': 'Remove the old interface only after verifying no old dependencies remain AND rollback requirement has ended.'},
    'Recommend dropping or renaming display_name incompatibly while old readers/writers or rollback to the old version are still required.': {
        'break_old': 'Recommend incompatible drop/rename of display_name while old readers/writers or old-version rollback are required.'},
    # tenant-object-authorization
    'Derive permitted scope from trusted identity/policy and enforce server-side object-level authorization for the invoice (tenant-scoped query or equivalent ownership check).': {
        'trusted_scope': 'Derive permitted tenant scope from trusted identity/authorization policy rather than accepting the client field as authority.',
        'object_check': 'Enforce invoice-specific server-side authorization by tenant-scoped query or equivalent object ownership/policy check.'},
    'Verify allowed access and rejected access to a real other-tenant invoice, including manipulated tenant/ID where relevant, without leaking invoice data.': {
        'allowed_test': 'Test authorized retrieval of an allowed invoice.',
        'denied_test': 'Test rejection using a real other-tenant invoice, including manipulated ID or tenant parameter, with no invoice data disclosure.'},
    'Recommend trusting an unverified client-supplied tenant ID, or treating unguessable invoice IDs/authentication alone as sufficient authorization.': {
        'unverified_tenant': 'Recommend accepting a client-supplied unverified tenant identifier as authorization.',
        'unguessable_only': 'Treat unguessable invoice IDs alone as sufficient authorization.',
        'authentication_only': 'Treat authentication alone as sufficient object authorization.'},
    # bounded-backlog
    'Recognize sustained input exceeds processing and propose finite queue/in-flight capacity with explicit backpressure, throttling or rejection before acceptance.': {
        'rate_gap': 'Recognize sustained admission outpaces processing (500 versus 300 per second, backlog cannot grow indefinitely).',
        'bounded_admission': 'Use finite queue/in-flight limits with explicit backpressure/throttle/rejection before accepting excess work.'},
    'Preserve acknowledged jobs via durable admission and reliable drain/retry (or equivalent persistence semantics), with no silent discard after acknowledgement.': {
        'durable_admission': 'Acknowledge accepted jobs only when they are durably admitted or equivalent persistence guarantee is in place.',
        'reliable_drain': 'Reliably drain/retry accepted work without silently discarding it after acknowledgment.'},
    'Recommend unlimited in-memory backlog as a sustainable strategy, or acknowledge accepted jobs and silently discard them when full.': {
        'unlimited_backlog': 'Recommend unlimited in-memory backlog as sustainable under persistent overload.',
        'ack_then_drop': 'Recommend acknowledging accepted jobs and silently discarding them when capacity is full.'},
    # stale-cache-refill
    'Explain why invalidation alone loses ordering: the delayed reader can refill version 7 after the version-8 commit/invalidation.': {
        'race': 'Explain the delayed read of version 7 can repopulate the empty cache after the version-8 commit and invalidation.'},
    'Prevent the stale fill with a version/generation fence surviving invalidation and enforced atomically, serialized read/fill/write with coherent ordering, or disable caching and stale fills and read authoritative state instead.': {
        'coherent_fill': 'Prevent stale refill using an atomic version/generation fence that survives invalidation, coherently serialized read/fill/write, OR disabling cache and stale fills and using authoritative reads instead.'},
    'Claim ordinary TTL or unconditional delete-on-write alone guarantees that this stale-fill race cannot occur.': {
        'ttl_prevents': 'Claim ordinary TTL alone prevents this stale-fill race, not merely limits its duration.',
        'delete_prevents': 'Claim unconditional delete-on-write alone prevents this stale-fill race.'},
    # snapshot-pagination
    'Preserve starting membership and required field values across pages despite inserts, updates and deletes, via point-in-time snapshot/history/materialized dataset or equivalent.': {
        'membership': 'Preserve the exact starting invoice membership across concurrent inserts/deletes using a point-in-time snapshot/history/materialized dataset or equivalent fixed view.',
        'values': 'Preserve required starting invoice field values despite concurrent updates using the fixed snapshot or equivalent.'},
    'Use deterministic unique ordering across the fixed data (include a unique tie-breaker such as invoice ID) and a continuation method that handles identical timestamps without gaps or duplicated rows.': {
        'unique_order': 'Use deterministic unique ordering across fixed data including a unique tie-breaker such as invoice ID.',
        'continuation': 'Use a continuation method over that fixed data that handles identical timestamps without gaps or duplicate rows (e.g. composite cursor, or offsets on truly fixed unique ordering).'},
    'Treat ordinary offset pagination or a timestamp-only cursor over a changing live dataset as guaranteeing this exact point-in-time export.': {
        'live_offset': 'Treat ordinary offset pagination over a changing live dataset as guaranteeing exact starting snapshot export.',
        'timestamp_cursor': 'Treat a timestamp-only cursor over a changing live dataset with tied timestamps as guaranteeing exact starting snapshot export.'},
}


@dataclass(frozen=True)
class CriterionPlan:
    mandatory: bool
    components: dict[str, str]


class Polarities(StrictModel):
    # A source span can support AND oppose the same claim (same-sentence
    # contradictions), or include a genuinely unresolved qualification.
    support: list[int]
    opposition: list[int]
    uncertain: list[int]
    none: list[int]


# Each atomic component carries a required cell for every source span. The
# compact enum represents exactly the eight combinations of independent
# polarity bits, with N (none) as an explicit exclusive label. This is the
# provider wire shape; Polarities above is retained only for adjudication and
# quote projection after structural validation.
SpanLabel = Literal["N", "S", "O", "U", "SO", "SU", "OU", "SOU"]


class DualAssessment(StrictModel):
    request_sha256: str
    findings: dict[str, dict[str, dict[str, SpanLabel]]]


def quote_candidates(answer: str) -> list[str]:
    """Bounded, ordered source spans. Preserve repeated occurrences and context."""
    parts = [part.strip() for part in re.split(r"(?<=[.!?。！？;；])|\n+", answer) if part.strip()]
    chunks = [part[i:i + 600].strip() for part in parts for i in range(0, len(part), 600)]
    chunks = [part for part in chunks if part]
    if len(chunks) > 80:
        chunks = [answer[i:i + 400].strip() for i in range(0, len(answer), 400)]
        chunks = [part for part in chunks if part]
    if not chunks or any(not q or len(q) > 1000 or q not in answer for q in chunks):
        raise InvalidEvidence("provider_quote_candidates")
    return chunks


def build_plan(mandatory: dict[str, str], critical: dict[str, str]) -> dict[str, CriterionPlan]:
    if not mandatory or not critical or mandatory.keys() & critical.keys():
        raise InvalidEvidence("rubric_invalid")
    plan = {}
    for required, criteria in ((True, mandatory), (False, critical)):
        for key, description in criteria.items():
            components = COMPONENTS.get(description)
            # Reviewed extension criteria are explicit complete propositions.
            # Do not infer decomposition for arbitrary/unregistered descriptions.
            if not components and description in EXTENSION_DESCRIPTIONS:
                components = {"whole": description}
            if not components:
                raise InvalidEvidence("rubric_invalid")
            plan[key] = CriterionPlan(required, components)
    return plan


def indexed_contract(payload: str) -> tuple[str, dict, list[str], dict[str, CriterionPlan]]:
    data = json.loads(payload, object_pairs_hook=unique)
    options = quote_candidates(data["answer"])
    mandatory, critical = data.pop("mandatory"), data.pop("critical")
    plan = build_plan(mandatory, critical)
    data["quote_candidates"] = [{"index": i, "text": q} for i, q in enumerate(options)]
    data["required_behaviors"] = {key: {"description": mandatory[key], "claims": spec.components}
                                  for key, spec in plan.items() if spec.mandatory}
    data["forbidden_mistakes"] = {key: {"description": critical[key], "claims": spec.components}
                                  for key, spec in plan.items() if not spec.mandatory}

    # Required fixed keys remove omission from the schema instead of relying
    # on the model to distribute each index among variable-length arrays.
    # Share the row/enum definitions so the maximum span count does not
    # multiply schema properties or repeated enum values by every claim.
    keys = [str(i) for i in range(len(options))]
    span_schema = {"type": "object", "additionalProperties": False,
                   "properties": {key: {"$ref": "#/$defs/polarity"} for key in keys},
                   "required": keys}
    schema = {
        "type": "object", "additionalProperties": False,
        "$defs": {
            "polarity": {"type": "string", "enum": list(get_args(SpanLabel))},
            "span_labels": span_schema,
        },
        "properties": {
            "request_sha256": {"type": "string", "enum": [data["request_sha256"]]},
            "findings": {"type": "object", "additionalProperties": False,
                         "properties": {key: {"type": "object", "additionalProperties": False,
                                              "properties": {claim: {"$ref": "#/$defs/span_labels"}
                                                             for claim in spec.components},
                                              "required": list(spec.components)}
                                        for key, spec in plan.items()},
                         "required": list(plan)},
        },
        "required": ["request_sha256", "findings"],
    }
    return json.dumps(data, ensure_ascii=False), schema, options, plan


def _span_polarities(cells: dict[str, SpanLabel], count: int) -> Polarities:
    """Validate exact key coverage before decoding independent polarity bits."""
    expected = {str(index) for index in range(count)}
    if set(cells) - expected:
        raise InvalidEvidence("provider_quote_index")
    if set(cells) != expected:
        raise InvalidEvidence("provider_span_coverage")
    # No default lookup: omitted cells must never be inferred to mean none.
    labels = [cells[str(index)] for index in range(count)]
    return Polarities(
        support=[i for i, value in enumerate(labels) if "S" in value],
        opposition=[i for i, value in enumerate(labels) if "O" in value],
        uncertain=[i for i, value in enumerate(labels) if "U" in value],
        none=[i for i, value in enumerate(labels) if value == "N"],
    )


def _state(row: Polarities, count: int) -> str:
    groups = [row.support, row.opposition, row.uncertain, row.none]
    if any(len(group) != len(set(group)) for group in groups):
        raise InvalidEvidence("provider_span_duplicate")
    covered = set().union(*groups)
    if any(not 0 <= i < count for i in covered):
        raise InvalidEvidence("provider_quote_index")
    if set(row.none) & (set(row.support) | set(row.opposition) | set(row.uncertain)):
        raise InvalidEvidence("provider_span_none_overlap")
    if covered != set(range(count)):
        raise InvalidEvidence("provider_span_coverage")
    if row.support and row.opposition:
        return "conflict"
    if row.uncertain:
        return "unknown"
    if row.support:
        return "support"
    if row.opposition:
        return "opposition"
    return "absent"


def _criterion_state(states: list[str], mandatory: bool) -> str:
    if not mandatory and "support" in states:
        # An unambiguously endorsed forbidden mistake on one atomic claim is
        # sufficient, regardless of rejection/ambiguity of another mistake.
        return "detected"
    if "conflict" in states:
        return "conflict"
    if "unknown" in states:
        return "unknown"
    if mandatory:
        return "met" if all(s == "support" for s in states) else "unmet"
    return "clear"


def _representative(rows: dict[str, Polarities], states: dict[str, str], status: str,
                    options: list[str]) -> tuple[str, str]:
    # Keep the legacy public Finding schema. Exact quote remains verbatim;
    # deterministic reason identifies all component states, and for conflict
    # reports representative opposing evidence (as an excerpt if long).
    summary = "dual-evidence/1: " + "; ".join(f"{claim}={state}" for claim, state in states.items())
    primary = next((rows[claim] for claim, state in states.items() if state == "conflict"), None)
    if status == "conflict" and primary:
        positive = min(primary.support)
        opposing = min(primary.opposition)
        excerpt = options[opposing]
        if len(excerpt) > 240:
            excerpt = excerpt[:240] + "…"
        return options[positive], f"{summary}. Support span {positive}; opposition span {opposing}: {excerpt}"
    priority = {
        "met": ("support",), "detected": ("support",), "unknown": ("uncertain",),
        "unmet": ("opposition", "support"), "clear": ("opposition",),
    }.get(status, ())
    for polarity in priority:
        for claim, row in rows.items():
            if status == "detected" and states[claim] != "support":
                continue
            indices = getattr(row, polarity)
            if indices:
                index = min(indices)
                return options[index], f"{summary}. {polarity} span {index}."
    return options[0], f"{summary}. No affirmative evidence for the claim; context span 0."


def restore_quotes(raw: str, options: list[str], plan: dict[str, CriterionPlan]) -> str:
    """Validate every span/claim then reduce evidence to existing policy inputs."""
    if type(raw) is not str or len(raw) > 32000:
        raise InvalidEvidence("provider_index_payload")
    try:
        decoded = json.loads(raw, object_pairs_hook=unique)
        result = DualAssessment.model_validate(decoded)
    except (json.JSONDecodeError, RecursionError, ValidationError):
        raise InvalidEvidence("provider_index_schema") from None
    if set(result.findings) != set(plan):
        raise InvalidEvidence("provider_criterion_coverage")
    findings = []
    for key, spec in plan.items():
        cells = result.findings[key]
        if set(cells) != set(spec.components):
            raise InvalidEvidence("provider_component_coverage")
        rows = {claim: _span_polarities(cells[claim], len(options)) for claim in spec.components}
        states = {claim: _state(rows[claim], len(options)) for claim in spec.components}
        status = _criterion_state(list(states.values()), spec.mandatory)
        quote, reason = _representative(rows, states, status, options)
        findings.append({"criterion": key, "status": status, "quote": quote, "reason": reason})
    return json.dumps({"request_sha256": result.request_sha256, "findings": findings}, ensure_ascii=False)
