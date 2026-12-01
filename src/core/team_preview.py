"""Pre-analysis team preview: what the article text alone says about the team, before any Gemini call.

Pure and offline (no network, no API key), and never raises. Names only come from data/name_lookup.find_names hits,
so nothing is invented; the team is isolated with core.spread_parser's heading rule (a name alone on a heading-like
line), the same rule that assigns spreads to Pokemon.

Public API: preview_team(content) -> {"game": "champions" | "sv" | None,
                                      "pokemon": [{"name", "item", "ability", "spread"}], "warnings": [str]}
"""

import re
from collections import Counter
from typing import Any, Dict, List, Optional

from core.prompts import MEGA_STONES
from core.spread_parser import _MAX_DISTANCE, _is_heading, _key, _match, _prepare, find_spreads, spreads_by_species
from data.name_lookup import find_names

TEAM_SIZE = 6
_STONES = {stone for _mega, _base, stone, _reg in MEGA_STONES}
# Pokemon Champions has Stat Points and Mega Evolution but no Terastallization; Scarlet/Violet has Tera, no Megas.
# A bare "メガ" is not used: it also starts メガネ (Choice Specs), which SV articles mention.
_CHAMPIONS_TERMS = re.compile(r"能力ポイント|Stat Points|メガシンカ|メガ進化")
_SV_TERMS = re.compile(r"テラス")  # テラスタル / テラスタイプ / テラス(タイプ)


def _detect_game(content: str, hits: list) -> Optional[str]:
    """Spreads decide first (Champions caps a stat at 32 Stat Points, SV at 252 EVs: core.schema.SPREAD_LIMITS),
    by majority so one stray number can't flip it. Without spreads, Champions-only vs SV-only terms; both or
    neither -> None."""
    spreads = [s for _pos, s, _priority in find_spreads(content)]
    if spreads:
        return "sv" if 2 * sum(max(s) > 32 for s in spreads) > len(spreads) else "champions"
    champions = bool(_CHAMPIONS_TERMS.search(content)) or any(
        (kind == "pokemon" and en.startswith("Mega ")) or (kind == "items" and en in _STONES)
        for _s, _e, _surface, kind, en in hits)
    sv = bool(_SV_TERMS.search(content))
    if champions != sv:
        return "champions" if champions else "sv"
    return None


# Labelled fields at the start of a line, plain or as a table cell: "持ち物 | X", "特性：X", "特性「X」", "Item: X".
# The label must be followed by a separator, so prose ("特性は…") never counts.
_LABELS = {
    "items": re.compile(r"[\s|｜*・●○■◆\-]*(?:持ち物|もちもの|道具|アイテム|item)\s*[:：|｜「\s]", re.IGNORECASE),
    "abilities": re.compile(r"[\s|｜*・●○■◆\-]*(?:特性|とくせい|ability)\s*[:：|｜「\s]", re.IGNORECASE),
}


def _assigned(text: str, hits: list, kind: str, ends: List[int], head_starts: List[int]) -> Optional[str]:
    """The one `kind` value this Pokemon's own sections assign explicitly, else None (none found, or two that
    differ). A section runs from a heading to the next heading (at most _MAX_DISTANCE). Accepted: labelled field
    lines, and set-header lines "<name> @ <item> (<nature>) <ability>" / "@<item> ...", as yakkun and Hatena
    write them. Nothing is taken from prose near the heading."""
    values = set()
    for end in ends:
        limit = min([s for s in head_starts if s > end] + [end + _MAX_DISTANCE, len(text)])
        pos = heading_line = text.rfind("\n", 0, end) + 1
        while pos < limit:
            line_end = text.find("\n", pos)
            line_end = limit if line_end < 0 else min(line_end, limit)
            line = text[pos:line_end]
            label = _LABELS[kind].match(line)
            if label:
                start = pos + label.end()
            elif "@" in line and (pos == heading_line or line.lstrip().startswith("@")):
                start = pos + line.index("@") + 1
            else:
                start = None
            if start is not None:
                values |= {en for s, _e, _surface, k, en in hits if k == kind and start <= s < line_end}
            pos = line_end + 1
    return values.pop() if len(values) == 1 else None


def _preview(content: str) -> Dict[str, Any]:
    if not content.strip():
        return {"game": None, "pokemon": [], "warnings": [
            "No article text came through. The page may be private, blocked or image-only; "
            "try pasting the article text."]}
    text = _prepare(content)
    hits = find_names(text)
    mons = [h for h in hits if h[3] == "pokemon"]
    heads = [h for h in mons if _is_heading(text, h[0], h[1])]
    game = _detect_game(content, hits)
    warnings: List[str] = []

    # Team order: each species' first heading. A form-less gender heading (イエッサン) takes the article's
    # female form when the article names one (イエッサン♀ -> Indeedee-F, Showdown's "-F").
    order: Dict[str, str] = {}  # heading key -> display name
    forms = {en for *_rest, en in mons}
    for _s, _e, surface, _kind, en in heads:
        if _key(en) not in order:
            generic = not re.search(r"[♀♂(]|オス|メス", surface)
            order[_key(en)] = f"{en}-F" if generic and f"{en}-F" in forms else en
    team = list(order.items())[:TEAM_SIZE]
    if len(team) < TEAM_SIZE and mons:
        # Headings don't pin the team: add the most-mentioned other species, which may include opponents.
        counts = Counter(_key(en) for *_rest, en in mons)
        first = {}
        for *_rest, en in mons:
            first.setdefault(_key(en), en)
        for key, _n in counts.most_common():
            if len(team) >= TEAM_SIZE:
                break
            if key not in order:
                team.append((key, first[key]))
        warnings.append("Couldn't isolate the team from the article's headings: these are the most-mentioned "
                        "Pokémon and may include opponents.")

    parsed, generic = spreads_by_species(content, "SP" if game == "champions" else "EV") if game else ({}, set())
    head_starts = [h[0] for h in heads]
    pokemon = []
    for key, name in team:
        ends = [h[1] for h in heads if _key(h[4]) == key]  # none for a most-mentioned fallback: no item/ability
        spread = _match(parsed, generic, name)
        pokemon.append({
            "name": name,
            "item": _assigned(text, hits, "items", ends, head_starts),
            "ability": _assigned(text, hits, "abilities", ends, head_starts),
            "spread": "/".join(map(str, spread)) if spread else None,
        })

    if not pokemon:
        warnings.append("No Pokémon names found. The page may not have loaded; try pasting the article text.")
    else:
        if not any(p["spread"] for p in pokemon):
            warnings.append("No spreads found in the text: the team details may only be in images.")
        if len(pokemon) < TEAM_SIZE:
            warnings.append(f"Only {len(pokemon)} of {TEAM_SIZE} Pokémon found: the rest may be in images, "
                            "or the page may be incomplete.")
    return {"game": game, "pokemon": pokemon, "warnings": warnings}


def preview_team(content: str) -> Dict[str, Any]:
    """The team the article text names, with items, abilities and spreads where the text gives them. Never raises."""
    try:
        return _preview(content if isinstance(content, str) else "")
    except Exception:  # a preview must never break the page
        return {"game": None, "pokemon": [], "warnings": [
            "Couldn't preview this text. You can still analyze it."]}
