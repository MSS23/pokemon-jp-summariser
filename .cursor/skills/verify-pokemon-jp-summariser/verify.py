"""Launch, check, drive and clean up a private copy of the app for verification. See SKILL.md in this folder.

    python .cursor/skills/verify-pokemon-jp-summariser/verify.py launch|doctor|cleanup --run ID
    python .cursor/skills/verify-pokemon-jp-summariser/verify.py drive FEATURE --run ID

Reuses the gate's browser smoke (scripts/gate_smoke.py) for the server start, sidebar navigation and screenshots.
"""

import argparse
import hashlib
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "src"), str(ROOT)]

import requests  # noqa: E402
from gate_smoke import (  # noqa: E402
    FIRST_LOAD_MS, SCREENS, expect, free_port, open_screen, screenshot, start_server, sync_playwright, wait_until_healthy)

WIDTH, HEIGHT = 1280, 800


def source_hash() -> str:
    """Streamlit imports src/ once, so a server started before an edit keeps running the old code."""
    digest = hashlib.sha256()
    for path in [ROOT / "app.py", *sorted((ROOT / "src").rglob("*.py")), *sorted((ROOT / "src").rglob("*.json"))]:
        digest.update(path.relative_to(ROOT).as_posix().encode() + path.read_bytes())
    return digest.hexdigest()


def healthy(state: dict) -> bool:
    """The URL contains the run ID, so another server on the same port answers 404 here."""
    try:
        return requests.get(f"{state['url']}/_stcore/health", timeout=5).ok
    except requests.RequestException:
        return False


def load_state(run: Path) -> dict:
    try:
        return json.loads((run / "server.json").read_text(encoding="utf-8"))
    except FileNotFoundError:
        sys.exit(f"No live server recorded for run {run.name}: launch it first")


def launch(run: Path) -> None:
    if run.exists():
        sys.exit(f"{run} already exists: pick a new run ID")
    # The app writes feedback files to its working directory, so it gets a scratch one.
    work = run / "workdir"
    (work / ".streamlit").mkdir(parents=True)
    shutil.copy(ROOT / ".streamlit" / "config.toml", work / ".streamlit")
    port = free_port()
    base = f"verify-{run.name}"
    state = {"url": f"http://127.0.0.1:{port}/{base}", "source": source_hash()}
    detach = ({"creationflags": subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP}
              if os.name == "nt" else {"start_new_session": True})
    with open(run / "server.log", "w", encoding="utf-8") as log:
        server = start_server(port, log, cwd=work, extra=("--server.baseUrlPath", base), **detach)
    try:
        wait_until_healthy(server, state["url"])
    except BaseException:
        server.terminate()
        raise
    state["pid"] = server.pid
    (run / "server.json").write_text(json.dumps(state, indent=2), encoding="utf-8")
    print(f"READY {state['url']} (pid {server.pid})")


def doctor(run: Path) -> None:
    state = load_state(run)
    if not healthy(state):
        sys.exit(f"DOCTOR FAIL: {state['url']} does not answer, see {run / 'server.log'}")
    if state["source"] != source_hash():
        sys.exit("DOCTOR FAIL: app.py or src/ changed since launch: clean up and launch a new run")
    if "Traceback" in (run / "server.log").read_text(encoding="utf-8", errors="replace"):
        sys.exit(f"DOCTOR FAIL: the server logged a traceback, see {run / 'server.log'}")
    print(f"DOCTOR OK {state['url']}")


def cleanup(run: Path) -> None:
    state = load_state(run)
    if healthy(state):  # only then is the recorded pid certainly still ours
        os.kill(state["pid"], signal.SIGTERM)
        deadline = time.monotonic() + 15
        while healthy(state):
            if time.monotonic() > deadline:
                sys.exit(f"CLEANUP FAIL: {state['url']} still answers")
            time.sleep(0.3)
    (run / "server.json").unlink()
    shutil.rmtree(run / "workdir")
    print("CLEAN. Evidence kept:")
    for path in sorted(p for p in run.rglob("*") if p.is_file()):
        print(f"  {path}")


