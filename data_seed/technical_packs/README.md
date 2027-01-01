# Reviewed technical packs, schema v1

One JSON file per independently versioned pack, named with lowercase letters/digits,
underscores or hyphens. Versions of existing question IDs cannot be overwritten;
introduce a new seed/versioned question ID when its content or rubric changes. Each
question must bind to the SHA-256 of exactly one checked-in `cards_seed_*.json`
card's canonical `KnowledgeCardCreate.model_validate(card).model_dump(mode="json")`
using `app.services.technical.policy.digest`. Declare a new role once with
`roles: {"role_id":"Display Label"}`; otherwise use `roles: {}`. A new career
can opt into exactly the six frozen cross-role foundational cards with
`roles: {"role_id":{"label":"Display Label","extends":["general"]}}`.
No other inheritance or transitive role extension is permitted. Question
`roles` lists declared or existing role IDs. Criteria require nonempty
`mandatory` and `critical` dictionaries with separate IDs.

Example shape (digest below is illustrative, not valid seed binding):

    {"schema_version":1,"roles":{"role_example":"Example"},"questions":[{"question_id":"checked-example","card_sha256":"<actual 64 lowercase hex>","revision":"1","roles":["role_example"],"mandatory":{"requirement":"Explain what must happen."},"critical":{"harm":"Recommend unsafe action."}}]}

Manifests cannot choose arbitrary paths, overwrite known question IDs/role labels
or reuse a bound digest. All extensions load atomically; malformed data stops
catalog initialization. Only reviewed repository assets are accepted. This is not
a public runtime upload mechanism or multi-user support. Seed import remains a
separate explicit database operation; existing rows are never modified by catalog
loading. Existing built-in questions preserve their IDs/digests/role eligibility.
