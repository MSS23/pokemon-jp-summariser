"""Offline tests for scripts/smoke_scrape.py: saved fixtures go through the real extractors, no network."""

import subprocess
import sys
from pathlib import Path

import pytest

SCRIPTS = Path(__file__).resolve().parent.parent / "scripts"
sys.path.insert(0, str(SCRIPTS))

import smoke_scrape  # noqa: E402
from _reference import REFERENCE_CASES, REFERENCE_URLS  # noqa: E402
from tests.test_site_scrapers import CASES, _extract  # noqa: E402

FIXTURE_FOR = {url: name for name, (url, _, _) in CASES.items()}


class FixtureScraper:
    """Returns what the real extractors make of the saved page for each reference URL."""

    def __init__(self, broken=None, raises=None):
        self.broken, self.raises, self.calls = broken, raises, []

    def scrape_article(self, url):
        self.calls.append(url)
        if url == self.raises:
            raise ValueError("403 Client Error: Forbidden")
        text = _extract(FIXTURE_FOR[url])
        return text[:300] if url == self.broken else text


def test_every_reference_url_has_a_fixture():
    assert set(REFERENCE_URLS) <= set(FIXTURE_FOR)


@pytest.mark.parametrize("case", REFERENCE_CASES, ids=lambda c: c["site"] + ":" + c["url"].rsplit("/", 2)[-2])
def test_check_text_passes_on_saved_fixture(case):
    assert smoke_scrape.check_text(_extract(FIXTURE_FOR[case["url"]]), case) == (True, [])


def test_check_text_reports_missing_and_short():
    case = {"url": "u", "site": "s", "expect": ["エンペルト", "ゴリランダー"], "min_chars": 50}
    assert smoke_scrape.check_text("エンペルト" * 20, case) == (False, ["ゴリランダー"])
    assert smoke_scrape.check_text("エンペルト ゴリランダー", case) == (False, [])  # too short
    assert smoke_scrape.check_text(None, case) == (False, ["エンペルト", "ゴリランダー"])


def test_run_all_pass_exit_0_with_delay_between_requests():
    lines, sleeps = [], []
    code = smoke_scrape.run(REFERENCE_CASES, FixtureScraper(), out=lines.append, sleep=sleeps.append)
    assert code == 0
    assert [ln.split()[0] for ln in lines[:-1]] == ["PASS"] * 5
    assert lines[-1] == "5/5 passed"
    assert sleeps == [smoke_scrape.DELAY] * 4


def test_run_failures_exit_1_and_name_what_is_missing():
    yakkun, note = REFERENCE_URLS[3], REFERENCE_URLS[4]
    lines = []
    code = smoke_scrape.run(REFERENCE_CASES, FixtureScraper(broken=yakkun, raises=note),
                            out=lines.append, sleep=lambda s: None)
    assert code == 1
    by_url = {ln.split()[4]: ln for ln in lines[:-1]}
    assert by_url[yakkun].startswith("FAIL  yakkun") and "missing: " in by_url[yakkun]
    assert "HP:32 / 特攻:19 / 素早:15" in by_url[yakkun] and "under 7000 chars" in by_url[yakkun]
    assert by_url[note].startswith("FAIL") and "ValueError: 403 Client Error" in by_url[note]
    assert sum(ln.startswith("PASS") for ln in lines) == 3 and lines[-1] == "3/5 passed"


def test_main_urls_subset(capsys):
    scraper = FixtureScraper()
    assert smoke_scrape.main(["--urls", REFERENCE_URLS[0]], scraper=scraper) == 0
    assert scraper.calls == [REFERENCE_URLS[0]]
    assert "PASS  liberty-note" in capsys.readouterr().out


def test_scripts_never_import_gemini_or_analyzer():
    code = (
        "import sys; sys.path.insert(0, sys.argv[1]); import smoke_scrape, live_e2e, _reference; "
        "s = _reference.load_scraper(timeout=5); assert type(s).__name__ == 'ArticleScraper'; "
        "bad = [m for m in sys.modules if m == 'core.analyzer' or m.startswith('google.genai')]; "
        "assert not bad, bad"
    )
    proc = subprocess.run([sys.executable, "-c", code, str(SCRIPTS)], capture_output=True, text=True, timeout=120)
    assert proc.returncode == 0, proc.stderr[-2000:]
