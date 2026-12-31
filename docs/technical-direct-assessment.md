# Criterion-level first assessment (isolated evaluation)
R5 real responses showed two false refusals despite the counterproof gate:
a correct rejection of a new payment key was assigned opposition to replaying
the same key; a correct rejection of summing a joined SQL rowset was assigned
opposition to fanout avoidance. These are semantic category/polarity errors,
not malformed evidence. A PASS-only veto cannot rescue false non-PASS results.

A new opt-in first-stage adapter evaluates each full rubric criterion and actual
endorsed behavior, with required and forbidden criteria interpreted explicitly.
It uses the independently validated criterion-state/index envelope; it does
not ask for all pairwise atom/span polarity labels. Its binding namespace and
prompt are different from the blind adversarial verifier. Mandatory/forbidden
states map deterministically to the existing public assessment statuses. Quotes
are exact source spans. Any structurally invalid response is still a no-result.
The original adapter and presentation workflow remain the default.

Enable only with SKILLLOOP_TECHNICAL_DIRECT_ASSESSMENT=true. In the isolated
test use the GPT-5.4 Mini first reviewer and Gemini 3 Flash verifier, independently
configured with SKILLLOOP_TECHNICAL_COUNTERPROOF_ENABLED=true. The verifier
remains blinded to the first result, only prospective PASS adds the second
request. It can veto but cannot make a failed assessment PASS. A real held-out
validation must measure both false PASS and false holds. No guarantee about
semantic accuracy or a production release is implied by mock tests.

For a production installation that uses rule-based presentation coaching, enable
SKILLLOOP_TECHNICAL_AI_INDEPENDENT=true together with the separate technical
feature flags and a configured provider key. Do not set the legacy global
AI_SCORE_PROVIDER to ai merely to enable technical assessment. It remains
rule-based, so prior presentation behavior and costs are preserved.
