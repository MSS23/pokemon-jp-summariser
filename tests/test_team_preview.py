"""Offline tests for the pre-analysis team preview (core/team_preview.py) and its app wiring. No Gemini, no network:
fixture pages are extracted through the scraper's offline path (tests/test_site_scrapers.py) and scraping is mocked."""

import itertools
from pathlib import Path
from unittest import mock

import pytest
from streamlit.testing.v1 import AppTest

from core.team_preview import preview_team
from data.name_lookup import find_names
from tests.test_site_scrapers import _extract

APP = str(Path(__file__).resolve().parent.parent / "app.py")
PSYSPAM_URL = "https://liberty-note.com/2026/10/06/gc2027-1-131th/"
_models = itertools.count()  # unique model names keep app.py's process-wide result cache from leaking across tests


def _names(preview):
    return [p["name"] for p in preview["pokemon"]]


def test_liberty_note_psyspam():
    preview = preview_team(_extract("libertynote_champions_mc_psyspam.html"))
    assert preview["game"] == "champions"
    assert _names(preview) == ["Indeedee-F", "Armarouge", "Sneasler", "Salamence", "Metagross", "Kingambit"]
    indeedee = preview["pokemon"][0]
    assert indeedee == {"name": "Indeedee-F", "item": "Rocky Helmet", "ability": "Psychic Surge",
                        "spread": "32/0/32/0/2/0"}
    assert preview["warnings"] == []


def test_yakkun_empoleon():
    preview = preview_team(_extract("yakkun_champions_mc_empoleon.html"))
    assert preview["game"] == "champions"
    assert _names(preview) == ["Empoleon", "Mega Salamence", "Archaludon", "Rillaboom", "Mega Tyranitar",
                               "Basculegion"]
    assert preview["pokemon"][0] == {"name": "Empoleon", "item": "Chople Berry", "ability": "Competitive",
                                     "spread": "32/0/0/19/0/15"}


@pytest.mark.parametrize("fixture, name, field, wrong", [
    ("notecom_api_n8175ba307c8d.json", "Azumarill", "item", "Mental Herb"),  # golden: Bright Powder
    ("notecom_api_ne2ad76a9686d.json", "Espathra", "ability", "Unburden"),  # golden: Speed Boost
    ("hatenablog_sv_regi_s40.html", "Whimsicott", "ability", "Shadow Shield"),  # Lunala's ability, from prose
])
def test_prose_near_a_heading_is_never_assigned(fixture, name, field, wrong):
    mon = next(p for p in preview_team(_extract(fixture))["pokemon"] if p["name"] == name)
    assert mon[field] is None, (mon, wrong)


@pytest.mark.parametrize("section, item, ability", [
    ("イエッサン\n持ち物 | ゴツゴツメット\n特性 | サイコメイカー", "Rocky Helmet", "Psychic Surge"),
    ("イエッサン\n| 持ち物 | ゴツゴツメット |\n| 特性 | サイコメイカー |", "Rocky Helmet", "Psychic Surge"),
    ("イエッサン\n持ち物：ゴツゴツメット\n特性「サイコメイカー」", "Rocky Helmet", "Psychic Surge"),
    ("イエッサン @ゴツゴツメット (のんき) サイコメイカー", "Rocky Helmet", "Psychic Surge"),
    ("イエッサン\n@ゴツゴツメット", "Rocky Helmet", None),
    ("イエッサン\nゴツゴツメットを持たせてサイコメイカーで場を作る。", None, None),  # prose
    ("イエッサン\n特性はサイコメイカーではなくせいしんりょく", None, None),  # label without a separator is prose
    ("イエッサン\n持ち物: ゴツゴツメット / オボンのみ\n特性: いかく → サイコメイカー", None, None),  # ambiguous
    ("イエッサン\n本文\nオオニューラ\n持ち物: きあいのタスキ", None, None),  # another Pokemon's section
])
def test_only_explicit_assignments_in_own_section(section, item, ability):
    mon = preview_team(section)["pokemon"][0]
    assert (mon["name"], mon["item"], mon["ability"]) == ("Indeedee", item, ability)


@pytest.mark.parametrize("fixture", ["libertynote_sv_crescendo30.html", "notecom_api_n8175ba307c8d.json"])
def test_sv_fixture_detects_sv_and_invents_nothing(fixture):
    text = _extract(fixture)
    preview = preview_team(text)
    assert preview["game"] in ("sv", None)
    named = {en for *_rest, kind, en in find_names(text) if kind == "pokemon"}
    assert preview["pokemon"] and set(_names(preview)) <= named
    assert all(p["spread"] is None or max(map(int, p["spread"].split("/"))) <= 252 for p in preview["pokemon"])


def test_team_only_in_images_warns():
    preview = preview_team(_extract("notecom_api_ne2ad76a9686d.json"))  # spreads are only in images
    assert len(preview["pokemon"]) == 6
    assert any("images" in w for w in preview["warnings"])


