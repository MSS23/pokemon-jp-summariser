"""Japanese -> official English names for Pokemon, moves, items, abilities, natures and types.

Base data: src/data/jp_en_names.json, generated from PokeAPI's CSVs (github.com/PokeAPI/pokeapi, data/v2/csv,
commit de6760be38b60a3024f1d9054330ff265f0dc619; BSD-3-Clause, notice kept in the file's `_source` block).
PokeAPI only has species names, so forms, VGC shorthand and common kanji spellings are added below by hand.
English names follow Pokemon Showdown (data/pokedex.ts, data/items.ts), because that is what the paste exporter needs.

Public API (src/core/analyzer.py codes against these):
- lookup(jp, kind=None) -> English name or None
- to_english(name, kind) -> English name, or the input unchanged when it is already English or unknown
- build_name_glossary(text) -> compact prompt block of the names found in an article ("" if none)
"""

import json
import re
import unicodedata
from functools import lru_cache
from pathlib import Path
from typing import Dict, List, Optional, Tuple

_DATA_FILE = Path(__file__).with_name("jp_en_names.json")
_KINDS = ("pokemon", "moves", "items", "abilities", "natures", "types")
_KIND_ALIASES = {
    "pokemon": "pokemon", "species": "pokemon", "name": "pokemon",
    "move": "moves", "moves": "moves",
    "item": "items", "items": "items", "held_item": "items",
    "ability": "abilities", "abilities": "abilities",
    "nature": "natures", "natures": "natures",
    "type": "types", "types": "types", "tera_type": "types",
}
_GLOSSARY_LABELS = (("pokemon", "Pokemon"), ("moves", "Moves"), ("items", "Items"),
                    ("abilities", "Abilities"), ("natures", "Natures"))
_MAX_ENTRIES, _MAX_CHARS = 150, 6000

