"""Browser smoke for the local gate (scripts/check.ps1).

Starts the app in production-like mode (headless, no file watcher, no rerun on save) on a free port, bound to
127.0.0.1 only and with no API key. Then it opens every sidebar page at desktop and phone width, and fails on a
missing heading, a Streamlit exception or an uncaught page error. Screenshots go to gate-artifacts/screenshots/.
It only navigates: it never presses Fetch, Analyze or any submit button.
"""

import os
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import requests

try:
    from playwright.sync_api import expect, sync_playwright
except ImportError:
    sys.exit("Playwright is missing: pip install playwright && python -m playwright install chromium")

ROOT = Path(__file__).resolve().parent.parent
SHOTS = ROOT / "gate-artifacts" / "screenshots"
FIRST_LOAD_MS = 120_000  # the first visit imports the whole app: 35 s was seen on a busy PC, later visits take under 1 s
VIEWPORTS = [(1280, 800), (390, 844)]
SCREENS = [  # file name, sidebar option, text that only this page shows
    ("home", "Analysis Home", "Add your Gemini API key to start"),
    ("switch-translation", "Switch Translation", "Upload Team Screenshot"),
    ("settings", "Settings", "Settings"),
    ("help", "Help", "Help & Guide"),
]


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def wait_until_healthy(server: subprocess.Popen, url: str) -> None:
    deadline = time.monotonic() + 60
    while time.monotonic() < deadline:
        if server.poll() is not None:
            raise RuntimeError(f"streamlit exited early with code {server.returncode}")
        try:
            if requests.get(f"{url}/_stcore/health", timeout=2).ok:
                return
        except requests.RequestException:
            pass
        time.sleep(0.3)
    raise RuntimeError("streamlit was not healthy within 60s")


def open_screen(page, option: str, heading: str, phone: bool) -> None:
    """Pick option in the sidebar (opening it first on phones), then leave the page itself in view."""
    sidebar = page.get_by_test_id("stSidebar")
    expand = page.get_by_test_id("stExpandSidebarButton")
    main = page.get_by_test_id("stMain")
    expect(main.locator("h1").first).to_be_visible(timeout=FIRST_LOAD_MS)
    if phone:  # Streamlit collapses the sidebar shortly after load on narrow screens
        expect(expand).to_be_visible(timeout=30_000)
    if option != SCREENS[0][1]:  # the first option is the default page
        if phone:
            expand.click()
        sidebar.get_by_test_id("stSelectbox").first.locator("input").click()
        page.get_by_role("option", name=option, exact=True).click()
        if phone:
            page.get_by_test_id("stSidebarCollapseButton").locator("button").click()
            expect(expand).to_be_visible()
    expect(main.get_by_text(heading, exact=True).first).to_be_visible(timeout=30_000)


def screenshot(page, path: Path, width: int, height: int) -> None:
    """Streamlit scrolls inside stMain, so full_page alone stops at the fold: grow the viewport to the content."""
    expect(page.get_by_test_id("stStatusWidget")).to_have_count(0, timeout=30_000)
    content = page.get_by_test_id("stMain").evaluate("e => e.scrollHeight")
    page.set_viewport_size({"width": width, "height": max(height, content)})
    page.wait_for_timeout(500)  # let the resize and sidebar animation settle
    page.screenshot(path=path, full_page=True)


def run(url: str) -> None:
    SHOTS.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as p:
        browser = p.chromium.launch()
        for width, height in VIEWPORTS:
            for name, option, heading in SCREENS:
                page = browser.new_page(viewport={"width": width, "height": height})
                errors = []
                page.on("pageerror", lambda e, errors=errors: errors.append(str(e)))
                response = page.goto(url)
                assert response.status == 200, f"{name}: HTTP {response.status}"
                open_screen(page, option, heading, phone=width < 768)
                screenshot(page, SHOTS / f"{name}-{width}.png", width, height)
                expect(page.get_by_test_id("stException")).to_have_count(0)
                assert not errors, f"{name} at {width}px: uncaught page errors {errors}"
                print(f"ok {name} at {width}px")
                page.close()
        browser.close()


def start_server(port: int, log, cwd: Path = ROOT, extra: tuple = (), **popen) -> subprocess.Popen:
    """Start the app on 127.0.0.1:port without any Gemini key. Also used by .cursor/skills/verify-pokemon-jp-summariser."""
    env = {k: v for k, v in os.environ.items() if k not in ("GEMINI_API_KEY", "GOOGLE_API_KEY")}
    return subprocess.Popen(
        [sys.executable, "-m", "streamlit", "run", str(ROOT / "app.py"), "--server.headless", "true",
         "--server.runOnSave", "false", "--server.fileWatcherType", "none",
         "--server.address", "127.0.0.1", "--server.port", str(port), *extra],
        cwd=cwd, env=env, stdout=log, stderr=subprocess.STDOUT, **popen)


def main() -> None:
    url = f"http://127.0.0.1:{(port := free_port())}"
    with tempfile.TemporaryFile("w+", encoding="utf-8", errors="replace") as log:
        server = start_server(port, log)
        try:
            wait_until_healthy(server, url)
            run(url)
        except Exception:
            log.seek(0)
            print("--- streamlit log ---", log.read()[-4000:], sep="\n", file=sys.stderr)
            raise
        finally:
            server.terminate()
            server.wait(timeout=15)


if __name__ == "__main__":
    main()
