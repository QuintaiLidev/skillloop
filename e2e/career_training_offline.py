"""Genuine browser -> actual local app -> controlled assessor. No provider calls."""
import argparse
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import urllib.request

from playwright.sync_api import sync_playwright, expect
from technical_ui_offline import ROOT, SEED, PASS, FAIL, DELAY, free_port, snapshot


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--server-python", required=True)
    p.add_argument("--chromium", required=True)
    args = p.parse_args()
    seeds = json.loads(SEED.read_text())
    with tempfile.TemporaryDirectory(prefix="skillloop-career-ui-") as directory:
        folder = Path(directory)
        (folder / "fixture-marker").write_text("LOCAL OFFLINE UI")
        # 3 eligible plus one independent legacy card. The earlier review remains unchanged.
        legacy = dict(seeds[2], question=seeds[2]["question"] + " (legacy fixture, intentionally unbound)")
        (folder / "seed.json").write_text(json.dumps([legacy, seeds[0], seeds[17], seeds[20]]))
        port = free_port()
        base = f"http://127.0.0.1:{port}"
        with (folder / "server.log").open("wb") as log:
            proc = subprocess.Popen([args.server_python, str(ROOT / "e2e/technical_ui_offline.py"),
                "--serve", str(port), "--directory", directory, "--enabled", "true"], cwd=ROOT, stdout=log, stderr=subprocess.STDOUT)
            try:
                opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
                deadline = time.monotonic() + 30
                while True:
                    try:
                        assert opener.open(base + "/api/v1/health", timeout=1).status == 200
                        break
                    except OSError:
                        if proc.poll() is not None or time.monotonic() > deadline:
                            raise RuntimeError((folder / "server.log").read_text())
                        time.sleep(.2)
                before = snapshot(folder / "isolated.db")
                with sync_playwright() as pw:
                    browser = pw.chromium.launch(executable_path=args.chromium, headless=True,
                        args=["--no-sandbox", "--disable-dev-shm-usage", "--no-proxy-server"])
                    print("Chromium", browser.version)
                    for size in ((390, 844), (1280, 900)):
                        context = browser.new_context(viewport={"width": size[0], "height": size[1]})
                        context.route("**/*", lambda route: route.continue_() if route.request.url.startswith(base+"/") else route.abort())
                        page = context.new_page()
                        page.set_default_timeout(8000)
                        posts, errors = [], []
                        page.on("request", lambda r: posts.append((r.url, r.post_data_json)) if r.method == "POST" else None)
                        page.on("pageerror", lambda e: errors.append(str(e)))
                        page.goto(base + "/app")
                        expect(page.locator("#cardTitle")).to_be_visible()
                        old_title = page.locator("#cardTitle").inner_text()
                        page.locator("#careerTrainingLink").click()
                        expect(page.locator("#trainingRole")).to_be_enabled()
                        expect(page.locator("#trainingCard")).to_be_disabled()
                        page.locator("#trainingRole").select_option("sdet")
                        expect(page.locator("#trainingCard option")).to_have_count(3)
                        page.locator("#trainingCategory").select_option("topic:payment")
                        expect(page.locator("#trainingCard option")).to_have_count(2)
                        assert not page.locator("#trainingCategory option[value='topic:interview']").count()
                        assert not page.locator("#trainingCategory option[value='topic:sdet']").count()
                        page.locator("#trainingCard").select_option(label=f"{seeds[17]['title']} · {seeds[17]['difficulty']}")
                        expect(page.locator("#technicalScoreButton")).to_be_enabled()
                        expect(page.locator("#scheduledRating")).to_be_hidden()
                        expect(page.locator("#editCurrentCardButton")).to_be_disabled()
                        expect(page.locator("#deepScoreAnswerButton")).to_be_hidden()
                        expect(page.locator("#technicalRole option")).to_have_count(2)
                        page.locator("#answerInput").fill(PASS)
                        page.locator("#technicalScoreButton").click()
                        expect(page.locator("#technicalResult")).to_contain_text("技术通过")
                        assert page.locator("#technicalResult img").count() == 0
                        expect(page.locator("#technicalResult")).to_contain_text("<img src=x onerror=alert(1)>")
                        page.locator("#answerInput").fill(FAIL)
                        page.locator("#technicalScoreButton").click()
                        expect(page.locator("#technicalResult")).to_contain_text("技术未通过")
                        page.locator("#answerInput").fill(DELAY)
                        with page.expect_request(lambda req: req.method == "POST" and req.url.endswith("/technical/v1")):
                            page.locator("#technicalScoreButton").click()
                        page.locator("#trainingRole").select_option("backend")
                        page.wait_for_timeout(1100)
                        expect(page.locator("#technicalResult")).not_to_contain_text("技术通过")
                        expect(page.locator("#cardPanel")).to_be_hidden()
                        expect(page.locator("#trainingCard option")).to_have_count(3)
                        page.locator("#trainingCategory").select_option("category:" + seeds[20]["category"])
                        assert page.locator("#trainingCard option").count() >= 2
                        page.locator("#trainingRole").select_option("general")
                        expect(page.locator("#trainingCard")).to_be_disabled()
                        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
                        assert len(posts) == 3 and all(url.endswith("/technical/v1") and data["role"]=="sdet" for url,data in posts)
                        assert not errors, errors
                        page.get_by_role("link", name="返回今日复习").click()
                        expect(page.locator("#cardTitle")).to_have_text(old_title)
                        expect(page.locator("#scheduledRating")).to_be_visible()
                        context.close()
                        assert snapshot(folder / "isolated.db") == before
                        print(f"{size}: role/topic selection, independent correct/unsafe scoring, no rating/edit, no post outside technical score, original review intact, exact DB unchanged: PASS")
                    browser.close()
            finally:
                proc.terminate()
                proc.wait(timeout=10)


if __name__ == "__main__":
    main()