def test_no_headings_warns_team_not_isolated():
    preview = preview_team(_extract("hatenablog_champions_ma_froslass.html"))
    assert any("isolate" in w for w in preview["warnings"])
    assert all(p["item"] is None and p["ability"] is None for p in preview["pokemon"])  # no heading, no guess


def test_fewer_than_six_warns():
    preview = preview_team("イエッサン\n特性 | サイコメイカー\n持ち物 | ゴツゴツメット\n実数値(能力ポイント) | H177(32)-A75-B128↑(32)-C115-D127(2)-S94↓")
    assert _names(preview) == ["Indeedee"] and preview["game"] == "champions"
    assert preview["pokemon"][0]["spread"] == "32/0/32/0/2/0"
    assert any("Only 1 of 6" in w for w in preview["warnings"])


@pytest.mark.parametrize("content", ["", "   \n ", None, 42, ["イエッサン"], "<script>alert(1)</script> あいうえお",
                                     "H" * 50_000],
                         ids=["empty", "blank", "none", "int", "list", "script", "long"])
def test_empty_or_garbage_warns_without_raising(content):
    preview = preview_team(content)
    assert preview["pokemon"] == [] and preview["game"] is None
    assert preview["warnings"]


# --- app wiring ---------------------------------------------------------------------------------------------

CHAMPIONS_RESULT = {
    "title": "Existing Result", "author": "A", "regulation": "Reg MA", "game": "Pokemon Champions",
    "overall_strategy": "Sun offense.",
    "pokemon_team": [{"name": "Incineroar", "held_item": "Sitrus Berry", "evs": "32/0/10/0/24/0",
                      "moves": ["Fake Out"], "stat_system": "SP"}],
}


def _app(**state):
    at = AppTest.from_file(APP, default_timeout=60)
    for key, value in state.items():
        at.session_state[key] = value
    at.run()
    assert not at.exception, at.exception
    return at


def _button(at, label):
    return next(b for b in at.button if b.label == label)


def _markdown(at) -> str:
    return "\n".join(m.value for m in at.markdown)


@pytest.fixture
def psyspam_page():
    text = _extract("libertynote_champions_mc_psyspam.html")
    with mock.patch("core.scraper.ArticleScraper.scrape_article", return_value=text) as scrape, \
            mock.patch("core.analyzer.GeminiVGCAnalyzer") as analyzer_cls:
        yield text, scrape, analyzer_cls


def test_fetch_preview_needs_no_key_never_calls_gemini_and_keeps_results(psyspam_page):
    _text, scrape, analyzer_cls = psyspam_page
    at = _app(analysis_result=CHAMPIONS_RESULT)  # no API key
    at.text_input(key="article_url").input(PSYSPAM_URL)
    _button(at, "Fetch & preview").click()
    at.run()
    assert not at.exception, at.exception
    scrape.assert_called_once_with(PSYSPAM_URL)
    analyzer_cls.assert_not_called()
    assert "Team preview: 6 found" in _markdown(at) and "Indeedee-F" in _markdown(at)
    assert at.session_state["analysis_result"] == CHAMPIONS_RESULT  # preview never replaces results


def test_preview_hidden_when_url_changes(psyspam_page):
    at = _app()
    at.text_input(key="article_url").input(PSYSPAM_URL)
    _button(at, "Fetch & preview").click()
    at.run()
    at.text_input(key="article_url").input("https://example.com/other").run()
    assert "Team preview" not in _markdown(at)


def test_analyze_reuses_previewed_text_for_same_url_only(psyspam_page):
    text, scrape, _cls = psyspam_page
    analyzer = mock.Mock(model_name=f"test-model-{next(_models)}")
    analyzer.analyze_article_with_images.return_value = CHAMPIONS_RESULT
    analyzer.scrape_article.return_value = "other page text"
    at = _app(user_api_key="k", analyzer=analyzer)
    at.text_input(key="article_url").input(PSYSPAM_URL)
    _button(at, "Fetch & preview").click()
    at.run()
    _button(at, "Analyze").click()
    at.run()
    assert not at.exception, at.exception
    analyzer.scrape_article.assert_not_called()
    analyzer.analyze_article_with_images.assert_called_once_with(text, PSYSPAM_URL)

    other = "https://example.com/changed"
    at.text_input(key="article_url").input(other)
    _button(at, "Analyze").click()
    at.run()
    analyzer.scrape_article.assert_called_once_with(other)


def test_text_input_preview_never_calls_analyzer():
    with mock.patch("core.analyzer.GeminiVGCAnalyzer") as analyzer_cls:
        at = _app()
        next(r for r in at.radio if r.label == "Input method").set_value("Article Text").run()
        at.text_area[0].input(_extract("yakkun_champions_mc_empoleon.html")).run()
        assert not at.exception, at.exception
        analyzer_cls.assert_not_called()
    assert "Team preview: 6 found" in _markdown(at) and "Empoleon" in _markdown(at)
