"""Shared by scripts/smoke_scrape.py and scripts/live_e2e.py: the reference articles and a key-free scraper loader.

Expected substrings come from the saved fixtures in tests/fixtures/sites (fetched 30 Nov 2026, see SOURCES.md):
several team Pokemon in Japanese plus a spread/stat line where the article has one. min_chars is roughly half
of what the fixture extracts to, so a page that lost its body fails but small live edits do not.
"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

REFERENCE_CASES = [
    {   # libertynote_champions_mc_psyspam.html
        "url": "https://liberty-note.com/2026/10/06/gc2027-1-131th/",
        "site": "liberty-note",
        "expect": ["イエッサン", "グレンアルマ", "オオニューラ", "ボーマンダ", "メタグロス", "ドドゲザン", "実数値(能力ポイント)"],
        "min_chars": 5000,
    },
    {   # hatenablog_champions_soprano3yuiui.html
        "url": "https://soprano3yuiui.hatenablog.com/entry/2026/11/27/191059",
        "site": "hatena",
        "expect": ["ゲンガナイト", "ゴリランダー", "ガオガエン", "ラグラージ", "ニョロトノ", "ブリジュラス",
                   "努力値: HP 32 / 特攻 2 / 特防 21 / 素早さ 11"],
        "min_chars": 6000,
    },
    {   # notecom_api_ne2ad76a9686d.json
        "url": "https://note.com/bellbird63/n/ne2ad76a9686d",
        "site": "note",
        "expect": ["クエスパトラ", "メガライチュウY", "ブリジュラス", "ペリッパー", "ゴリランダー", "イダイトウ♀",
                   "チームID:7T6PB29L6C"],
        "min_chars": 2500,
    },
    {   # yakkun_champions_mc_empoleon.html
        "url": "https://yakkun.com/bbs/party/n8774",
        "site": "yakkun",
        "expect": ["エンペルト", "メガボーマンダ", "ブリジュラス", "ゴリランダー", "メガバンギラス", "イダイトウ",
                   "HP:32 / 特攻:19 / 素早:15"],
        "min_chars": 7000,
    },
    {   # notecom_api_n8175ba307c8d.json
        "url": "https://note.com/aoniovgc_2023/n/n8175ba307c8d",
        "site": "note",
        "expect": ["ミライドン", "オオニューラ", "オーガポン", "マリルリ", "パオジアン", "カバルドン", "臆病 B4 C252 S252↑"],
        "min_chars": 4000,
    },
]
REFERENCE_URLS = [c["url"] for c in REFERENCE_CASES]


def utf8_stdio() -> None:
    """Windows consoles default to cp1252, which cannot print the Japanese substrings these scripts report."""
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")


def load_scraper_module():
    """core.scraper. src/core/__init__.py exports lazily, so this never loads core.analyzer or google.genai."""
    import core.scraper
    return core.scraper


def load_scraper(timeout: float = None):
    """A real ArticleScraper. timeout caps every request it makes (the scraper hardcodes 10-25 s per call)."""
    mod = load_scraper_module()
    if timeout:
        original = mod.safe_request

        def capped(*args, **kwargs):
            kwargs["timeout"] = min(kwargs.get("timeout") or timeout, timeout)
            return original(*args, **kwargs)

        mod.safe_request = capped
    return mod.ArticleScraper()


def case_for(url: str) -> dict:
    """The reference case for url, or a minimal ad-hoc case (non-empty body only) for any other URL."""
    for case in REFERENCE_CASES:
        if case["url"] == url:
            return case
    site = load_scraper_module()._site_for(url) or "generic"
    return {"url": url, "site": site, "expect": [], "min_chars": 500}
