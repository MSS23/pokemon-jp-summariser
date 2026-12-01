"""Offline tests for the share pack (ui.components.format_share_text) and the sample-article quick-fill."""

import re
import sys
from pathlib import Path
from unittest import mock

from streamlit.testing.v1 import AppTest

import ui.components as components
from ui.components import format_share_text
from ui.samples import SAMPLE_ARTICLES

ROOT = Path(__file__).resolve().parent.parent
APP = str(ROOT / "app.py")
URL = "https://liberty-note.com/2026/10/06/gc2027-1-131th/"


def _mon(name, item="Sitrus Berry"):
    return {"name": name, "held_item": item}


RESULT = {
    "title": "Psyspam Violence", "game": "Pokemon Champions", "regulation": "Reg M-C",
    "overall_strategy": "Psychic Terrain hyper offense.",
    "pokemon_team": [_mon(n) for n in ("Indeedee-F", "Armarouge", "Sneasler", "Salamence", "Metagross",
                                       "Kingambit", "Extra")],
}


def test_full_team():
    share = format_share_text(RESULT, URL)
    md = share["discord_md"].split("\n")
    assert md[0] == "**Psyspam Violence**" and md[1] == "Pokémon Champions · Reg M-C"
    assert md[2:8] == [f"- {n} @ Sitrus Berry" for n in ("Indeedee-F", "Armarouge", "Sneasler", "Salamence",
                                                          "Metagross", "Kingambit")]
    assert "Extra" not in share["discord_md"] and "Extra" not in share["compact"]  # up to 6
    assert md[8] == "> Psychic Terrain hyper offense." and md[9] == f"Source: <{URL}>"
    compact = share["compact"].split("\n")
    assert compact[0] == "Psyspam Violence (Pokémon Champions · Reg M-C)"
    assert compact[1].startswith("Indeedee-F @ Sitrus Berry / Armarouge @ Sitrus Berry")
    assert compact[-1] == URL


def test_missing_items_and_strategy():
    result = {"title": "T", "game": "Scarlet/Violet", "regulation": "Not specified", "overall_strategy": "",
              "pokemon_team": [_mon("Miraidon", "Not specified"), _mon("Ogerpon", None), _mon("Rillaboom", "")]}
    share = format_share_text(result, "")
    assert "- Miraidon\n- Ogerpon\n- Rillaboom" in share["discord_md"]
    assert " @ " not in share["discord_md"] and ">" not in share["discord_md"]
    assert "Source" not in share["discord_md"]
    assert share["compact"] == "T (Scarlet/Violet)\nMiraidon / Ogerpon / Rillaboom"


def test_placeholder_strategy_and_long_strategy():
    assert "> " not in format_share_text({**RESULT, "overall_strategy": "Strategy not specified"}, URL)["discord_md"]
    share = format_share_text({**RESULT, "overall_strategy": "word " * 100}, URL)
    line = next(ln for ln in share["discord_md"].split("\n") if ln.startswith("> "))
    assert len(line) <= 202 and line.endswith("…")


def test_game_labels():
    assert format_share_text({"game": "Champions", "regulation": "Reg MA"}, "")["discord_md"].split("\n")[1] \
        == "Pokémon Champions · Reg MA"
    assert format_share_text({"game": "Pokemon Scarlet & Violet"}, "")["discord_md"].split("\n")[1] == "Scarlet/Violet"
    assert format_share_text({}, "")["discord_md"] == "**VGC Team**"


def test_injection_is_neutralised():
    result = {
        "title": "<script>alert(1)</script> @everyone",
        "game": "Champions", "regulation": "@here",
        "overall_strategy": "line one\n\nline two `rm -rf` **bold** <@123> <@&456>",
        "pokemon_team": [_mon("Incineroar\n@everyone", "Sitrus `Berry`"), _mon("<img src=x>")],
    }
    share = format_share_text(result, "https://ex.com/a b\n<c>`d`")
    md, compact = share["discord_md"], share["compact"]
    for text in share.values():
        assert "@everyone" not in text and "@here" not in text
    # Discord: every < > ` from the fields is backslash-escaped (only our own "Source: <url>" stays bare).
    assert not re.search(r"(?<!\\)[<>`]", md.rsplit("\n", 1)[0].replace("\n> ", "\n"))
    assert not re.search(r"[<>`]", compact)  # plain text: dropped
    assert "\\<script\\>" in md and "\\`rm -rf\\`" in md and "\\*\\*bold\\*\\*" in md
    assert "line one line two" in md  # newlines inside a field are collapsed
    assert "- Incineroar @​everyone @ Sitrus \\`Berry\\`" in md
    assert md.endswith("Source: <https://ex.com/abcd>")
    assert len(md.split("\n")) == 6  # title, label, 2 Pokemon, strategy, source: no field added lines


def test_non_http_url_dropped():
    assert "javascript" not in str(format_share_text(RESULT, "javascript:alert(1)"))


# --- sample quick-fill ----------------------------------------------------------------------------------------

def test_samples_mirror_the_smoke_scrape_reference_list():
    sys.path.insert(0, str(ROOT / "scripts"))
    try:
        from _reference import REFERENCE_CASES
    finally:
        sys.path.remove(str(ROOT / "scripts"))
    assert [s["url"] for s in SAMPLE_ARTICLES] == [c["url"] for c in REFERENCE_CASES]
    assert [s["site"] for s in SAMPLE_ARTICLES] == [c["site"] for c in REFERENCE_CASES]
    assert all(s["title"] and s["game"] in ("champions", "sv") for s in SAMPLE_ARTICLES)


def test_fill_callback_sets_only_the_url_state():
    state = {"analysis_result": {"title": "kept"}}
    with mock.patch.object(components.st, "session_state", state):
        components.fill_sample_url(SAMPLE_ARTICLES[3]["url"])
    assert state == {"analysis_result": {"title": "kept"}, "article_url": SAMPLE_ARTICLES[3]["url"]}


def test_quick_fill_button_fills_url_without_analysing():
    with mock.patch("core.analyzer.GeminiVGCAnalyzer") as analyzer_cls, \
            mock.patch("core.scraper.ArticleScraper.scrape_article") as scrape:
        at = AppTest.from_file(APP, default_timeout=60)
        at.session_state["user_api_key"] = "k"
        at.run()
        next(b for b in at.button if b.label == SAMPLE_ARTICLES[0]["title"]).click()
        at.run()
        assert not at.exception, at.exception
        assert at.text_input(key="article_url").value == SAMPLE_ARTICLES[0]["url"]
        analyzer_cls.assert_not_called()
        scrape.assert_not_called()
        assert not at.session_state["analysis_result"]
