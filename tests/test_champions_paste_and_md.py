"""Offline tests: Pokemon Champions Showdown paste syntax and the Mega Stone / Regulation M-D lists.

Paste syntax (official Pokemon Showdown, master branch):
- sim/TEAMS.md: the packed EVS field "represent AVs in Pokemon Let's Go and Stat Points in Pokemon Champions".
  https://github.com/smogon/pokemon-showdown/blob/master/sim/TEAMS.md
- sim/teams.ts: PokemonSet.evs is "Also used to store AVs for Let's Go and Stat Points for Champions".
  exportSet always writes "EVs: ..." (there is no "SPs:" line, and import has no "SPs:" handler);
  useStatPoints only suppresses "Tera Type"; Teams.import defaults to level 100, so Champions sets need "Level: 50".
  https://github.com/smogon/pokemon-showdown/blob/master/sim/teams.ts
- sim/team-validator.ts: the champions mod caps each stat at 32 Stat Points and forces 31 IVs (so IVs are omitted).
  https://github.com/smogon/pokemon-showdown/blob/master/sim/team-validator.ts

Mega Stones: Showdown data/items.ts names and Pokemon HOME news for M-A (page 751), M-B (776), M-C (816).

Regulation M-D (2 Dec 2026 02:00 UTC to 3 Mar 2027 01:59 UTC):
- https://champions-news.pokemon-home.com/en/page/878.html
- https://www.pokemon.com/us/news/regulation-set-m-d-is-coming-to-pokemon-champions
- https://www.serebii.net/pokemonchampions/rankedbattle/regulationm-d.shtml
- Stones: https://bulbapedia.bulbagarden.net/wiki/Heatranite, https://bulbapedia.bulbagarden.net/wiki/Tatsugirinite

Open question (30 Nov 2026): Pokemon.com says M-D adds 24 Pokemon and four Mega Evolutions but names only
Mega Heatran and Mega Tatsugiri. Serebii lists Mega Tatsugiri three times (Curly / Droopy / Stretchy), which with
Mega Heatran makes four. If the other two Megas are not the Tatsugiri forms, they are not public yet, so they are
deliberately not listed here.
"""

from core.prompts import ANALYSIS_PROMPT, JAPANESE_MEGA_NAMES, MEGA_STONES
from utils.utils import create_pokepaste

STONES = {mega: (base, stone) for mega, base, stone, _ in MEGA_STONES}


def _mon(name, item, evs, stat_system, tera="Not specified", **spread):
    return dict(name=name, held_item=item, ability="Cursed Body", nature="Modest", tera_type=tera,
                evs=evs, stat_system=stat_system, ev_spread=spread, moves=["Shadow Ball"])


GENGAR_SP = _mon("Gengar", "Gengarite", "32/0/0/2/21/11", "SP",
                 **{"HP": 32, "Special Attack": 2, "Special Defense": 21, "Speed": 11})


def test_champions_paste_matches_showdown():
    paste = create_pokepaste([GENGAR_SP])
    assert paste.splitlines()[2:] == [
        "Gengar @ Gengarite",
        "Ability: Cursed Body",
        "Level: 50",
        "EVs: 32 HP / 2 SpA / 21 SpD / 11 Spe",
        "Modest Nature",
        "- Shadow Ball",
    ]
    for absent in ["SPs:", "Tera Type", "IVs:", "252"]:
        assert absent not in paste


def test_champions_paste_drops_tera_even_if_set():
    assert "Tera Type" not in create_pokepaste([{**GENGAR_SP, "tera_type": "Ghost"}])


def test_scarlet_violet_paste_unchanged():
    mon = _mon("Flutter Mane", "Booster Energy", "4/0/0/252/0/252", "EV", tera="Fairy",
               **{"HP": 4, "Special Attack": 252, "Speed": 252})
    paste = create_pokepaste([mon])
    assert "EVs: 4 HP / 252 SpA / 252 Spe" in paste
    assert "Tera Type: Fairy" in paste and "Level:" not in paste


def test_new_mega_pastes_are_showdown_shaped():
    for name, item in [("Garchomp", "Garchompite Z"), ("Heatran", "Heatranite"),
                       ("Tatsugiri", "Tatsugirinite"), ("Tatsugiri-Droopy", "Tatsugirinite")]:
        lines = create_pokepaste([{**GENGAR_SP, "name": name, "held_item": item}]).splitlines()
        assert lines[2] == f"{name} @ {item}" and lines[4] == "Level: 50"


def test_prompt_lists_new_megas_and_md_pokemon():
    for needle in ["Garchompite Z", "Lucarionite Z", "Absolite Z", "Golisopite", "Baxcalibrite", "Heatranite",
                   "Tatsugirinite", "Heatran", "Dondozo", "Tatsugiri", "Mega Heatran", "Mega Tatsugiri",
                   "Tatsugiri-Droopy", "Tatsugiri-Stretchy", "M-D", "ヘイラッシャ"]:
        assert needle in ANALYSIS_PROMPT, needle
    assert "{" + "MEGA_STONE_LIST}" not in ANALYSIS_PROMPT
    assert "Tatsugirite" not in ANALYSIS_PROMPT and "Starmite" not in ANALYSIS_PROMPT


def test_mega_stone_spellings():
    expected = {
        "Mega Starmie": ("Starmie", "Starminite"), "Mega Feraligatr": ("Feraligatr", "Feraligite"),
        "Mega Raichu X": ("Raichu", "Raichunite X"), "Mega Raichu Y": ("Raichu", "Raichunite Y"),
        "Mega Garchomp Z": ("Garchomp", "Garchompite Z"), "Mega Lucario Z": ("Lucario", "Lucarionite Z"),
        "Mega Absol Z": ("Absol", "Absolite Z"), "Mega Heatran": ("Heatran", "Heatranite"),
        "Mega Tatsugiri": ("Tatsugiri", "Tatsugirinite"), "Mega Floette": ("Floette-Eternal", "Floettite"),
        "Mega Baxcalibur": ("Baxcalibur", "Baxcalibrite"), "Mega Golisopod": ("Golisopod", "Golisopite"),
    }
    for mega, pair in expected.items():
        assert STONES[mega] == pair, mega
    assert len(STONES) == len(MEGA_STONES) == 83  # 59 M-A + 16 M-B + 6 M-C + 2 named M-D, no duplicates
    assert {reg for *_, reg in MEGA_STONES} == {"M-A", "M-B", "M-C", "M-D"}


def test_japanese_mega_names_resolve_to_known_stones():
    assert set(JAPANESE_MEGA_NAMES.values()) <= set(STONES)
    assert STONES[JAPANESE_MEGA_NAMES["メガガブリアスＺ"]][1] == "Garchompite Z"
    assert STONES[JAPANESE_MEGA_NAMES["メガガブリアス"]][1] == "Garchompite"
    assert '- メガシャリタツ → "Tatsugiri" @ "Tatsugirinite"' in ANALYSIS_PROMPT