# --- Hand-written forms and shorthand (Showdown species names, data/pokedex.ts; JP form names from Bulbapedia) ---
POKEMON_FORM_OVERRIDES = {
    # Gender forms with different stats/abilities (Showdown: male = base species, female = "-F"). Other species'
    # ♀/♂ is cosmetic and is dropped in lookup().
    "イエッサン♀": "Indeedee-F", "イエッサン(メス)": "Indeedee-F",
    "イエッサン♂": "Indeedee", "イエッサン(オス)": "Indeedee",
    "イダイトウ♀": "Basculegion-F", "イダイトウ(メス)": "Basculegion-F",
    "イダイトウ♂": "Basculegion", "イダイトウ(オス)": "Basculegion",
    "ニャオニクス♀": "Meowstic-F", "ニャオニクス(メス)": "Meowstic-F",
    "ニャオニクス♂": "Meowstic", "ニャオニクス(オス)": "Meowstic",
    "パフュートン♀": "Oinkologne-F", "パフュートン(メス)": "Oinkologne-F",
    "パフュートン♂": "Oinkologne", "パフュートン(オス)": "Oinkologne",
    # Rotom appliances (full names and the common type shorthand)
    "ヒートロトム": "Rotom-Heat", "火ロトム": "Rotom-Heat",
    "ウォッシュロトム": "Rotom-Wash", "水ロトム": "Rotom-Wash",
    "フロストロトム": "Rotom-Frost", "氷ロトム": "Rotom-Frost",
    "スピンロトム": "Rotom-Fan", "カットロトム": "Rotom-Mow", "草ロトム": "Rotom-Mow",
    # Forces of Nature: 霊獣 = Therian, 化身 = Incarnate (Showdown's base forme); a bare name stays the base forme.
    "霊獣ランドロス": "Landorus-Therian", "ランドロス(れいじゅうフォルム)": "Landorus-Therian",
    "化身ランドロス": "Landorus", "ランドロス(けしんフォルム)": "Landorus",
    "霊獣トルネロス": "Tornadus-Therian", "トルネロス(れいじゅうフォルム)": "Tornadus-Therian",
    "化身トルネロス": "Tornadus", "トルネロス(けしんフォルム)": "Tornadus",
    "霊獣ボルトロス": "Thundurus-Therian", "ボルトロス(れいじゅうフォルム)": "Thundurus-Therian",
    "化身ボルトロス": "Thundurus", "ボルトロス(けしんフォルム)": "Thundurus",
    # Ogerpon masks
    "オーガポン(みどりのめん)": "Ogerpon", "草オーガポン": "Ogerpon",
    "オーガポン(いどのめん)": "Ogerpon-Wellspring", "水オーガポン": "Ogerpon-Wellspring",
    "オーガポン(かまどのめん)": "Ogerpon-Hearthflame", "炎オーガポン": "Ogerpon-Hearthflame",
    "オーガポン(いしずえのめん)": "Ogerpon-Cornerstone", "岩オーガポン": "Ogerpon-Cornerstone",
    # Calyrex riders (白馬 = Ice Rider, 黒馬 = Shadow Rider)
    "白馬バドレックス": "Calyrex-Ice", "バドレックス(はくばじょうのすがた)": "Calyrex-Ice",
    "白バドレックス": "Calyrex-Ice", "白バド": "Calyrex-Ice", "白馬": "Calyrex-Ice",
    "黒馬バドレックス": "Calyrex-Shadow", "バドレックス(こくばじょうのすがた)": "Calyrex-Shadow",
    "黒バドレックス": "Calyrex-Shadow", "黒バド": "Calyrex-Shadow", "黒馬": "Calyrex-Shadow",
    # Crowned Zacian / Zamazenta
    "ザシアン(けんのおう)": "Zacian-Crowned", "ザシアン王": "Zacian-Crowned",
    "ザマゼンタ(たてのおう)": "Zamazenta-Crowned", "ザマゼンタ王": "Zamazenta-Crowned",
    # Urshifu: Single Strike is Showdown's base forme
    "一撃ウーラオス": "Urshifu", "ウーラオス(いちげきのかた)": "Urshifu", "悪ウーラオス": "Urshifu",
    "連撃ウーラオス": "Urshifu-Rapid-Strike", "ウーラオス(れんげきのかた)": "Urshifu-Rapid-Strike",
    "水ウーラオス": "Urshifu-Rapid-Strike",
    # Bloodmoon Ursaluna
    "ガチグマ(アカツキ)": "Ursaluna-Bloodmoon", "アカツキガチグマ": "Ursaluna-Bloodmoon",
    "ガチグマアカツキ": "Ursaluna-Bloodmoon",
    # Kyurem fusions
    "ホワイトキュレム": "Kyurem-White", "キュレム(ホワイト)": "Kyurem-White",
    "ブラックキュレム": "Kyurem-Black", "キュレム(ブラック)": "Kyurem-Black",
    # Tatsugiri forms (Curly is Showdown's base forme)
    "シャリタツ(そったすがた)": "Tatsugiri", "シャリタツ(たれたすがた)": "Tatsugiri-Droopy",
    "シャリタツ(のびたすがた)": "Tatsugiri-Stretchy",
    # Eternal Flower Floette (the base of Mega Floette)
    "フラエッテ(えいえんのはな)": "Floette-Eternal",
}

# Species with regional forms (Showdown "-Alola" / "-Galar" / "-Hisui" / "-Paldea"). JP keys are generated as
# "<region><species>" and "<species>(<region>)", e.g. ヒスイウインディ -> Arcanine-Hisui.
_REGIONAL_FORMS = {
    "アローラ": ("Alola", ("Rattata", "Raticate", "Raichu", "Sandshrew", "Sandslash", "Vulpix", "Ninetales",
                          "Diglett", "Dugtrio", "Meowth", "Persian", "Geodude", "Graveler", "Golem", "Grimer",
                          "Muk", "Exeggutor", "Marowak")),
    "ガラル": ("Galar", ("Meowth", "Ponyta", "Rapidash", "Slowpoke", "Slowbro", "Slowking", "Farfetch’d",
                        "Weezing", "Mr. Mime", "Articuno", "Zapdos", "Moltres", "Corsola", "Zigzagoon", "Linoone",
                        "Darumaka", "Darmanitan", "Yamask", "Stunfisk")),
    "ヒスイ": ("Hisui", ("Growlithe", "Arcanine", "Voltorb", "Electrode", "Typhlosion", "Qwilfish", "Sneasel",
                        "Samurott", "Lilligant", "Zorua", "Zoroark", "Braviary", "Sliggoo", "Goodra", "Avalugg",
                        "Decidueye")),
    "パルデア": ("Paldea", ("Wooper",)),
}

