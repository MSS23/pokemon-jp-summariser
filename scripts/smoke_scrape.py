#!/usr/bin/env python
"""Live scrape smoke check over the reference articles, through the real ArticleScraper.scrape_article path.

No Gemini and no API key: only core.scraper is imported (src/core/__init__.py exports lazily).
One line per URL: PASS/FAIL, site, char count, then missing substrings or the error. Exit 1 if any URL fails.

    python scripts/smoke_scrape.py
    python scripts/smoke_scrape.py --urls https://yakkun.com/bbs/party/n8774 --timeout 15
"""

import argparse
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _reference import REFERENCE_URLS, case_for, load_scraper, utf8_stdio  # noqa: E402

DELAY = 2.0  # seconds between requests, to stay polite to the blogs


def check_text(text, case):
    """(ok, missing): ok when every expected substring is present and the text has at least min_chars."""
    text = text or ""
    missing = [s for s in case["expect"] if s not in text]
    return not missing and len(text) >= case["min_chars"], missing


def run(cases, scraper, out=print, sleep=time.sleep, delay=DELAY) -> int:
    failed = 0
    for i, case in enumerate(cases):
        if i:
            sleep(delay)
        try:
            text = scraper.scrape_article(case["url"]) or ""
        except Exception as e:  # report and carry on with the other URLs
            failed += 1
            out(f"FAIL  {case['site']:<12} {0:>6} chars  {case['url']}  error: {type(e).__name__}: {e}")
            continue
        ok, missing = check_text(text, case)
        failed += not ok
        detail = ""
        if missing:
            detail += "  missing: " + " | ".join(missing)
        if len(text) < case["min_chars"]:
            detail += f"  under {case['min_chars']} chars"
        out(f"{'PASS' if ok else 'FAIL'}  {case['site']:<12} {len(text):>6} chars  {case['url']}{detail}")
    out(f"{len(cases) - failed}/{len(cases)} passed")
    return 1 if failed else 0


def main(argv=None, scraper=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--urls", nargs="+", default=REFERENCE_URLS, help="URLs to check (default: the reference set)")
    parser.add_argument("--timeout", type=float, default=20.0, help="cap in seconds for each HTTP request")
    args = parser.parse_args(argv)
    utf8_stdio()
    return run([case_for(u) for u in args.urls], scraper or load_scraper(args.timeout))


if __name__ == "__main__":
    sys.exit(main())
