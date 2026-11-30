"""Offline checks for the shared article cap and the truncated_chars result field."""

import inspect
from types import SimpleNamespace

from core.scraper import ArticleScraper
from utils.config import Config
from tests.test_safety_and_export import ARTICLE, _offline_analyzer, _team

SENTENCE = "ガオガエンはいかくで場を整える構築です" + "。"


def test_scraper_and_analyzer_share_the_cap():
    default = inspect.signature(ArticleScraper._truncate_content_smartly).parameters["max_chars"].default
    assert default == Config.MAX_CONTENT_CHARS == 50_000


def test_under_cap_content_is_unchanged():
    analyzer = _offline_analyzer(None)
    text = SENTENCE * 10
    assert analyzer._preprocess_content_for_analysis(text) == (text, 0)


def test_over_cap_content_is_cut_at_sentence_and_count_is_exact():
    analyzer = _offline_analyzer(None)
    text = SENTENCE * (Config.MAX_CONTENT_CHARS // len(SENTENCE) + 50)
    out, cut = analyzer._preprocess_content_for_analysis(text)
    assert len(out) <= Config.MAX_CONTENT_CHARS
    assert out.endswith("。")
    assert cut == len(text) - len(out) > 0


def _run(content):
    resp = SimpleNamespace(parsed=_team(), text="{}")
    analyzer = _offline_analyzer(lambda **kw: resp)
    return analyzer.analyze_article_with_images(content)  # no url: text path only


def test_result_reports_truncated_chars():
    assert _run(ARTICLE)["truncated_chars"] == 0
    long_article = ARTICLE + "\n\n" + SENTENCE * (Config.MAX_CONTENT_CHARS // len(SENTENCE) + 50)
    assert _run(long_article)["truncated_chars"] > 0


def test_huge_single_paragraph_is_hard_cut_not_dropped():
    analyzer = _offline_analyzer(None)
    text = "intro" + "。" + "x" * (Config.MAX_CONTENT_CHARS + 12_000)
    out, cut = analyzer._preprocess_content_for_analysis(text)
    assert len(out) == Config.MAX_CONTENT_CHARS
    assert cut == len(text) - len(out)
