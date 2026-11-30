"""Offline tests for core/spread_parser.py: deterministic EV / Stat Point parsing and the model cross-check.

Formats come from the real-article fixtures in tests/fixtures/sites (URLs in SOURCES.md).
"""

import copy
import re
from pathlib import Path

import pytest
from bs4 import BeautifulSoup

from core.spread_parser import cross_check_spreads, find_spreads

SITES = Path(__file__).parent / "fixtures" / "sites"


def article_text(name: str, encoding: str = "utf-8") -> str:
    soup = BeautifulSoup((SITES / name).read_bytes().decode(encoding, errors="replace"), "html.parser")
    for tag in soup(["script", "style"]):
        tag.decompose()
    return re.sub(r"\n\s*\n+", "\n", soup.get_text("\n"))


def spreads(text: str) -> list:
    return [spread for _pos, spread, _priority in find_spreads(text)]


@pytest.mark.parametrize("text, expected", [
    ("H177(32)-A75-B128↑(32)-C115-D127(2)-S94↓", (32, 0, 32, 0, 2, 0)),
    ("H177(32)-A75-B128\n↑\n(32)-C115-D127(2)-S94\n↓\n技", (32, 0, 32, 0, 2, 0)),  # as HTML-to-text splits it
    ("H163(3)-A72\n↓\n-B120-C193\n↑\n(31)-D100-S127(32)", (3, 0, 0, 31, 0, 32)),
    ("H177(12)-A×↓-B120-C186(244)-D135-S205↑(252)", (12, 0, 0, 244, 0, 252)),
    ("ようき H21 A13 S32↑", (21, 13, 0, 0, 0, 32)),
    ("H32 / C19 / S15", (32, 0, 0, 19, 0, 15)),
    ("HP:32 / 特攻:19 / 素早:15\n(252表示: HP:252 / 特攻:148 / 素早:116)", (32, 0, 0, 19, 0, 15)),
    ("能力ポイント：H32 B1 C32 D1", (32, 0, 1, 32, 1, 0)),
    ("努力値: HP 32 / 特攻 2 / 特防 21 / 素早さ 11", (32, 0, 0, 2, 21, 11)),
    ("努力値: H252 A4 B0 C0 D0 S252", (252, 4, 0, 0, 0, 252)),
    ("努力値: 252-4-0-0-0-252", (252, 4, 0, 0, 0, 252)),
    ("H4 A252 S252", (4, 252, 0, 0, 0, 252)),
    ("実数値: 175-150-100-80-90-200\n努力値: 4-252-0-0-0-252", (4, 252, 0, 0, 0, 252)),
    ("ＨＰ：２５２　／　すばやさ：２５２", (252, 0, 0, 0, 0, 252)),
    ("Ｈ２５２ Ａ４ Ｓ２５２", (252, 4, 0, 0, 0, 252)),
    ("こうげき:252 / ぼうぎょ:4 / とくぼう:252", (0, 252, 4, 0, 252, 0)),
])
def test_formats(text, expected):
    assert spreads(text) == [expected]


@pytest.mark.parametrize("text", [
    "実数値: 175-150-100-80-90-200",  # actual stats are never EVs
    "(252表示: HP:252 / 特攻:148 / 素早:116)",
    "B:A205ドドゲザンのドゲザン87.5%耐え",
    "H1 B1 C18 D14 S32にした場合は",  # an alternative mentioned in prose
    "A：A+1ブレイブバードで、H32B2ニンフィアを確定で倒す。",
    "H30B13振りメガライチュウY",
    "S32", "201-113", "",
])
def test_non_spreads(text):
    assert spreads(text) == []


def _mon(name, spread):
    keys = ("HP", "Attack", "Defense", "Special Attack", "Special Defense", "Speed")
    return {"name": name, "ev_spread": {**dict(zip(keys, spread)), "total": sum(spread)},
            "evs": "/".join(map(str, spread)), "stat_system": "SP"}


def test_liberty_note_indeedee_is_corrected():
    content = article_text("libertynote_champions_mc_psyspam.html")
    result = {"game": "Champions", "translation_notes": "", "pokemon_team": [
        _mon("Indeedee-F", (32, 0, 2, 0, 32, 0)),  # model swapped Def / SpD
        _mon("Sneasler", (0, 32, 2, 0, 0, 32)),  # already right
        _mon("Salamence", (1, 0, 0, 18, 15, 32)),
    ]}
    expected_untouched = copy.deepcopy(result["pokemon_team"][1:])
    out = cross_check_spreads(result, content)
    indeedee = out["pokemon_team"][0]
    assert indeedee["evs"] == "32/0/32/0/2/0"
    assert indeedee["ev_spread"]["Defense"] == 32 and indeedee["ev_spread"]["total"] == 66
    assert out["pokemon_team"][1:] == expected_untouched
    assert "Indeedee-F" in out["translation_notes"] and "Sneasler" not in out["translation_notes"]
    assert out["spread_corrections"] == ["Indeedee-F: 32/0/2/0/32/0 -> 32/0/32/0/2/0"]


