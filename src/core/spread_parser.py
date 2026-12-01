"""Deterministic EV / Stat Point parsing from Japanese articles, used to correct the model's spreads.

Formats seen in the real-article fixtures (tests/fixtures/sites):
- H177(32)-A75-B128↑(32)-C115-D127(2)-S94↓   actual stats, EVs / Stat Points in parens, ↑/↓ nature (A× = not used)
- 能力ポイント：H32 B1 C32 D1 / 努力値: H252 A4 S252 / ようき H21 A13 S32↑   letter labels, missing stats = 0
- HP:32 / 特攻:19 / 素早:15   word labels (yakkun's "(252表示: ...)" equivalent line is ignored)
- 努力値: 252-4-0-0-0-252   six numbers in H-A-B-C-D-S order, only with a 努力値 / 能力ポイント label
実数値 (actual stat) lines without parens are never read as EVs.

Public API (src/core/analyzer.py codes against it): cross_check_spreads(result, content) -> result.
"""

import re
import unicodedata
from typing import Any, Dict, List, Optional, Tuple

from core.prompts import MEGA_STONES
from core.schema import SPREAD_LIMITS, is_champions
from data.name_lookup import find_names, is_species, lookup, to_english

Spread = Tuple[int, int, int, int, int, int]

_SCHEMA_KEYS = ("hp", "attack", "defense", "special_attack", "special_defense", "speed")
_DISPLAY_KEYS = ("HP", "Attack", "Defense", "Special Attack", "Special Defense", "Speed")
_LABELS = {
    "HP": 0, "H": 0, "体力": 0,
    "攻撃": 1, "こうげき": 1, "A": 1,
    "防御": 2, "ぼうぎょ": 2, "B": 2,
    "特攻": 3, "とくこう": 3, "C": 3,
    "特防": 4, "とくぼう": 4, "D": 4,
    "素早さ": 5, "素早": 5, "すばやさ": 5, "S": 5,
}
_LABEL_RE = "|".join(sorted(map(re.escape, _LABELS), key=len, reverse=True))
_TOKEN = re.compile(rf"({_LABEL_RE})\s*:?\s*(\d{{1,3}})\s*[↑↓]?")
_SEP = r"\s*[/,、・\-]?\s*"
_TOKENS_LINE = re.compile(rf"(?:{_TOKEN.pattern})(?:{_SEP}(?:{_TOKEN.pattern}))*")
_SPREAD_LABEL = re.compile(r"^[(\[【<]?(?:努力値(?:配分)?|能力ポイント|能力P|ステータスポイント|EVs?|SPs?)[)\]】>]?\s*:?\s*")
_NUMERIC = re.compile(r"(\d{1,3})(?:\s*[-/]\s*(\d{1,3})){5}")
# One stat of the actual-stats format: value or ×, optional ↑/↓, optional (EV), optional ↑/↓.
_PAREN_STAT = r"(?:\d{1,3}|[×xX✕*])?\s*[↑↓]?\s*(?:\((\d{1,3})\))?\s*[↑↓]?"
_PAREN_RE = re.compile("H" + _PAREN_STAT + "".join(rf"\s*-\s*{c}" + _PAREN_STAT for c in "ABCDS"))
_MAX_DISTANCE = 500  # chars between a Pokemon's heading and its spread
# A Pokemon name only starts a section on a heading-like line: the name alone (after bullets / # / 【 / numbering),
# "name @ item", "name / ...", a table row "| name |", "name (form)". Names inside prose never own a spread.
_HEADING_PREFIX = re.compile(r"[\s#*>\-・●○■□◆◇▼▽▶►★☆【\[(|\d.、)]*[一-鿿]{0,2}")  # kanji prefix: 炎キュウコン
_HEADING_SUFFIX = re.compile(r"[\s】\]>)]*(?:$|[@|/(【\[:])")
_ACTUAL_LABEL = re.compile(r"実数値|ステータス")
_EV_LABEL = re.compile(r"努力値|能力ポイント|能力P|EVs?|SPs?")
_MEGA_BASE = {mega.lower(): base.lower() for mega, base, _stone, _reg in MEGA_STONES}


def _prepare(content: str) -> str:
    """NFKC, then re-join stat lines that HTML-to-text split around ↑/↓ and dashes (H177(32)-A75-B128\\n↑\\n(32))."""
    text = unicodedata.normalize("NFKC", content or "")
    text = re.sub(r"<br\s*/?>", "\n", text, flags=re.IGNORECASE)
    text = re.sub(r"[ \t　]*\n\s*(?=[↑↓])", "", text)
    text = re.sub(r"(?<=[↑↓])[ \t　]*\n\s*(?=[(\-])", "", text)
    text = re.sub(r"(?<=-)[ \t　]*\n\s*(?=[\d×])", "", text)
    return re.sub(r"(?<=[\d)×↑↓])[ \t　]*\n\s*(?=-\s*(?:[ABCDS]|\d))", "", text)


