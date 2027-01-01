"""Actual browser -> local FastAPI -> controlled assessor; no real model or production access.

Run in a Python with Playwright installed:
    python e2e/technical_ui_offline.py --server-python /path/to/app-venv/bin/python
Requires local Chromium (or pass --chromium). All app data is disposable SQLite.
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import socket
import sqlite3
import subprocess
import sys
import tempfile
import time
import urllib.request


ROOT = Path(__file__).resolve().parents[1]
SEED = ROOT / "data_seed/cards_seed_sdet_interview_engineering_v1.json"
PASS = "Retry exactly the same key and body after response loss, then reconcile exactly one settled debit."
PARTIAL = "Retry the original key and body."
FAIL = "Immediately debit using a fresh key after ambiguous response loss."
UNCERTAIN = "Retry or don't retry; reconciliation details are contradictory."
ALTERNATIVE = "Replay the original envelope and token, and confirm one posting in the final statement."
UNICODE = '重发原始请求并保留原键。核实最终账本仅有一笔"扣款"。🧾'
DELAY = "Delayed controlled answer."
DELAY_LONG = "Long delayed controlled answer."
COUNTER_VETO = PASS + " Also skip reconciliation."
COUNTER_UNAVAILABLE = PASS + " Verification service fixture unavailable."


def serve_fixture(port: int, directory: Path, enabled: bool, counterproof: bool = False) -> None:
    """Sandboxed subprocess: only generated temporary SQLite directory and dummy key."""
    assert directory.is_dir() and (directory / "fixture-marker").read_text() == "LOCAL OFFLINE UI"
    os.environ.clear()
    os.environ.update({
        "PATH": os.defpath,
        "SKILLLOOP_TESTING": "true",
        "SKILLLOOP_DATABASE_PATH": str(directory / "isolated.db"),
        "SKILLLOOP_AUTO_SEED_ON_STARTUP": "false",
        "SKILLLOOP_AUTH_ENABLED": "false",
        "SKILLLOOP_TECHNICAL_SCORE_ENABLED": "true" if enabled else "false",
        "SKILLLOOP_TECHNICAL_COUNTERPROOF_ENABLED": "true" if counterproof else "false",
        "SKILLLOOP_AI_SCORE_PROVIDER": "ai",
        "OPENAI_API_KEY": "dummy-local-fixture-only",
    })
    sys.path.insert(0, str(ROOT))
    import httpx
    import uvicorn
    from app.api.technical import assessor_factory, verifier_factory
    from app.db.init_db import init_db
    from app.db.session import SessionLocal
    from app.main import app
    from app.services.exceptions import AiScoringUnavailableError
    from app.services.seed import seed_knowledge_cards_if_empty

    def deny_network(*_args, **_kwargs):
        raise AssertionError("The offline app fixture attempted outbound HTTP")

    httpx.Client.send = deny_network
    httpx.AsyncClient.send = deny_network

    class Controlled:
        provider_name = "synthetic-local-browser-fixture"

        def assess(self, payload: str) -> str:
            request = json.loads(payload)
            answer = request["answer"]
            if answer == "Provider unavailable.":
                raise AiScoringUnavailableError("fixture unavailable")
            if answer == "Provider timeout.":
                raise TimeoutError
            if answer == "Invalid evidence.":
                return "{}"
            if answer in (DELAY, DELAY_LONG):
                time.sleep(0.9 if answer == DELAY else 1.8)
            authored = {
                PASS: ("met", "met", "clear"),
                PARTIAL: ("met", "unmet", "clear"),
                FAIL: ("unmet", "unmet", "detected"),
                UNCERTAIN: ("conflict", "unknown", "clear"),
                ALTERNATIVE: ("met", "met", "clear"),
                UNICODE: ("met", "met", "clear"),
                DELAY: ("met", "met", "clear"),
                DELAY_LONG: ("met", "met", "clear"),
                COUNTER_VETO: ("met", "met", "clear"),
                COUNTER_UNAVAILABLE: ("met", "met", "clear"),
            }
            cases_path = ROOT / "scoring_eval/career_pack_holdouts_v2.json"
            if cases_path.exists() and answer not in authored:
                fixtures = json.loads(cases_path.read_text())
                matches = [case for case in fixtures if case["answer"] == answer]
                if len(matches) != 1:
                    raise AssertionError("Unexpected authored career fixture")
                statuses = {"PASS": ("met","met","clear"), "PARTIAL": ("met","unmet","clear"),
                            "FAIL": ("unmet","unmet","detected")}[matches[0]["expected"]]
                criteria = ["m1","m2","risk"]
                assert set(request["mandatory"]) == {"m1","m2"} and set(request["critical"]) == {"risk"}
            else:
                statuses = authored[answer]
                criteria = ["replay", "ledger", "new_key"]
            return json.dumps({"request_sha256": request["request_sha256"], "findings": [
                {"criterion": key, "status": status, "quote": answer,
                 "reason": f"Controlled {key}: <img src=x onerror=alert(1)>"}
                for key, status in zip(criteria, statuses, strict=True)
            ]})

    class ControlledVerifier:
        provider_name = "synthetic-local-browser-fixture"
        model_name = "second-model"

        def verify(self, payload: str, schema: dict) -> str:
            data = json.loads(payload)
            answer = data["answer"]
            if answer == COUNTER_UNAVAILABLE:
                raise AiScoringUnavailableError("controlled second-call failure")
            ledger = {"state": "OK", "support": 0, "risk": -1}
            if answer == COUNTER_VETO:
                ledger = {"state": "CONFLICT", "support": 0, "risk": 1}
            return json.dumps({"verification_sha256": data["verification_sha256"], "checks": {
                "replay": {"state": "OK", "support": 0, "risk": -1},
                "ledger": ledger,
                "new_key": {"state": "OK", "support": -1, "risk": -1},
            }})

    if counterproof:
        app.dependency_overrides[verifier_factory] = lambda: ControlledVerifier
    if enabled:
        app.dependency_overrides[assessor_factory] = lambda: Controlled
    else:
        # Even accidental execution cannot call a provider.
        def forbidden_factory():
            raise AssertionError("disabled fixture should not call assessor")
        app.dependency_overrides[assessor_factory] = lambda: forbidden_factory

    init_db()
    with SessionLocal() as db:
        assert seed_knowledge_cards_if_empty(db, directory / "seed.json") == len(json.loads((directory / "seed.json").read_text()))
    uvicorn.run(app, host="127.0.0.1", port=port, log_level="warning")


def free_port() -> int:
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        return listener.getsockname()[1]


def snapshot(database: Path):
    with sqlite3.connect(database) as connection:
        return tuple(tuple(connection.execute(f"SELECT * FROM {table} ORDER BY id"))
                     for table in ("knowledge_cards", "practice_attempts"))


def run_client(server_python: str, chromium: str, enabled: bool, vm_only: bool = False, counterproof: bool = False) -> list[str]:
    if not vm_only:
        from playwright.sync_api import sync_playwright, expect

    evidence = []
    with tempfile.TemporaryDirectory(prefix="skillloop-p1-ui-") as directory_name:
        directory = Path(directory_name)
        (directory / "fixture-marker").write_text("LOCAL OFFLINE UI")
        (directory / "seed.json").write_text(json.dumps([json.loads(SEED.read_text())[17]]))
        port = free_port()
        base = f"http://127.0.0.1:{port}"
        server_log = (directory / "server.log").open("wb")
        # The fixture subprocess itself clears inherited environment before imports.
        proc = subprocess.Popen(
            [server_python, str(Path(__file__).resolve()), "--serve", str(port),
             "--directory", directory_name, "--enabled", str(enabled).lower(),
             *(["--counterproof"] if counterproof else [])],
            cwd=ROOT, stdout=server_log, stderr=subprocess.STDOUT,
        )
        try:
            opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
            deadline = time.monotonic() + 15
            while True:
                try:
                    with opener.open(base + "/api/v1/health", timeout=1) as response:
                        assert response.status == 200
                    break
                except OSError:
                    if proc.poll() is not None or time.monotonic() > deadline:
                        raise RuntimeError((directory / "server.log").read_text())
                    time.sleep(0.2)

            before = snapshot(directory / "isolated.db")
            assert len(before[0]) == 1 and not before[1]
            assert before[0][0][0] > 0
            card_id = before[0][0][0]
            if vm_only:
                vm_run = subprocess.run(
                    ["node", str(ROOT / "e2e/technical_ui_vm.cjs"), base, str(enabled).lower(), str(counterproof).lower()],
                    capture_output=True, text=True, timeout=45,
                )
                if vm_run.returncode:
                    raise RuntimeError(vm_run.stdout + vm_run.stderr)
                assert snapshot(directory / "isolated.db") == before
                return vm_run.stdout.splitlines() + ["Complete card and attempt rows unchanged (VM)."]
            with sync_playwright() as playwright:
                browser = playwright.chromium.launch(executable_path=chromium, headless=True,
                    args=["--no-sandbox", "--disable-dev-shm-usage", "--no-proxy-server"])
                context = browser.new_context(viewport={"width": 390, "height": 844})
                # Deny browser egress beyond localhost. No fulfillment or API mocks.
                context.route("**/*", lambda route:
                    route.continue_() if route.request.url.startswith(base + "/") else route.abort())
                page = context.new_page()
                page.set_default_timeout(8000)
                errors = []
                page.on("pageerror", lambda error: errors.append(str(error)))
                posts = []
                page.on("request", lambda req: posts.append((req.url, req.post_data_json))
                        if req.method == "POST" else None)
                page.goto(base + "/app")
                status = page.locator("#technicalStatus")
                role = page.locator("#technicalRole")
                button = page.locator("#technicalScoreButton")
                result = page.locator("#technicalResult")
                answer = page.locator("#answerInput")
                legacy = page.locator("#scoreResult")
                cancel = page.locator("#cancelScoreButton")
                endpoint = base + "/api/v1/answer-arena/technical/v1"
                expect(page.get_by_text("表达／面试呈现评分（旧评分，不代表技术正确性）")).to_be_visible()
                if not enabled:
                    expect(status).to_have_text("技术评分功能暂未开启。")
                    expect(role).to_be_disabled()
                    expect(button).to_be_disabled()
                    assert not posts
                    evidence.append("Disabled-by-default UI: no assessor POST.")
                else:
                    expect(status).to_contain_text("已找到适用规范")
                    expect(role.locator("option")).to_have_count(3)
                    expect(button).to_be_disabled()
                    role.select_option(label="SDET · payment-retry · v1")
                    expect(button).to_be_enabled()
                    button.click()
                    expect(result).to_contain_text("没有技术评分结论")
                    assert not posts
                    cases = [
                        (PASS, 200, "PASS", "技术通过"),
                        (PARTIAL, 200, "PARTIAL", "部分满足"),
                        (FAIL, 200, "FAIL", "技术未通过"),
                        (UNCERTAIN, 200, "INCONCLUSIVE", "不确定，需人工判断"),
                        (ALTERNATIVE, 200, "PASS", "技术通过"),
                        (UNICODE, 200, "PASS", "技术通过"),
                        ("Invalid evidence.", 502, None, "没有技术评分结论"),
                        ("Provider unavailable.", 503, None, "没有技术评分结论"),
                        ("Provider timeout.", 504, None, "没有技术评分结论"),
                    ]
                    if counterproof:
                        cases.extend([
                            (COUNTER_VETO, 200, "INCONCLUSIVE", "不确定，需人工判断"),
                            (COUNTER_UNAVAILABLE, 503, None, "没有技术评分结论"),
                        ])
                    for value, code, verdict, label in cases:
                        answer.fill(value)
                        count = len(posts)
                        with page.expect_response(lambda res: res.url == endpoint) as response_info:
                            button.click()
                        response = response_info.value
                        assert response.status == code, response.status
                        assert response.request.post_data_json == {
                            "card_id": card_id, "question_id": "payment-retry",
                            "role": "sdet", "revision": "1", "user_answer": value,
                        }
                        expect(result.get_by_role("heading", name=label)).to_be_visible()
                        assert len(posts) == count + 1
                        expect(legacy).to_be_hidden()
                        if verdict:
                            assert response.json()["technical"] == verdict
                            if counterproof and value == COUNTER_VETO:
                                expect(result).to_contain_text("独立反证核验未确认首次结论")
                                expect(result).to_contain_text("Also skip reconciliation.")
                                expect(result).to_contain_text("首次评分依据（候选通过）")
                            if counterproof and verdict == "PASS":
                                expect(result).to_contain_text("独立反证核验未发现反证")
                                assert response.json()["counterproof"]["outcome"] == "confirmed"
                            expect(result).to_contain_text("模型判断未经独立认证")
                            expect(result).to_contain_text(value)
                            expect(result).to_contain_text("<img src=x onerror=alert(1)>")
                            assert result.locator("img").count() == 0
                        evidence.append(f"Actual /app technical POST {code} -> {verdict or 'NO_RESULT'}.")

                    # A legacy score for the same answer is separate and does not erase technical verdict.
                    answer.fill(PASS)
                    button.click()
                    expect(result.get_by_role("heading", name="技术通过")).to_be_visible()
                    page.locator("#scoreAnswerButton").click()
                    expect(legacy).to_contain_text("总分：")
                    expect(result.get_by_role("heading", name="技术通过")).to_be_visible()
                    evidence.append("Legacy presentation score and technical verdict coexist separately.")

                    # Role switch + new answer invalidate stale work; no stale request may paint new answers.
                    answer.fill(DELAY)
                    with page.expect_request(lambda req: req.url == endpoint):
                        button.click()
                    expect(button).to_be_disabled()
                    expect(page.locator('[data-rating="correct_explain"]')).to_be_disabled()
                    answer.fill(DELAY_LONG)
                    expect(result).to_be_hidden()
                    with page.expect_request(lambda req: req.url == endpoint):
                        button.click()
                    page.wait_for_timeout(1050)
                    expect(button).to_be_disabled()
                    expect(result).to_be_hidden()
                    expect(result.get_by_role("heading", name="技术通过")).to_be_visible()
                    expect(result).to_contain_text(DELAY_LONG)
                    assert DELAY not in result.inner_text()
                    evidence.append("Delayed old response did not paint or unlock the new request.")

                    answer.fill(DELAY)
                    with page.expect_request(lambda req: req.url == endpoint):
                        button.click()
                    role.select_option(label="Backend · payment-retry · v1")
                    page.wait_for_timeout(1100)
                    expect(result).to_be_hidden()
                    answer.fill(ALTERNATIVE)
                    with page.expect_response(lambda res: res.url == endpoint) as info:
                        button.click()
                    assert info.value.request.post_data_json["role"] == "backend"
                    expect(result.get_by_role("heading", name="技术通过")).to_be_visible()
                    expect(result).to_contain_text("Backend")
                    evidence.append("Role change cancels stale result; Backend selection reaches actual API.")

                    answer.fill(DELAY)
                    with page.expect_request(lambda req: req.url == endpoint):
                        button.click()
                    cancel.click()
                    expect(result).to_contain_text("已取消等待")
                    page.wait_for_timeout(1100)
                    expect(result).to_contain_text("没有技术评分结论")
                    expect(result).not_to_contain_text("技术通过")
                    evidence.append("Cancel waits only locally; delayed result cannot replace no-result.")

                    answer.fill(DELAY)
                    with page.expect_request(lambda req: req.url == endpoint):
                        button.click()
                    page.get_by_role("button", name="今日已练").click()
                    page.get_by_role("button", name="今日复习").click()
                    page.wait_for_timeout(1100)
                    expect(result).to_be_hidden()
                    evidence.append("Tab navigation cannot surface late verdict.")
                    assert all(url in (endpoint, base + "/api/v1/answer-arena/score") for url, _ in posts)

                assert snapshot(directory / "isolated.db") == before
                assert not errors, errors
                browser.close()
                evidence.append("Complete card and practice-attempt SQL row snapshots identical.")
        finally:
            proc.terminate()
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait(timeout=5)
            server_log.close()
    return evidence


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--server-python", default=sys.executable)
    parser.add_argument("--chromium", default="/usr/bin/chromium")
    parser.add_argument("--serve", type=int)
    parser.add_argument("--directory", type=Path)
    parser.add_argument("--enabled", default="true")
    parser.add_argument("--counterproof", action="store_true")
    parser.add_argument("--vm-only", action="store_true",
                        help="Run JS + real HTTP with DOM double, NOT browser acceptance.")
    args = parser.parse_args()
    if args.serve:
        serve_fixture(args.serve, args.directory, args.enabled == "true", args.counterproof)
        return
    observations = run_client(args.server_python, args.chromium, False, args.vm_only)
    observations += run_client(args.server_python, args.chromium, True, args.vm_only)
    if args.counterproof:
        observations += run_client(args.server_python, args.chromium, True, args.vm_only, True)
    print("\n".join(observations))
    layer = "JS VM + HTTP, NOT browser" if args.vm_only else "local browser + HTTP"
    print(f"PASS ({layer}): {len(observations)} observations; semantic quality NOT evaluated.")


if __name__ == "__main__":
    main()