# Common kanji / mixed spellings that PokeAPI's kana-only names miss (official kanji from the games' kanji mode).
KANJI_ALIASES = {
    "natures": {
        "陽気": "Jolly", "臆病": "Timid", "控えめ": "Modest", "意地っ張り": "Adamant", "図太い": "Bold",
        "腕白": "Impish", "呑気": "Relaxed", "冷静": "Quiet", "穏やか": "Calm", "慎重": "Careful",
        "生意気": "Sassy", "勇敢": "Brave", "寂しがり": "Lonely", "大人しい": "Gentle", "無邪気": "Naive",
        "能天気": "Lax", "素直": "Docile", "真面目": "Serious", "照れ屋": "Bashful", "気まぐれ": "Quirky",
        "頑張り屋": "Hardy", "うっかり屋": "Rash",
    },
    "moves": {
        "猫騙し": "Fake Out", "守る": "Protect", "追い風": "Tailwind", "挑発": "Taunt", "不意打ち": "Sucker Punch",
        "身代わり": "Substitute", "蜻蛉返り": "U-turn", "岩雪崩": "Rock Slide", "熱風": "Heat Wave",
        "地震": "Earthquake", "流星群": "Draco Meteor", "叩き落とす": "Knock Off", "叩き落す": "Knock Off",
        "手助け": "Helping Hand", "鬼火": "Will-O-Wisp", "電磁波": "Thunder Wave", "吹雪": "Blizzard",
        "怒りの粉": "Rage Powder", "神速": "Extreme Speed", "瞑想": "Calm Mind", "剣の舞": "Swords Dance",
        "悪巧み": "Nasty Plot", "竜の舞": "Dragon Dance", "凍える風": "Icy Wind", "こごえる風": "Icy Wind",
        "10万馬力": "High Horsepower", "10万ボルト": "Thunderbolt", "見切り": "Detect", "黒い霧": "Haze",
        "冷凍ビーム": "Ice Beam", "火炎放射": "Flamethrower", "大文字": "Fire Blast", "波乗り": "Surf",
        "羽休め": "Roost", "日本晴れ": "Sunny Day", "雨乞い": "Rain Dance", "砂嵐": "Sandstorm",
        "光の壁": "Light Screen", "甘える": "Charm", "自己再生": "Recover", "欠伸": "Yawn",
    },
    "items": {
        "命の珠": "Life Orb", "食べ残し": "Leftovers", "気合の襷": "Focus Sash", "気合いの襷": "Focus Sash",
        "タスキ": "Focus Sash", "突撃チョッキ": "Assault Vest", "チョッキ": "Assault Vest",
        "こだわりスカーフ": "Choice Scarf", "スカーフ": "Choice Scarf", "ハチマキ": "Choice Band",
        "メガネ": "Choice Specs", "眼鏡": "Choice Specs", "進化の輝石": "Eviolite", "黒いヘドロ": "Black Sludge",
        "弱点保険": "Weakness Policy", "オボンの実": "Sitrus Berry", "ラムの実": "Lum Berry",
    },
    "abilities": {"威嚇": "Intimidate"},
}

# Names that are also everyday Japanese words; lookup() still knows them, but the glossary scan skips them.
_GLOSSARY_STOPLIST = {
    "プラス", "マイナス", "プレッシャー", "マイペース", "ダウンロード", "トレース", "テレパシー", "カウンター",
    "スケッチ", "リフレッシュ", "フェイント", "チャージ", "素直", "真面目", "冷静", "慎重", "穏やか", "大人しい",
    "気まぐれ", "勇敢", "生意気", "すなお", "まじめ", "きまぐれ", "がまん", "ねむる", "とける", "ほえる",
    "うたう", "はねる", "ころがる", "かたくなる", "まるくなる", "ちいさくなる", "いばる",
    "たまたま", "ゴースト", "ルビー", "サファイア",  # "by chance", the Ghost type, game titles
    "モンスターボール", "スーパーボール", "ハイパーボール", "マスターボール",  # Champions rank tiers
}

_PARTICLES = set("をにはがとのでもへや")
_GENDER_FORM_SPECIES = {"Indeedee", "Basculegion", "Meowstic", "Oinkologne"}
_MEGA_SUFFIX = re.compile(r"^(?P<species>.+?)ナイト(?P<form>[XYZ])?$")


def _is_kata(ch: str) -> bool:
    return "ァ" <= ch <= "ヺ" or ch == "ー"


def _is_hira(ch: str) -> bool:
    return "ぁ" <= ch <= "ゖ"


def _fold(ch: str) -> str:
    """Katakana -> hiragana for one already-NFKC character (ー and others unchanged)."""
    return chr(ord(ch) - 0x60) if "ァ" <= ch <= "ヶ" else ch


