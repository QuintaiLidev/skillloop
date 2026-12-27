"""Versioned offline benchmark. See BENCHMARK.md for capture and replay."""
import argparse
import asyncio
import hashlib
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from uuid import UUID, uuid4

import httpx

from scoring_eval import run

ROOT = Path(__file__).resolve().parent
EXTENSION = "e85e181c56e5e6ee8a9c316e194e61fb63a96d82198db3a10e66841a75563dae"
PROTOCOL = "8468d5fb9994e685586fda1fb0a4b7fd744e236421cafd1af6ac03c52da6945a"
BASE = "e39080ea5326a591d97a204f9a15f168d87fd8a9"
PINS = {
    "scoring_eval/run.py": "60b684297e9162531de694f26fe1d749b646f3994f9af1ef68a8486743dc0c2b",
    "scoring_eval/PROTOCOL.md": PROTOCOL,
    "app/api/answer_arena.py": "e931e2bab31cabdbb3b90460fa11950e30dd5b0d73070dd27d9162cdec0d09e4",
    "app/services/answer_arena.py": "3b58b848e3d36e0a2178d19b14dccc3e67fabfce5cd564c095b340bd63562ccd",
    "app/schemas/answer_arena.py": "fa55f780c6bd69702a5fbe25205a2de193527b2c14f9c1a73de75b5c5c103502",
}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def canonical(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()


def parse(raw):
    obj = json.loads(raw.decode("utf8"), object_pairs_hook=run.unique)
    require(type(obj) is dict, "object required")
    canonical(obj)
    return obj


def pinned(path, expected):
    raw = path.read_bytes().replace(b"\r\n", b"\n")
    require(digest(raw) == expected, f"pin mismatch: {path.name}")
    return raw


def load_suite(version):
    for name, expected in PINS.items():
        pinned(ROOT.parent / name, expected)
    if version == "v0.1":
        inputs, labels = run.dataset()
        groups = {str(n): ("historical", None) for n in range(1, 4)}
        dataset_hash, rubric = run.VERSION, "v0.1-original"
    else:
        require(version == "v0.2", "unknown version")
        data = parse(pinned(ROOT / "extension.json", EXTENSION))
        dataset_hash, rubric = EXTENSION, data["rubric"]
        inputs, labels, groups = {}, {}, {}
        for n, group in enumerate(data["groups"], 101):
            prefix = f"v02-{group['id']}-"
            groups[prefix] = (group["split"], [prefix + k for k in group["pair"]])
            card = dict(id=n, title=group["id"], category=group["category"],
                        question=group["question"], core_knowledge=group["rubric"],
                        reference_answer=group["rubric"], tags=[])
            for suffix, label, answer, reason in group["cases"]:
                key = prefix + suffix
                request = run.AnswerScoreRequest(card_id=n, user_answer=answer)
                inputs[key] = dict(card=card, user_answer=request.user_answer)
                labels[key] = label, reason
    binding = dict(version=version, dataset_sha256=dataset_hash, rubric=rubric,
                   protocol_sha256=PROTOCOL, inputs_sha256=digest(canonical(inputs)))
    return binding, inputs, labels, groups


def measure(scores, labels, groups, inputs):
    def subset(prefixes):
        selected = {k: v for k, v in labels.items() if k[:-1] in prefixes}
        return run.evaluate({k: scores[k] for k in selected}, selected)

    require(scores.keys() == labels.keys() == inputs.keys(), "coverage mismatch")
    require({k[:-1] for k in scores} == groups.keys(), "group mismatch")
    overall = subset(groups)
    by_group, splits, contrasts = {}, {}, {}
    for prefix, (split, pair) in groups.items():
        metrics = subset([prefix])
        del metrics["cases"]
        by_group[prefix] = dict(split=split, **metrics)
        splits.setdefault(split, []).append(prefix)
        if pair:
            good, bad = pair
            texts = [inputs[k]["user_answer"].strip() for k in pair]
            require(labels[good][0] == "strong" and labels[bad][0] == "wrong"
                    and len(texts[0]) == len(texts[1])
                    and texts[0].count("。") == texts[1].count("。"), "invalid contrast")
            contrasts[prefix] = dict(ids=pair, lengths=list(map(len, texts)),
                                     scores=[scores[good], scores[bad]],
                                     delta=scores[good] - scores[bad])
    by_split = {}
    for split, prefixes in splits.items():
        metrics = subset(prefixes)
        del metrics["cases"]
        deltas = [contrasts[p]["delta"] for p in prefixes if p in contrasts]
        by_split[split] = dict(groups=prefixes, wins=sum(x > 0 for x in deltas),
                               ties=deltas.count(0), losses=sum(x < 0 for x in deltas), **metrics)
    gate = "PASS" if all(m["quality"] == "PASS" for m in by_split.values()) else "FAIL"
    return dict(quality=gate, pooled_within_version=overall, splits=by_split,
                groups=by_group, matched=contrasts)


def validate(payload, inputs, external):
    # Reuse the original strict response models. Version is checked separately
    # against the selected suite, never inferred from the supplied rows.
    capture = run.Capture.model_validate(payload)
    if external:
        require(capture.provider in ("openai", "openrouter")
                and capture.mode in ("ai_quick", "ai_deep"), "bad provider or depth")
    else:
        require((capture.provider, capture.mode, capture.model) == ("rule",) * 3, "bad rule source")
    scores = {}
    for row in capture.rows:
        require(row.id in inputs and row.id not in scores, "unknown or duplicate row")
        require(canonical(row.input) == canonical(inputs[row.id]), "input mismatch")
        result = row.response
        require(result.model_fields_set == set(run.Response.model_fields), "incomplete API output")
        dim = result.dimension_scores
        require(result.provider == capture.provider and set(dim) == set(run.ANSWER_SCORE_DIMENSIONS)
                and all(0 <= value <= 10 for value in dim.values()), "invalid dimensions/provider")
        if not external:
            require(result.total_score == round(sum(dim.values()) / 70 * 100), "bad rule total")
        scores[row.id] = result.total_score
    require(scores.keys() == inputs.keys(), "incomplete evidence")
    return scores


def now():
    return datetime.now(timezone.utc)


def issue(binding, inputs):
    return dict(binding=binding, inputs=inputs, nonce=str(uuid4()), issued_at=now().isoformat())


def check_ticket(ticket, binding, inputs):
    require(set(ticket) == {"binding", "inputs", "nonce", "issued_at"}
            and canonical(ticket["binding"]) == canonical(binding)
            and canonical(ticket["inputs"]) == canonical(inputs), "wrong ticket or suite")
    require(isinstance(ticket["nonce"], str) and UUID(ticket["nonce"]).version == 4, "invalid nonce")
    age = (now() - datetime.fromisoformat(ticket["issued_at"])).total_seconds()
    require(0 <= age <= 86400, "expired or future ticket")


def seal(ticket, payload):
    """Collector-side checksum of the ticket, response associations and metadata."""
    return dict(ticket_sha256=digest(canonical(ticket)), payload=payload,
                payload_sha256=digest(canonical(payload)))


def score(binding, inputs, labels, groups, *, ticket=None, capture=None):
    run_id = str(uuid4())
    external = ticket is not None
    if external:
        check_ticket(ticket, binding, inputs)
        require(set(capture) == {"ticket_sha256", "payload", "payload_sha256"}
                and capture["ticket_sha256"] == digest(canonical(ticket)), "ticket mismatch")
        payload = capture["payload"]
        require(capture["payload_sha256"] == digest(canonical(payload)), "capture changed")
        require(type(payload) is dict and payload.get("capture_id") == ticket["nonce"],
                "wrong collection ID")
    else:
        payload = dict(dataset_sha256=binding["dataset_sha256"], capture_id=run_id,
                       model="rule", mode="rule", provider="rule",
                       rows=asyncio.run(run.rule_outputs(inputs)))
    require(payload.get("dataset_sha256") == binding["dataset_sha256"], "dataset mismatch")
    scores = validate(payload, inputs, external)
    return dict(run_id=run_id, evaluated_at=now().isoformat(), base=BASE,
                source="external-unverified" if external else "local-rule", live_llm_run=False,
                binding=binding, pinned_files=PINS, runner_sha256=digest(Path(__file__).read_bytes()),
                evidence_sha256=digest(canonical(payload)), evidence=payload,
                ticket_sha256=capture["ticket_sha256"] if external else None,
                **measure(scores, labels, groups, inputs))


def write_new(path, obj):
    raw = (json.dumps(obj, ensure_ascii=False, indent=2, allow_nan=False) + "\n").encode()
    with path.open("xb") as handle:
        handle.write(raw)
    print(f"{path} sha256={digest(raw)}")


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("--suite", choices=["v0.1", "v0.2"], required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--issue", action="store_true")
    parser.add_argument("--ticket", type=Path)
    parser.add_argument("--capture", type=Path)
    args = parser.parse_args(argv)
    try:
        require(bool(args.ticket) == bool(args.capture) and not (args.issue and args.ticket),
                "supply both ticket and capture, or neither")
        require(not args.output.exists(), "use a fresh output path")
        suite = load_suite(args.suite)
        if args.issue:
            ticket = issue(*suite[:2])
            write_new(args.output, ticket)
            print("INPUTS ONLY", digest(canonical(ticket)))
            return 0
        if args.ticket:
            ticket = parse(args.ticket.read_bytes())
            capture = parse(args.capture.read_bytes())
            report = score(*suite, ticket=ticket, capture=capture)
            # Exclusive creation prevents two replays in the same ticket directory.
            receipt = args.ticket.parent / (ticket["nonce"] + ".used")
            with receipt.open("x") as handle:
                handle.write(report["run_id"])
        else:
            report = score(*suite)
        write_new(args.output, report)
        print(report["run_id"], report["source"], report["quality"])
        return 0 if report["quality"] == "PASS" else 1
    except (ValueError, TypeError, AttributeError, OverflowError, OSError, RuntimeError, httpx.HTTPError) as exc:
        print("INVALID", type(exc).__name__, str(exc).partition("\n")[0][:160], file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
