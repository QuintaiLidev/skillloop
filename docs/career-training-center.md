# Career training center and reviewed occupation packs

## User workflow

Open the normal SkillLoop homepage, select **职业训练中心 · 自主选题**, then choose role, topic/category and an active question. This mode is intentionally separate from the spaced-review queue. It can show the reference answer and run technical assessment, but does not record a review attempt, apply a rating, edit a card or change mastery. Return to **今日复习** to continue ordinary study. Technical scoring is separate from expression coaching.

Only active database cards whose canonical content matches a registered rubric appear. A shipped seed or rubric file is not proof that a card was imported. Import is an explicit administrative operation; no new data is auto-imported by this feature.

## Reviewed catalog

- 18 legacy question/rubric identities retained.
- 29 additional rubrics for already shipped SDET engineering questions; no modifications to those seed cards. 35 of the 36 engineering cards now bind a professional rubric; 33 are SDET eligible, with 2 backend-only and 1 expression-only.
- 16 new dedicated backend questions, in addition to the previous 6 (22 total dedicated).
- 10 new Product Manager pilot questions, plus access to 6 existing common questions through the data-only role inheritance.
- 73 unique bound cards if all shipped seed packs are imported. Role-eligible counts overlap: General 6, SDET 39, Backend 32, Product Manager 16.

New packs are validated as repository-controlled JSON. They cannot override existing role/pack labels or fingerprints, register duplicate identities, or point at arbitrary files. See [manifest contract](../data_seed/technical_packs/README.md). The training endpoint returns title/metadata only, not reference answers or unbound question content. The app is still single-user; custom public upload, per-user learning-history isolation, and adaptive personalization are not implemented.

## Evidence boundaries

220 authored response controls cover 55 new rubrics (two valid answers, one partial, one dangerous answer per rubric). These are reviewed synthetic examples. Controlled assessor API and browser tests demonstrate routing, data integrity and deterministic behavior, not real model accuracy. A real-provider, isolated acceptance gate is required before promoting the new rubrics and importing the 26 new questions to production. No production seed import, credentials, or automated paid calls are bundled into app startup.