def normalize(text: str) -> str:
    """Lookup key: NFKC, katakana folded to hiragana, whitespace and ・ removed."""
    text = unicodedata.normalize("NFKC", text or "")
    return "".join(_fold(c) for c in text if not c.isspace() and c not in "・･")


@lru_cache(maxsize=1)
def _tables() -> Dict[str, Dict[str, str]]:
    """normalized JP -> English, per kind. Built on first use (core.prompts is imported lazily to avoid a cycle)."""
    from core.prompts import JAPANESE_MEGA_NAMES, MEGA_STONES

    raw = json.loads(_DATA_FILE.read_text(encoding="utf-8"))
    tables = {kind: {normalize(jp): en for jp, en in raw[kind].items()} for kind in _KINDS}
    for kind in _KINDS[1:]:  # Showdown spells item/move/ability names with ASCII ' (Mind's Eye), species with ’
        tables[kind] = {k: v.replace("’", "'") for k, v in tables[kind].items()}
    jp_by_species = {}
    for jp, en in raw["pokemon"].items():
        jp_by_species.setdefault(en, jp)

    pokemon = tables["pokemon"]
    for region, (suffix, species) in _REGIONAL_FORMS.items():
        for en in species:
            jp = jp_by_species[en]
            pokemon[normalize(region + jp)] = pokemon[normalize(f"{jp}({region})")] = f"{en}-{suffix}"
    pokemon.update({normalize(jp): en for jp, en in POKEMON_FORM_OVERRIDES.items()})
    # Mega names: "メガ" + species (+ X/Y/Z), from MEGA_STONES; explicit JAPANESE_MEGA_NAMES win.
    for mega, base, _stone, _reg in MEGA_STONES:
        jp = jp_by_species.get(base.split("-")[0])
        if jp:
            form = mega.split()[-1] if mega.split()[-1] in ("X", "Y", "Z") else ""
            pokemon[normalize(f"メガ{jp}{form}")] = mega
    pokemon.update({normalize(jp): mega for jp, mega in JAPANESE_MEGA_NAMES.items()})
    for kind, aliases in KANJI_ALIASES.items():
        tables[kind].update({normalize(jp): en for jp, en in aliases.items()})
    return tables


@lru_cache(maxsize=1)
def _stones_by_species() -> Dict[Tuple[str, str], str]:
    """(base species, X/Y/Z or "") -> Mega Stone, from core.prompts.MEGA_STONES."""
    from core.prompts import MEGA_STONES

    out = {}
    for mega, base, stone, _reg in MEGA_STONES:
        form = mega.split()[-1] if mega.split()[-1] in ("X", "Y", "Z") else ""
        out[(base.split("-")[0], form)] = stone
    return out


def _kinds_for(kind: Optional[str]) -> Tuple[str, ...]:
    if kind is None:
        return _KINDS
    resolved = _KIND_ALIASES.get(str(kind).lower())
    return (resolved,) if resolved else _KINDS


def lookup(jp: str, kind: Optional[str] = None) -> Optional[str]:
    """Official English name for a Japanese name, or None. kind narrows the search ("pokemon", "move", ...)."""
    if not isinstance(jp, str) or not jp.strip():
        return None
    key = normalize(jp)
    tables = _tables()
    kinds = _kinds_for(kind)
    for k in kinds:
        if key in tables[k]:
            return tables[k][key]
    if "items" in kinds:  # unknown "<species>ナイト[XYZ]" stone -> MEGA_STONES entry for that species
        m = _MEGA_SUFFIX.match(unicodedata.normalize("NFKC", jp.strip()))
        species = m and tables["pokemon"].get(normalize(m.group("species")))
        if species:
            stone = _stones_by_species().get((species, m.group("form") or ""))
            if stone:
                return stone
    if "pokemon" in kinds and key[-1:] in ("♀", "♂") and key[:-1] in tables["pokemon"]:
        species = tables["pokemon"][key[:-1]]
        if species not in _GENDER_FORM_SPECIES:  # cosmetic gender difference only
            return species
    return None


@lru_cache(maxsize=1)
def _species_names() -> frozenset:
    raw = json.loads(_DATA_FILE.read_text(encoding="utf-8"))
    return frozenset(en.lower() for en in raw["pokemon"].values())


def is_species(name: str) -> bool:
    """True for a plain species name (Landorus, Porygon-Z), False for forms (Landorus-Therian, Indeedee-F)."""
    return isinstance(name, str) and name.strip().lower() in _species_names()


