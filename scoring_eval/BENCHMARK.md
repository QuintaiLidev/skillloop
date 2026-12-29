# GraderEval v0.2

Run at SkillLoop e39080ea5326a591d97a204f9a15f168d87fd8a9 from the repository root with requirements-dev.txt installed in a clean Python 3.11+ environment. No credentials are needed. Read PROTOCOL.md for the predeclared split and gates. README.md describes the frozen original command. Use the versioned interface below for both suites, especially for external data.

```sh
python -m pytest -q tests/test_answer_arena_api.py tests/test_answer_arena_service.py scoring_eval
python -m scoring_eval.benchmark --suite v0.1 --output historical.json
echo $?
python -m scoring_eval.benchmark --suite v0.2 --output extension.json
echo $?
```

Choose new paths for every run. The legacy command remains available as python -m scoring_eval.run. The versioned command checks the original runner, protocol, selected dataset and three production source files against SHA-256 pins (LF-normalized). For a full base check compare git rev-parse HEAD to the named commit and run git diff HEAD -- app. The base field identifies the target revision. The pins alone do not verify a whole checkout.

## Interpretation

The CLI mounts the production scoring router with an in-memory repository, validates requests and calls AnswerArenaService in rule mode. It reuses the frozen runner and metric implementation. The local run uses no captured predictions. Rule inputs contain synthetic card content and answer text only. Source local-rule means the route executed in-process. The UI, database, application startup and AI provider are outside this run.

For a scoring invocation require a new file, matching printed SHA-256 and run ID, expected suite binding and expected source. Exit 0 is a measured PASS. Exit 1 with a complete report is a measured FAIL. Exit 2 indicates invalid evidence, arguments or a handled execution error. Never interpret missing output or an unexpected exception as a grade. An existing output is left untouched on rejection. The issuance command below is input preparation only.

- quality at the root is the decision. pooled_within_version gives the same metrics over only the selected dataset and includes every case, rationale and observed band. Its descriptive quality cannot override a failing split.
- splits and groups use [numerator, denominator] for agreement and ordered. Each question has two weak and two strong answers, so false_high and false_low each have a denominator of twice the number of questions. failed_pairs are expected higher then lower. matched gives strong then wrong, lengths, totals and signed difference. Historical pairs were never length-matched. Its empty matched map means unavailable.
- evidence includes every actual API response and corresponding input. evidence_sha256 covers canonical JSON of that payload, including capture_id. Repeated runs have different IDs and hashes. Compare the rows and metrics for reproducibility. The JSON contains synthetic examples only.

## Authorized future capture

```sh
python -m scoring_eval.benchmark --suite v0.2 --issue --output ticket.json
# An authorized collector supplies capture.json separately.
python -m scoring_eval.benchmark --suite v0.2 --ticket ticket.json --capture capture.json --output evaluated.json
```

The same flow supports v0.1 with its own ticket. Use one fresh ticket per provider, model and depth. Tickets expire after 24 hours. A successful evaluation including a measured FAIL creates an exclusive nonce.used file beside the ticket. Keep the directory and receipt intact. A write failure after receipt creation requires a new ticket. The directory is local bookkeeping, not a global replay database.

The ticket exports binding, inputs, issued_at and nonce. For each input collect a full serialized AnswerScoreResponse, including optional fields with their serialized defaults, for that exact card and answer. Record the association at collection time. Supply rows with exactly id, input and response. Use the real model identifier, provider openai or openrouter and explicit mode ai_quick or ai_deep. This packaging example performs no model calls.

```python
from pathlib import Path
from scoring_eval.benchmark import canonical, parse, seal

ticket = parse(Path("ticket.json").read_bytes())
# rows, provider, model and mode come from the authorized collection.
payload = dict(dataset_sha256=ticket["binding"]["dataset_sha256"],
               capture_id=ticket["nonce"], provider=provider, model=model,
               mode=mode, rows=rows)
with Path("capture.json").open("xb") as out:
    out.write(canonical(seal(ticket, payload)))
```

The envelope binds the complete ticket and payload with canonical SHA-256 checksums. Malformed or partial responses, duplicate keys and cases, stale tickets, different inputs or altered sealed content are rejected. The AI adapter may already have normalized malformed upstream responses. Preserve raw provider logs separately if authorized. A person who rewrites IDs, copies a receipt-free directory or recomputes checksums can misrepresent provenance. The evaluator has no trusted upstream identity or signed timestamps. All imports remain external-unverified. Never use fixture PASS as model evidence.

No scoring thresholds or labels were fitted to these results. The 40 synthetic answers across two distinct benchmarks support targeted error analysis only. A tie under a controlled contrast is an observation about those answers. It does not establish what the model understands or demonstrate a causal effect of length.