class Proof:
    """Saves numbered evidence for one feature: a screenshot, an ARIA snapshot and a transcript line per step."""

    def __init__(self, page, folder: Path):
        self.page, self.folder, self.steps = page, folder, 0
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "transcript.txt").write_text("", encoding="utf-8")

    def __call__(self, name: str, seen: str) -> None:
        self.steps += 1
        stem = f"{self.steps:02d}-{name}"
        screenshot(self.page, self.folder / f"{stem}.png", WIDTH, HEIGHT)
        (self.folder / f"{stem}.aria.txt").write_text(self.page.locator("body").aria_snapshot(), encoding="utf-8")
        with open(self.folder / "transcript.txt", "a", encoding="utf-8") as f:
            f.write(f"{stem}: {seen}\n")
        print(f"ok {stem}: {seen}")


def fill(page, box, text: str) -> None:
    """Streamlit sends a text box to the server when it loses focus."""
    box.fill(text)
    box.press("Tab")


def pasted_text(page, proof, run) -> None:
    from tests.test_site_scrapers import _extract
    main = page.get_by_test_id("stMain")
    main.get_by_text("Article Text", exact=True).click()
    box = main.get_by_role("textbox", name="Article text")
    fill(page, box, "今日はいい天気です。")
    expect(main.get_by_text("Include the team section for best results")).to_be_visible()
    expect(main.get_by_test_id("stAlert")).to_be_visible()
    proof("no-team", "text without a team gives a warning and no preview list")
    expect(main.locator(".team-preview")).to_have_count(0)
    fill(page, box, _extract("yakkun_champions_mc_empoleon.html"))
    preview = main.locator(".team-preview")
    expect(preview.get_by_text("Team preview: 6 found · Pokémon Champions")).to_be_visible()
    expect(preview.locator("li")).to_have_count(6)
    expect(preview.locator("li").first).to_have_text("Empoleon · Chople Berry · Competitive 32/0/0/19/0/15")
    expect(main.get_by_role("button", name="Analyze")).to_be_disabled()
    proof("team", " | ".join(preview.locator("li").all_inner_texts()))


def article_url(page, proof, run) -> None:
    main = page.get_by_test_id("stMain")
    box = main.get_by_role("textbox", name="Article URL")
    fetch = main.get_by_role("button", name="Fetch & preview")
    fetch.click()
    expect(main.get_by_text("Paste an article URL first.")).to_be_visible()
    proof("blank", "Fetch & preview on a blank box asks for a URL")
    main.get_by_role("button", name="Try a sample article").click()
    page.get_by_role("button", name=re.compile("yakkun")).click()
    expect(box).to_have_value("https://yakkun.com/bbs/party/n8774")
    page.keyboard.press("Escape")
    proof("sample", "the sample button fills the URL and fetches nothing")
    expect(main.locator(".team-preview")).to_have_count(0)
    fill(page, box, "note.com/example")
    expect(main.get_by_text("Enter the full link, starting with https://")).to_be_visible()
    proof("not-a-link", "a link without https:// is called out")
    fill(page, box, "http://127.0.0.1/private")  # refused before any request leaves this PC
    fetch.click()
    expect(main.get_by_test_id("stAlert")).to_be_visible()
    expect(main.locator(".team-preview")).to_have_count(0)
    proof("private-address", f"warning shown: {main.get_by_test_id('stAlert').inner_text()!r}")


def onboarding(page, proof, run) -> None:
    main = page.get_by_test_id("stMain")
    card = main.get_by_text("Add your Gemini API key to start")
    analyze = main.get_by_role("button", name="Analyze")
    expect(card).to_be_visible()
    expect(analyze).to_be_disabled()
    main.get_by_role("button", name="Save key").click()
    expect(main.get_by_text("Paste your API key into the box above")).to_be_visible()
    proof("blank", "a blank value is refused and Analyze stays disabled")
    main.get_by_role("textbox", name="Gemini API key").fill("not-a-real-value")
    main.get_by_role("button", name="Save key").click()
    expect(card).to_have_count(0)
    expect(analyze).to_be_enabled()
    expect(page.get_by_test_id("stSidebar").get_by_text("API Key configured")).to_be_visible()
    proof("saved", "card gone, Analyze enabled, sidebar says configured")
    page.reload()
    expect(card).to_be_visible(timeout=30_000)
    expect(analyze).to_be_disabled()
    proof("reloaded", "a new session has forgotten the value")