def _parse_tokens(body: str) -> Optional[Spread]:
    values = [0] * 6
    seen = set()
    for label, number in _TOKEN.findall(body):
        idx = _LABELS[label]
        if idx in seen:
            return None
        seen.add(idx)
        values[idx] = int(number)
    return tuple(values) if seen else None


def parse_line(line: str) -> Optional[Tuple[Spread, int]]:
    """(spread, priority) for one line holding a whole spread, else None. Priority 1 = labelled, 2 = bare."""
    line = line.strip()
    if not line or "実数値" in line or "252表示" in line:
        return None
    labelled = bool(_SPREAD_LABEL.match(line))
    body = _SPREAD_LABEL.sub("", line)
    if labelled:
        m = _NUMERIC.fullmatch(body)
        if m:
            return tuple(int(n) for n in re.findall(r"\d+", body)), 1
    # A leading nature word is allowed ("ようき H21 A13 S32↑").
    head, _, rest = body.partition(" ")
    if rest and lookup(head, "nature"):
        body = rest.strip()
    if not _TOKENS_LINE.fullmatch(body):
        return None
    spread = _parse_tokens(body)
    if spread is None or (not labelled and len(_TOKEN.findall(body)) < 2):
        return None
    return spread, (1 if labelled else 2)


def find_spreads(content: str) -> List[Tuple[int, Spread, int]]:
    """Every spread in the article as (position, spread, priority), in order; positions index _prepare(content)."""
    text = _prepare(content)
    found = []
    for m in _PAREN_RE.finditer(text):
        evs = m.groups()
        if any(v is not None for v in evs):
            found.append((m.start(), tuple(int(v or 0) for v in evs), 1))
    offset, actual_block = 0, 0  # actual_block: lines left under a bare 実数値 / ステータス label
    for line in text.split("\n"):
        stripped = line.strip()
        parsed = parse_line(line)
        if parsed:
            # An unlabelled line right under 実数値 holds actual stats ("実数値\nH110 A75 ..."), never EVs.
            if parsed[1] == 1 or not actual_block:
                found.append((offset, parsed[0], parsed[1]))
        elif not stripped:
            actual_block = 0
        elif _ACTUAL_LABEL.search(stripped) and not _EV_LABEL.search(stripped):
            actual_block = 3
        elif _EV_LABEL.search(stripped):
            actual_block = 0
        else:
            actual_block = max(0, actual_block - 1)
        offset += len(line) + 1
    return sorted(found)


def _key(name: str) -> str:
    """Matching key that keeps forms (Indeedee-F != Indeedee) and only folds Megas into their base species,
    since pastes encode a Mega as base species @ stone: 'Mega Charizard X' / 'Charizard-Mega-X' -> 'charizard'."""
    low = (name or "").strip().lower()
    if low in _MEGA_BASE:
        return _MEGA_BASE[low]
    m = re.fullmatch(r"(.+?)-mega(?:-[xyz])?", low)
    return m.group(1) if m else low


def _is_heading(text: str, start: int, end: int) -> bool:
    line_start = text.rfind("\n", 0, start) + 1
    line_end = text.find("\n", end)
    line_end = len(text) if line_end < 0 else line_end
    return bool(_HEADING_PREFIX.fullmatch(text[line_start:start]) and _HEADING_SUFFIX.match(text[end:line_end]))


def _valid(spread: Spread, system: str) -> bool:
    per_stat, total = SPREAD_LIMITS[system]
    return 0 < sum(spread) <= total and max(spread) <= per_stat


def spreads_by_species(content: str, system: str) -> Tuple[Dict[str, Optional[Spread]], set]:
    """(key -> the one spread the article gives that Pokemon, or None when its spreads conflict;
    keys whose heading named only the species, e.g. イエッサン without ♀/♂, so any form of it may match)."""
    text = _prepare(content)
    mentions, generic = [], set()
    for start, end, surface, kind, en in find_names(text):
        if kind == "pokemon" and _is_heading(text, start, end):
            mentions.append((start, end, en))
            if is_species(en) and not re.search(r"[♀♂(]|オス|メス", surface):
                generic.add(_key(en))
    sections: Dict[Tuple[str, int], Dict[int, set]] = {}  # (key, heading start) -> priority -> spreads
    for pos, spread, priority in find_spreads(content):
        if not _valid(spread, system):
            continue
        owner = None
        for start, end, en in mentions:
            if end > pos:
                break
            owner = (start, end, en)
        if owner is None or pos - owner[1] > _MAX_DISTANCE:
            continue
        sections.setdefault((_key(owner[2]), owner[0]), {}).setdefault(priority, set()).add(spread)
    out: Dict[str, Optional[Spread]] = {}
    for (species, _start), by_priority in sorted(sections.items(), key=lambda kv: kv[0][1]):
        candidates = by_priority[min(by_priority)]
        pick = next(iter(candidates)) if len(candidates) == 1 else None
        if species in out and out[species] != pick:
            pick = None  # the article gives this Pokemon different spreads: don't guess
        out[species] = pick
    return out, generic


