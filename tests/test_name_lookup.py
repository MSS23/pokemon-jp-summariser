"""Offline tests for data/name_lookup.py: JP -> official English names and the article name glossary.

Fixtures are real articles (tests/fixtures/sites, URLs in SOURCES.md); yakkun.com is EUC-JP.
"""

import re
from pathlib import Path

from bs4 import BeautifulSoup

from data.name_lookup import build_name_glossary, lookup, to_english

SITES = Path(__file__).parent / "fixtures" / "sites"


def article_text(name: str, encoding: str = "utf-8") -> str:
    soup = BeautifulSoup((SITES / name).read_bytes().decode(encoding, errors="replace"), "html.parser")
    for tag in soup(["script", "style"]):
        tag.decompose()
    return re.sub(r"\n\s*\n+", "\n", soup.get_text("\n"))


def glossary_pairs(block: str) -> dict:
    pairs = {}
    for line in block.splitlines()[1:]:
        for entry in line.split(": ", 1)[1].split(", "):
            jp, en = entry.split("=", 1)
            pairs[jp] = en
    return pairs


def test_kana_variants_and_kanji():
    assert lookup("きせきのたね") == lookup("きせきのタネ") == "Miracle Seed"
    assert lookup("ネコダマシ") == lookup("ねこだまし") == lookup("猫騙し") == "Fake Out"
    assert lookup("ようき") == lookup("陽気") == "Jolly"
    assert lookup("ようき", "nature") == "Jolly" and lookup("ようき", "move") is None
    assert lookup("ガブリアス", "pokemon") == "Garchomp"
    assert lookup("しんがん") == "Mind's Eye"  # Showdown spells items/moves/abilities with ASCII '


def test_forms_and_shorthand():
    assert lookup("イエッサン♀") == "Indeedee-F" and lookup("イエッサン（メス）") == "Indeedee-F"
    assert lookup("イエッサン♂") == "Indeedee" and lookup("イダイトウ♀") == "Basculegion-F"
    assert lookup("ウォッシュロトム") == lookup("水ロトム") == "Rotom-Wash"
    assert lookup("ヒスイウインディ") == lookup("ウインディ(ヒスイ)") == "Arcanine-Hisui"
    assert lookup("アローラキュウコン") == "Ninetales-Alola"
    assert lookup("黒馬バドレックス") == lookup("黒バド") == "Calyrex-Shadow"
    assert lookup("水ウーラオス") == "Urshifu-Rapid-Strike"
    assert lookup("ガチグマ(アカツキ)") == "Ursaluna-Bloodmoon"
    assert lookup("ランドロス") == lookup("化身ランドロス") == "Landorus"  # plain name = base forme
    assert lookup("霊獣ランドロス") == "Landorus-Therian" and lookup("ボルトロス") == "Thundurus"


def test_gender_forms():
    assert lookup("ニャオニクス♀") == "Meowstic-F" and lookup("ニャオニクス♂") == "Meowstic"
    assert lookup("パフュートン♀") == "Oinkologne-F" and lookup("イダイトウ(メス)") == "Basculegion-F"
    assert lookup("カバルドン♀") == "Hippowdon"  # cosmetic gender difference: dropped


def test_glossary_to_validator_round_trip_keeps_forms():
    from core.pokemon_validator import PokemonValidator

    validator = PokemonValidator()
    for jp, en in [("ランドロス", "Landorus"), ("霊獣ランドロス", "Landorus-Therian"), ("トルネロス", "Tornadus"),
                   ("ボルトロス(れいじゅうフォルム)", "Thundurus-Therian")]:
        assert glossary_pairs(build_name_glossary(f"{jp}\n"))[jp] == en
        assert validator._correct_pokemon_name(jp) == en
        assert validator._correct_pokemon_name(en) == en  # English names are never re-formed


def test_mega_names_and_stones():
    assert lookup("メタグロスナイト") == "Metagrossite"
    assert lookup("ライチュウナイトY") == lookup("ライチュウナイトＹ") == "Raichunite Y"
    assert lookup("ガブリアスナイトＺ") == "Garchompite Z"
    assert lookup("メガボーマンダ") == "Mega Salamence" and lookup("メガライチュウY") == "Mega Raichu Y"


