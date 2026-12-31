# Counterproof gate (offline prototype)

Baseline: PR #13 at 86c1ebf9af0b2b09cb7b441978a7fbbc3dc7ceb7. This
experiment does not alter the default or the existing scoring policy. Set
SKILLLOOP_TECHNICAL_COUNTERPROOF_ENABLED=true only in isolated evaluation.
SKILLLOOP_TECHNICAL_COUNTERPROOF_MODEL optionally overrides the technical
assessment model, on the same configured backend. Distinct model selection is
possible but the default uses the same model in two separate requests.

The second request is blind to the first assessment. It sees the unchanged
question, rubric and complete answer, plus source spans. It attempts to falsify
a prospective PASS using a different prompt and criterion-level state contract.
The deterministic gate accepts PASS only when every verifier criterion is OK;
any disagreement/uncertainty yields INCONCLUSIVE with first and second views,
including verbatim source spans and a separately bound verification digest.
Missing/malformed/badly bound/provider-failed results yield the existing
502/503/504 no-grade response; they never fall back to the first PASS.

Only prospective PASS incurs one extra call (2048 completion-token cap, no
retry, existing timeout per call). Non-PASS never incurs a second call and
cannot be promoted. Maximum nominal read timeout may increase by one configured
provider timeout; completion cap does not bound hidden costs, total request
latency or provider billing. Configure only after validating model, cost, and
service time budget. The option is off by default; no model API is called by
this prototype's tests. No change to practice history, mastery state or cards.

A successful counterproof protocol is not an independently certified grade.
Both fresh calls may misread the same contradiction, even with separate models.
A synthetic dual false-PASS test demonstrates that residual semantic risk.
Mocks establish policy/transport behavior, not model competence. Held-out live
evaluation is necessary before considering rollout.

The options endpoint announces the opt-in capability. The browser requires a
bound verification report for a PASS when this capability was announced and
shows the first opinion separately from the veto. The client uses a 90-second
wait cap only when the capability is enabled (otherwise 45 seconds); this is
not a guarantee of server-side cancellation or total wall-clock latency.