def navigation(page, proof, run) -> None:
    for name, option, heading in SCREENS[1:]:
        page.reload()
        open_screen(page, option, heading, phone=False)
        proof(name, f"sidebar option {option!r} shows {heading!r}")
    app = page.get_by_test_id("stApp")
    dark = app.evaluate("e => getComputedStyle(e).backgroundColor")
    page.get_by_test_id("stSidebar").get_by_text("Light", exact=True).click()
    expect(app).not_to_have_css("background-color", dark)
    proof("light", f"background was {dark}, now {app.evaluate('e => getComputedStyle(e).backgroundColor')}")


def report_issue(page, proof, run) -> None:
    saved = run / "workdir" / "feedback_data.json"
    before = len(json.loads(saved.read_text(encoding="utf-8"))["feedback"]) if saved.exists() else 0
    sidebar = page.get_by_test_id("stSidebar")
    sidebar.get_by_text("Report Issue").click()
    submit = sidebar.get_by_role("button", name="Submit Feedback")
    fill(page, sidebar.get_by_role("textbox", name="Article URL"), "https://example.com/verify")
    fill(page, sidebar.get_by_role("textbox", name="Describe the Problem"), "too short")
    expect(sidebar.get_by_text("9/20 characters (need 11 more)")).to_be_visible()
    expect(submit).to_be_disabled()
    submit.scroll_into_view_if_needed()
    proof("too-short", "Submit Feedback is disabled under 20 characters")
    text = f"Verification run {run.name}: the second spread is wrong."
    fill(page, sidebar.get_by_role("textbox", name="Describe the Problem"), text)
    expect(submit).to_be_enabled()
    submit.click()
    deadline = time.monotonic() + 15
    while not (saved.exists() and len(json.loads(saved.read_text(encoding="utf-8"))["feedback"]) > before):
        assert time.monotonic() < deadline, "no feedback entry was written"
        time.sleep(0.3)
    entry = json.loads(saved.read_text(encoding="utf-8"))["feedback"][-1]
    assert (entry["url"], entry["description"]) == ("https://example.com/verify", text), entry
    shutil.copy(saved, proof.folder)
    submit.scroll_into_view_if_needed()
    proof("submitted", f"feedback_data.json has the entry: {entry['problem_type']}, {entry['url']}")


FEATURES = {"pasted-text": pasted_text, "article-url": article_url, "onboarding": onboarding,
            "navigation": navigation, "report-issue": report_issue}


def drive(run: Path, feature: str) -> None:
    doctor(run)
    state = load_state(run)
    with sync_playwright() as p:
        # Only this PC resolves: sprites and fonts from the internet cannot load, and nothing can be sent out.
        browser = p.chromium.launch(args=["--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1"])
        page = browser.new_page(viewport={"width": WIDTH, "height": HEIGHT})
        page.set_default_timeout(30_000)
        expect.set_options(timeout=15_000)
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto(state["url"])
        expect(page.get_by_test_id("stMain").locator("h1").first).to_be_visible(timeout=FIRST_LOAD_MS)
        proof = Proof(page, run / feature)
        try:
            FEATURES[feature](page, proof, run)
            expect(page.get_by_test_id("stException")).to_have_count(0)
            assert not errors, f"uncaught page errors {errors}"
        except BaseException:
            page.screenshot(path=run / feature / "FAILED.png")
            raise
        finally:
            browser.close()
    doctor(run)
    print(f"DRIVE OK {feature}: evidence in {run / feature}")


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")  # Windows consoles default to a legacy code page
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    for command in ("launch", "doctor", "drive", "cleanup"):
        p = sub.add_parser(command)
        if command == "drive":
            p.add_argument("feature", choices=FEATURES)
        p.add_argument("--run", required=True, help="run ID, also the evidence folder name")
    args = parser.parse_args()
    if not re.fullmatch(r"[A-Za-z0-9-]+", args.run):
        parser.error("--run may only contain letters, digits and -")
    run = ROOT / "gate-artifacts" / "verify" / args.run
    if args.command == "drive":
        drive(run, args.feature)
    else:
        {"launch": launch, "doctor": doctor, "cleanup": cleanup}[args.command](run)


if __name__ == "__main__":
    main()