def test_to_english_leaves_english_and_unknown_alone():
    assert to_english("Garchomp", "pokemon") == "Garchomp"
    assert to_english("ドドゲザン", "pokemon") == "Kingambit"
    assert to_english("きあいのタスキ", "item") == "Focus Sash"
    assert to_english("ほげほげ", "move") == "ほげほげ"
    assert to_english(None, "move") is None and lookup("") is None


def test_glossary_liberty_note_team():
    block = build_name_glossary(article_text("libertynote_champions_mc_psyspam.html"))
    assert block.startswith("## NAME GLOSSARY") and len(block) <= 6000
    pokemon = set(glossary_pairs(block).values())
    assert {"Indeedee-F", "Armarouge", "Sneasler", "Salamence", "Metagross", "Kingambit"} <= pokemon
    pairs = glossary_pairs(block)
    assert pairs["ボーマンダナイト"] == "Salamencite" and pairs["のんき"] == "Relaxed"


def test_glossary_yakkun_team_euc_jp():
    block = build_name_glossary(article_text("yakkun_champions_mc_empoleon.html", "euc-jp"))
    pairs = glossary_pairs(block)
    assert {"Empoleon", "Salamence", "Archaludon", "Rillaboom", "Tyranitar", "Basculegion"} <= set(pairs.values())
    # Everyday words / rank names that collide with species, items or abilities stay out.
    for jp in ("マスターボール", "ハイパーボール", "ルビー", "サファイア", "せいかく"):
        assert jp not in pairs


def test_glossary_skips_false_positives():
    assert build_name_glossary("性格(せいかく)はゴーストタイプのプラス補正") == ""
    assert build_name_glossary("たまたま勝てた") == ""
    assert build_name_glossary("") == "" and build_name_glossary(None) == ""
    block = build_name_glossary("ドドゲザンのドゲザン、ガブリアスZ")
    assert glossary_pairs(block) == {"ドドゲザン": "Kingambit", "ドゲザン": "Kowtow Cleave", "ガブリアス": "Garchomp"}


def test_validator_translates_leftover_japanese():
    from core.pokemon_validator import PokemonValidator

    result = {"translation_notes": "", "pokemon_team": [
        {"name": "メガボーマンダ", "held_item": "Not specified", "ability": "いかく", "nature": "おくびょう",
         "tera_type": "Not specified", "moves": ["りゅうせいぐん", "Protect", "おいかぜ"]},
        {"name": "イエッサン♀", "held_item": "サイコシード", "ability": "Psychic Surge", "moves": []},
    ]}
    team = PokemonValidator().fix_pokemon_name_translations(result)["pokemon_team"]
    assert team[0] == {"name": "Salamence", "held_item": "Salamencite", "ability": "Intimidate", "nature": "Timid",
                       "tera_type": "Not specified", "moves": ["Draco Meteor", "Protect", "Tailwind"]}
    assert team[1]["name"] == "Indeedee-F" and team[1]["held_item"] == "Psychic Seed"


def test_glossary_ignores_hiragana_prose_for_species():
    # Seen live in https://note.com/aoniovgc_2023/n/n8175ba307c8d: hiragana prose folded onto katakana species
    assert build_name_glossary("るりりと遊んだ。らったと言った") == ""
    block = build_name_glossary("ルリリとラッタ、ランドロス(れいじゅうフォルム)")
    for pair in ("ルリリ=Azurill", "ラッタ=Raticate", "ランドロス(れいじゅうフォルム)="):
        assert pair in block, pair
    # Moves/items/natures keep kana folding: written in hiragana or katakana
    assert "まもる=Protect" in build_name_glossary("まもるを選択")
    assert "マモル=Protect" in build_name_glossary("マモルを選択")
    assert "ヒカエメ=Modest" in build_name_glossary("ヒカエメ")