def _match(parsed: Dict[str, Optional[Spread]], generic: set, name: str) -> Optional[Spread]:
    """The article's spread for a model Pokemon name. A form-less heading (Indeedee) may match a form (Indeedee-F);
    a heading that names a form (Indeedee-F) only matches that form."""
    key = _key(to_english(name, "pokemon"))
    if key in parsed:
        return parsed[key]
    if is_species(key):  # e.g. Porygon-Z is its own species, not a Porygon form
        return None
    hits = [parsed[g] for g in generic if key.startswith(g + "-") and g in parsed]
    return hits[0] if len(hits) == 1 else None


def _model_spread(mon: Dict[str, Any]) -> Optional[Spread]:
    ev = mon.get("ev_spread")
    if isinstance(ev, dict):
        keys = _DISPLAY_KEYS if any(k in ev for k in _DISPLAY_KEYS) else _SCHEMA_KEYS
        try:
            return tuple(int(ev.get(k) or 0) for k in keys)
        except (TypeError, ValueError):
            pass
    nums = re.findall(r"\d+", str(mon.get("evs") or ""))
    return tuple(int(n) for n in nums) if len(nums) == 6 else None


def _write_spread(mon: Dict[str, Any], spread: Spread) -> None:
    ev = mon.get("ev_spread")
    if isinstance(ev, dict) and any(k in ev for k in _SCHEMA_KEYS) and not any(k in ev for k in _DISPLAY_KEYS):
        mon["ev_spread"] = dict(zip(_SCHEMA_KEYS, spread))
    else:  # the display shape to_result_dict produces
        mon["ev_spread"] = {**dict(zip(_DISPLAY_KEYS, spread)), "total": sum(spread)}
    mon["evs"] = "/".join(map(str, spread))


def _named_in_article(found: set, name: str) -> bool:
    """True when the model's name maps back to a Pokemon the article names (find_names keys). A form-less species
    in the article (イエッサン) covers its forms (Indeedee-F), as in _match."""
    key = _key(to_english(name, "pokemon"))
    return key in found or any(key.startswith(k + "-") for k in found if is_species(k))


def cross_check_spreads(result: Dict[str, Any], content: str) -> Dict[str, Any]:
    """Replace each Pokemon's ev_spread / evs with the article's own numbers when they can be parsed with
    confidence and disagree with the model; note every change. Also sets result["accuracy"], one entry per team
    member in team order: {"name", "name_source": "glossary"|"model", "spread_status": "matched"|"corrected"|
    "missing"} plus "before"/"after" six-value strings when corrected. Never raises; returns result."""
    try:
        team = result.get("pokemon_team") if isinstance(result, dict) else None
        if not isinstance(team, list):
            return result
        content = content if isinstance(content, str) else ""
        system = "SP" if is_champions(str(result.get("game") or "")) else "EV"
        parsed, generic = spreads_by_species(content, system) if content else ({}, set())
        found = {_key(en) for _s, _e, _surface, kind, en in find_names(content) if kind == "pokemon"}
        notes, accuracy = [], []
        for mon in team:
            name = str((mon.get("name") if isinstance(mon, dict) else mon) or "")
            entry = {"name": name, "name_source": "glossary" if _named_in_article(found, name) else "model",
                     "spread_status": "missing"}
            accuracy.append(entry)
            if not isinstance(mon, dict):
                continue
            spread = _match(parsed, generic, name)
            if not spread:
                continue
            model = _model_spread(mon)
            if model == spread:
                entry["spread_status"] = "matched"
                continue
            before = mon.get("evs") or "/".join(map(str, model or ()))
            _write_spread(mon, spread)
            entry.update(spread_status="corrected", before="/".join(map(str, model)) if model else "none",
                         after=mon["evs"])
            notes.append(f"{mon.get('name')}: {before or 'none'} -> {mon['evs']}")
        result["accuracy"] = accuracy
        if notes:
            result.setdefault("spread_corrections", []).extend(notes)
            label = "Stat Points" if system == "SP" else "EVs"
            note = f"{label} corrected from the article text: " + "; ".join(notes)
            existing = result.get("translation_notes")
            result["translation_notes"] = f"{existing} | {note}" if isinstance(existing, str) and existing else note
    except Exception:  # never break an analysis over a cross-check
        return result
    return result
