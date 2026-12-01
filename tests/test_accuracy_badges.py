"""Offline tests for result["accuracy"] (core.spread_parser.cross_check_spreads) and its card badges."""

import pytest

from core.spread_parser import cross_check_spreads
from ui.components import accuracy_badge_html

# A liberty-note style section (tests/fixtures/sites/libertynote_champions_mc_psyspam.html).
ARTICLE = (
    "個別解説\n"
    "イエッサン\n特性 | サイコメイカー\n実数値(能力ポイント) | H177(32)-A75-B128↑(32)-C115-D127(2)-S94↓\n"
    "オオニューラ\n特性 | かるわざ\n実数値(能力ポイント) | H155-A152(32)-B82(2)-C×-D100-S172↑(32)\n"
    "ボーマンダ\n特性 | いかく\n画像参照\n"
)
_KEYS = ("HP", "Attack", "Defense", "Special Attack", "Special Defense", "Speed")


def _mon(name, spread):
    return {"name": name, "ev_spread": {**dict(zip(_KEYS, spread)), "total": sum(spread)},
            "evs": "/".join(map(str, spread)), "stat_system": "SP"}


def _check(*team):
    return cross_check_spreads({"game": "Champions", "pokemon_team": list(team)}, ARTICLE)


def test_matched_corrected_missing_in_team_order():
    out = _check(_mon("Indeedee-F", (32, 0, 2, 0, 32, 0)),  # model swapped Def / SpD
                 _mon("Sneasler", (0, 32, 2, 0, 0, 32)),
                 _mon("Salamence", (1, 0, 0, 18, 15, 32)))  # article has no spread for it
    assert out["accuracy"] == [
        {"name": "Indeedee-F", "name_source": "glossary", "spread_status": "corrected",
         "before": "32/0/2/0/32/0", "after": "32/0/32/0/2/0"},
        {"name": "Sneasler", "name_source": "glossary", "spread_status": "matched"},
        {"name": "Salamence", "name_source": "glossary", "spread_status": "missing"},
    ]


def test_name_source_model_when_article_never_names_it():
    out = _check(_mon("Garchomp", (32, 32, 0, 0, 0, 2)))
    assert out["accuracy"] == [{"name": "Garchomp", "name_source": "model", "spread_status": "missing"}]


def test_spread_corrections_and_notes_unchanged():
    out = _check(_mon("Indeedee-F", (32, 0, 2, 0, 32, 0)), _mon("Sneasler", (0, 32, 2, 0, 0, 32)))
    assert out["spread_corrections"] == ["Indeedee-F: 32/0/2/0/32/0 -> 32/0/32/0/2/0"]
    assert out["translation_notes"] == "Stat Points corrected from the article text: Indeedee-F: 32/0/2/0/32/0 -> 32/0/32/0/2/0"
    assert out["pokemon_team"][0]["evs"] == "32/0/32/0/2/0"


def test_model_without_spread_is_corrected_from_none():
    out = _check({"name": "Indeedee-F", "evs": "Not specified"})
    assert out["accuracy"][0] == {"name": "Indeedee-F", "name_source": "glossary", "spread_status": "corrected",
                                  "before": "none", "after": "32/0/32/0/2/0"}


@pytest.mark.parametrize("result, content", [
    (None, ARTICLE), ({"pokemon_team": "x"}, ARTICLE), ({"game": "Champions", "pokemon_team": [None, 3]}, None),
    ({"game": "Champions", "pokemon_team": [{"name": None, "ev_spread": "bad"}]}, ARTICLE),
])
def test_never_raises(result, content):
    out = cross_check_spreads(result, content)
    if isinstance(out, dict) and isinstance(out.get("pokemon_team"), list):
        assert all(e["spread_status"] == "missing" for e in out["accuracy"])


@pytest.mark.parametrize("status, label, cls", [
    ("matched", "Matched article", "acc-badge--matched"),
    ("corrected", "Corrected from article", "acc-badge--corrected"),
    ("missing", "Unverified", "acc-badge--unverified"),
    ("bogus", "Unverified", "acc-badge--unverified"),  # unknown never looks verified
])
def test_badge_html(status, label, cls):
    html = accuracy_badge_html({"name": "X", "name_source": "glossary", "spread_status": status,
                                "before": "1/2/3/4/5/6", "after": "6/5/4/3/2/1"})
    assert f">{label}</span>" in html and cls in html
    assert ("Matched" in html) == (status == "matched")


def test_badge_absent_without_entry():
    assert accuracy_badge_html(None) == "" and accuracy_badge_html("matched") == ""


def test_results_page_shows_badges_corrections_and_share():
    from pathlib import Path
    from streamlit.testing.v1 import AppTest

    result = _check(_mon("Indeedee-F", (32, 0, 2, 0, 32, 0)), _mon("Sneasler", (0, 32, 2, 0, 0, 32)),
                    _mon("Salamence", (1, 0, 0, 18, 15, 32)))
    result.update(title="Psyspam", regulation="Reg M-C")
    at = AppTest.from_file(str(Path(__file__).resolve().parent.parent / "app.py"), default_timeout=60)
    at.session_state["user_api_key"] = "k"
    at.session_state["analysis_result"] = result
    at.run()
    assert not at.exception, at.exception
    md = "\n".join(m.value for m in at.markdown)
    assert all(label in md for label in ("Matched article", "Corrected from article", "Unverified"))
    assert "Indeedee-F: 32/0/2/0/32/0 → 32/0/32/0/2/0" in md
    assert any(c.value.startswith("**Psyspam**") for c in at.code)  # Discord share block


def test_badge_escapes_text():
    html = accuracy_badge_html({"name": "<b>", "name_source": "model", "spread_status": "corrected",
                                "before": '"><script>alert(1)</script>', "after": "<img src=x>"})
    assert "<script>" not in html and "<img" not in html
    assert "&lt;script&gt;" in html and "Name not found in the article text." in html