_JAPANESE = re.compile(r"[぀-ヿ㐀-鿿ｦ-ﾟ]")


def to_english(name: str, kind: Optional[str] = None) -> str:
    """English name for name; unchanged if it is already English, not a string, or unknown."""
    if not isinstance(name, str) or not _JAPANESE.search(name):
        return name
    return lookup(name, kind) or name


@lru_cache(maxsize=1)
def _scan_index() -> Tuple[Dict[str, List[Tuple[str, str]]], Dict[str, List[int]]]:
    """Glossary scan index: normalized JP -> [(kind, English), ...] in priority order (Pokemon first), and
    first char -> key lengths (longest first)."""
    tables = _tables()
    stop = {normalize(w) for w in _GLOSSARY_STOPLIST}
    index: Dict[str, List[Tuple[str, str]]] = {}
    for kind, _label in _GLOSSARY_LABELS:
        for key, en in tables[kind].items():
            # 1-char keys are noise; 2-char keys only if they contain kanji (地震, 白馬) or are species (パモ).
            if len(key) < 2 or key in stop:
                continue
            if len(key) == 2 and kind != "pokemon" and not any("一" <= c <= "鿿" for c in key):
                continue
            index.setdefault(key, []).append((kind, en))
    lengths: Dict[str, set] = {}
    for key in index:
        lengths.setdefault(key[0], set()).add(len(key))
    return index, {c: sorted(ls, reverse=True) for c, ls in lengths.items()}


def _bounded(original: str, start: int, end: int) -> bool:
    """Reject matches that are part of a longer katakana word (ゴース in ゴースト) or of a hiragana word
    (いかく in せいかく); a hiragana match may follow a particle."""
    first, last = original[start], original[end - 1]
    before = original[start - 1] if start > 0 else ""
    after = original[end] if end < len(original) else ""
    if _is_kata(first) and _is_kata(before):
        return False
    if _is_kata(last) and _is_kata(after):
        return False
    if _is_hira(first) and _is_hira(before) and before not in _PARTICLES:
        return False
    return True


def _species_spelling(surface: str) -> bool:
    """Species are written in katakana (or kanji nicknames); hiragana only appears inside a form's
    parentheses (ランドロス(れいじゅうフォルム)). So hiragana prose (るりり, らった) is not a species name."""
    stem = surface.split("(")[0].split("（")[0]
    return not any(_is_hira(c) for c in stem)


def find_names(text: str) -> List[Tuple[int, int, str, str, str]]:
    """Longest-match scan of text: list of (start, end, surface, kind, English), in order of appearance."""
    if not isinstance(text, str) or not text:
        return []
    index, lengths = _scan_index()
    # Normalize per character so match positions map back to the original text.
    chars, pos = [], []
    for i, ch in enumerate(text):
        for c in unicodedata.normalize("NFKC", ch):
            if c in "・･":
                continue
            chars.append(_fold(c))
            pos.append(i)
    norm = "".join(chars)
    found, i = [], 0
    while i < len(norm):
        for n in lengths.get(norm[i], ()):
            if i + n > len(norm):
                continue
            start, end = pos[i], pos[i + n - 1] + 1
            surface = text[start:end]
            # Kana folding stays for moves/items/abilities/natures (written either way), not for species
            hit = next((h for h in index.get(norm[i:i + n], ())
                        if h[0] != "pokemon" or _species_spelling(surface)), None)
            if hit:
                if _bounded(text, start, end):
                    found.append((start, end, text[start:end], hit[0], hit[1]))
                    i += n
                    break
        else:
            i += 1
    return found


def build_name_glossary(text: str) -> str:
    """Prompt block listing the official English names of the Japanese names found in text ("" if none)."""
    seen, entries = set(), []
    for _s, _e, surface, kind, en in find_names(text):
        key = (normalize(surface), kind)
        if key in seen or surface == en:
            continue
        seen.add(key)
        entries.append((kind, f"{surface}={en}"))
        if len(entries) >= _MAX_ENTRIES:
            break
    if not entries:
        return ""
    lines = ["## NAME GLOSSARY (official English names; use these exactly)"]
    for kind, label in _GLOSSARY_LABELS:
        items = [e for k, e in entries if k == kind]
        if items:
            lines.append(f"{label}: " + ", ".join(items))
    block = "\n".join(lines)
    if len(block) > _MAX_CHARS:  # keep whole entries; earlier (first-seen) names matter most
        block = block[:_MAX_CHARS].rsplit(", ", 1)[0]
    return block
