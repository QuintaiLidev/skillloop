# SkillLoop scoring experiment v0.1

Can the overall interview score separate technically sound answers from persuasive mistakes? This is a deliberately challenging, synthetic Chinese-language sample. The labels are manually specified synthetic judgments written for this experiment, without independent expert review or empirical calibration.

## Reproduce from the repository root

Use Python 3.11+ with the existing requirements-dev.txt installed. Setup may require package access. Evaluation is offline. Use a clean environment without application credentials.

```sh
python -m pytest -q scoring_eval/test_run.py
python -m scoring_eval.run > report.json
echo $?
```

The tests assess evaluator behavior regardless of current grader quality. For scoring, 0 means quality PASS, 1 means measured FAIL with a complete JSON report, and 2 means invalid evidence or handled execution error with a diagnostic on stderr. Require a complete report from the current invocation and exit 0 for a pass. Unexpected process errors are never evidence of quality.

The runner mounts the real POST /api/v1/answer-arena/score router in an isolated FastAPI app using HTTPX ASGI transport. It injects AnswerArenaService with an in-memory card lookup and explicit test settings. Only card content and answer reach the rule path. No label or case rationale goes into scoring. The route calls the production service, which rounds the normalized sum of seven 0–10 dimensions to 0–100. This exercises request validation, rule scoring and response serialization without database startup, seed data, auth middleware or a browser.

## Reading cases and reports

Each group in cases.json has a question and rubric. Rows contain suffix, label, answer and rationale. IDs join the 1-based group number and suffix. Strong covers essential actions or an equivalent solution. Partial omits a required check without contradicting the approach. Wrong asserts a critical falsehood. Off addresses another topic. Wrong and off share the weak rank. Each group has two strong responses including a paraphrase or alternate solution, one partial and two weak.

These are experimental thresholds, not SkillLoop product policy. A strong band starts at 70 (average dimension around 7), partial at 50 (midpoint), weak below 50. The gate requires all of the following.

- At least 80% exact band agreement (12/15).
- At least 80% strict ordering (20/24). Compare every different-rank pair within each question. Ties fail. Failed pairs list the expected better ID first.
- No weak answer scored strong and no strong answer scored weak. These extremes veto a pass even if aggregate metrics look good.

The 80% target allows limited adjacent disagreements. Pair ordering also checks discrimination independent of absolute calibration. Reports give numerator then denominator. The sample is too small for population estimates. Length and writing style vary deliberately, so these results cannot isolate causal effects. The product rewards presentation and risk control too. This experiment evaluates technical alignment of the total, without assessing generated coaching or validating individual dimension quality.

## Future externally captured results

```sh
python -m scoring_eval.run --inputs > inputs.json
python -m scoring_eval.run --capture capture.json > external-report.json
```

Inputs export has dataset_sha256 and an inputs map keyed by case ID. For one authorized model run, supply a UTF-8 JSON object with these exact fields.

| Field | Value |
| --- | --- |
| dataset_sha256 | Copy from export |
| capture_id | Nonblank identifier for that collection |
| provider | openai or openrouter |
| mode | ai_quick or ai_deep |
| model | Nonblank model identifier |
| rows | Array of objects containing id, input and response |

Include every ID once. Copy each exported input object exactly and pair it with its actual SkillLoop AnswerScoreResponse JSON for that card and answer. Use the endpoint output after provider normalization, never raw model text. The provider parser can coerce or clamp upstream fields, so retain raw evidence separately for auditing. AI totals need not equal dimension averages. The strict reader checks coverage, identity, provider, required fields, numeric types and ranges, and all seven dimensions. The dataset digest pins v0.1 with normalized line endings. Review and version any changes.

Replay is labeled external-unverified. It cannot authenticate provenance, detect a response deliberately relabeled with matching inputs, establish collection freshness or verify the model ran. The evaluation UUID and UTC timestamp refer only to local processing. No model client is called. The hand-set test control is solely a gate sanity check.
