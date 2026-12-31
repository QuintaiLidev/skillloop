# Career question packs v1 (offline candidate)

These additions are fictionally authored, general-purpose learning questions.
They contain no employer-specific materials, personal profile, résumé, or private
experience. The existing SDET seed and the pre-existing version-1 technical
rubrics retain their bindings. The integrated technical assessor keeps policy
0.2 and the existing result schema. Its provider protocol now requires
per-claim support, opposition, uncertainty and absence for every source span.
The server derives criterion states from these claims. A provider that omits
a contradiction by mislabeling a span can still cause a false pass.

Technical scoring remains off by default. The browser checks the returned
request digest against the card, rubric and submitted answer using Web Crypto
on HTTPS or localhost. If that check is unavailable, the technical controls
stay disabled and the presentation score remains available.

## Three layers

| Layer | v1 content | Access |
|---|---|---|
| Common, transferable | 6 cards: weighted rates and mix, purpose-limited sharing, deadline/scope, evidence reconciliation, controlled experiment, conditional commitment | General, SDET, Backend |
| Role-specific | 6 new Backend cards: recoverable event publication, expand/contract migration, tenant authorization, bounded backlog, cache refill race, point-in-time pagination; retain existing SDET bank and both legacy shared/specific rubrics | Backend for the six new Backend cards |
| Goal-based | Four curated, explicit goals: decision quality, collaboration, safe delivery and reliability; filters candidates by role | Read-only recommendations, independent of score |

Existing SDET: 36 seed cards; the technical catalog currently pins 6 of those
across both roles (4 SDET-eligible, 4 Backend-eligible, with 2 overlapping).
With this candidate the catalog has 18 distinct technical question/rubric
bindings: 6 General, 10 SDET-eligible and 16 Backend-eligible. This does not
mean the remaining historical cards have semantic rubrics. The new common
layer works beyond SDET/QA; the General profile demonstrates role neutrality,
not comprehensive coverage of every profession.

## Versioned content

- `data_seed/cards_seed_career_common_v1.json` — source `career-common-v1`.
- `data_seed/cards_seed_career_backend_v1.json` — source `career-backend-v1`.
- Each new card has exactly one self-describing `rubric:<question-id>@1` tag.
  The server still requires the canonical card fingerprint, active state,
  role eligibility and exact revision. Tags alone do not confer eligibility.
- The existing seed format is used unchanged (`KnowledgeCardCreate`).
- Each technical rubric contains two specific required behaviors, including
  valid alternatives when applicable, and one explicit critical mistake.
  Answer text, role/job title, or communication style cannot change the
  existing technical verdict policy. This does not guarantee a model will
  extract accurate semantic findings from a free-form answer.
- `app/services/technical/goals.py::recommend_v1(role, goal)` returns ordered,
  eligible `(question_id, revision)` records, with no personal history or
  database reads/writes. Unknown role/goal or unexpected catalog revision is
  rejected. These are candidates only. Callers must resolve an active,
  exact-matching card through the usual catalog binding before assessment.
  No recommendation UI or progress-adaptation integration is shipped here.

## Intended import procedure (not performed remotely)

Both seed files are **opt-in**, not included in startup seeding. Validate
without network access using the existing importer:

```sh
python scripts/import_seed_cards.py data_seed/cards_seed_career_common_v1.json --dry-run
python scripts/import_seed_cards.py data_seed/cards_seed_career_backend_v1.json --dry-run
```

Do not use `--execute` until the owner approves the deployment/import boundary,
the technical provider is accepted on a staging environment, and a data backup
and explicit source-level import plan exist.

New normalized titles/questions are statically checked against each other
and all existing seed files. The importer also rejects a source already
present (including inactive cards), and the existing database/service guards
reject duplicate source/category/title identities. This is not global semantic
duplicate detection; the same question under a deliberately different source
or title is still possible. The existing remote importer is not transactional
across its source-check and bulk-write network calls; preserve serial imports
and reconcile any partial import before retrying. Never delete progress or
history simply to retry an import.

## Scope of evidence

`tests/test_career_packs_v1.py` checks schema, content fingerprints and
revision gating, seed order/PK independence, existing technical bindings,
local additive import, duplicate rejection, role-invariant assessment
payload, authored synthetic assessment controls, and deterministic goal
selection. It also tests the actual technical API in process with an injected
assessor and temporary SQLite. The authored answers explicitly label correct,
alternate, partial and critically incorrect examples: those are offline
control labels, not observed live model judgments.

No paid provider calls, external web service, production data, migrations,
deployment, auto-import, or scoring-policy changes are part of this candidate.
Semantic model accuracy and live UI acceptance remain separate gates.