def test_yakkun_empoleon_is_corrected_schema_shape():
    content = article_text("yakkun_champions_mc_empoleon.html", "euc-jp")
    keys = ("hp", "attack", "defense", "special_attack", "special_defense", "speed")
    result = {"game": "Champions", "translation_notes": "Model note", "pokemon_team": [
        {"name": "Empoleon", "ev_spread": dict(zip(keys, (32, 0, 0, 15, 0, 19))), "evs": "32/0/0/15/0/19"},
        {"name": "Mega Salamence", "ev_spread": dict(zip(keys, (2, 0, 0, 32, 0, 32))), "evs": "2/0/0/32/0/32"},
    ]}
    out = cross_check_spreads(result, content)
    assert out["pokemon_team"][0]["ev_spread"] == dict(zip(keys, (32, 0, 0, 19, 0, 15)))
    assert out["pokemon_team"][0]["evs"] == "32/0/0/19/0/15"
    assert out["pokemon_team"][1]["evs"] == "2/0/0/32/0/32"
    assert out["translation_notes"].startswith("Model note | Stat Points corrected")


def test_prose_mentions_do_not_own_spreads():
    content = "ガブリアス\nガオガエンに強い。\nEVs: H4 A252 S252"
    team = [_mon("Incineroar", (252, 0, 4, 0, 252, 0)), _mon("Garchomp", (0, 0, 0, 0, 0, 0))]
    out = cross_check_spreads({"game": "Scarlet/Violet", "pokemon_team": team}, content)
    assert out["pokemon_team"][0]["evs"] == "252/0/4/0/252/0"
    assert out["pokemon_team"][1]["evs"] == "4/252/0/0/0/252"
    # Structured entry lines also start a section.
    for heading in ("### ガブリアス", "ガブリアス @ こだわりスカーフ", "| ガブリアス | こだわりスカーフ |", "【ガブリアス】"):
        out = cross_check_spreads({"game": "Scarlet/Violet", "pokemon_team": [_mon("Garchomp", (0,) * 6)]},
                                  f"{heading}\nH4 A252 S252")
        assert out["pokemon_team"][0]["evs"] == "4/252/0/0/0/252", heading


@pytest.mark.parametrize("content", [
    "ピカチュウ\n実数値\nH110 A75 B60 C70 D70 S110",
    "ピカチュウ<br>実数値<br>H110 A75 B60 C70 D70 S110",
    "ピカチュウ\nステータス\n性格: おくびょう\nH110 A75 B60 C70 D70 S110",
])
def test_actual_stats_under_a_separate_label_are_not_evs(content):
    out = cross_check_spreads({"game": "Scarlet/Violet", "pokemon_team": [_mon("Pikachu", (4, 0, 0, 252, 0, 252))]},
                              content)
    assert out["pokemon_team"][0]["evs"] == "4/0/0/252/0/252" and "spread_corrections" not in out


def test_br_html_separated_label_and_values():
    html = "<p>ピカチュウ<br>実数値<br>H110 A75 B60 C70 D70 S110<br>努力値<br>H4 C252 S252</p>"
    text = BeautifulSoup(html, "html.parser").get_text("\n")
    assert spreads(text) == [(4, 0, 0, 252, 0, 252)]


def test_forms_are_not_merged():
    content = "イエッサン♀\nH32 B32 D2"
    out = cross_check_spreads({"game": "Champions", "pokemon_team": [_mon("Indeedee", (32, 0, 0, 0, 0, 0))]}, content)
    assert out["pokemon_team"][0]["evs"] == "32/0/0/0/0/0"  # a female spread never lands on the male
    out = cross_check_spreads({"game": "Champions", "pokemon_team": [_mon("Indeedee-F", (32, 0, 0, 0, 0, 0))]},
                              content)
    assert out["pokemon_team"][0]["evs"] == "32/0/32/0/2/0"
    out = cross_check_spreads({"game": "Champions", "pokemon_team": [_mon("Mega Salamence", (0,) * 6)]},
                              "メガボーマンダ\nH2 C32 S32")
    assert out["pokemon_team"][0]["evs"] == "2/0/0/32/0/32"  # Megas fold into the base species


def test_ambiguous_or_out_of_range_spreads_are_left_alone():
    model = (4, 0, 0, 0, 0, 0)
    two_spreads = "ガブリアス\nH32 A2 S32\nH2 A32 S32"  # two different spreads under one heading
    out = cross_check_spreads({"game": "Champions", "pokemon_team": [_mon("Garchomp", model)]}, two_spreads)
    assert out["pokemon_team"][0]["evs"] == "4/0/0/0/0/0" and "spread_corrections" not in out
    ev_sized = "ガブリアス\nH4 A252 S252"  # EVs can't be Champions Stat Points
    out = cross_check_spreads({"game": "Champions", "pokemon_team": [_mon("Garchomp", model)]}, ev_sized)
    assert out["pokemon_team"][0]["evs"] == "4/0/0/0/0/0"
    out = cross_check_spreads({"game": "Scarlet/Violet", "pokemon_team": [_mon("Garchomp", model)]}, ev_sized)
    assert out["pokemon_team"][0]["evs"] == "4/252/0/0/0/252"
    out = cross_check_spreads({"game": "Scarlet/Violet", "pokemon_team": [_mon("ガブリアス", model)]}, ev_sized)
    assert out["pokemon_team"][0]["evs"] == "4/252/0/0/0/252"  # a name the model left in Japanese still matches


@pytest.mark.parametrize("result, content", [
    (None, "H4 A252 S252"), ({}, None), ({"pokemon_team": "abc"}, "x"), ("not a dict", "x"),
    ({"game": None, "pokemon_team": [None, 5, {"name": None}, {"name": "ガブリアス", "ev_spread": "?"}]},
     "ガブリアス\nH4 A252 S252"),
    ({"pokemon_team": [{"name": "Garchomp", "ev_spread": {"HP": "x"}, "evs": None}]}, "\x00�" * 50),
])
def test_never_raises(result, content):
    cross_check_spreads(result, content)
