"""Response schema for the Gemini analysis call (passed as response_schema)."""

from typing import Any, Dict, List

from pydantic import BaseModel


class EVSpread(BaseModel):
    hp: int = 0
    attack: int = 0
    defense: int = 0
    special_attack: int = 0
    special_defense: int = 0
    speed: int = 0


class Pokemon(BaseModel):
    name: str
    ability: str
    held_item: str
    tera_type: str
    nature: str
    ev_spread: EVSpread
    evs: str
    moves: List[str]
    ev_explanation: str
    role_in_team: str


class TeamAnalysis(BaseModel):
    title: str
    author: str
    regulation: str
    game: str  # "Champions" (Stat Points, Megas, no Tera) or "Scarlet/Violet" (EVs, Tera)
    pokemon_team: List[Pokemon]
    overall_strategy: str
    team_strengths: str
    team_weaknesses: str
    team_synergies: str
    meta_analysis: str
    tournament_context: str
    full_translation: str
    translation_notes: str
    content_summary: str


# The rest of the app reads EVs under these display keys.
_EV_KEYS = {
    "hp": "HP", "attack": "Attack", "defense": "Defense",
    "special_attack": "Special Attack", "special_defense": "Special Defense", "speed": "Speed",
}


# (per-stat max, total max) for each stat system: Scarlet/Violet EVs vs Champions Stat Points.
SPREAD_LIMITS = {"EV": (252, 508), "SP": (32, 66)}


def is_champions(game: str) -> bool:
    return "champions" in (game or "").lower()


def to_result_dict(analysis: TeamAnalysis) -> Dict[str, Any]:
    """Convert the parsed model into the dict shape the UI and validators expect."""
    result = analysis.model_dump()
    champions = is_champions(result["game"])
    for mon in result["pokemon_team"]:
        # Per-mon copy so the card and paste renderers know the scale (SP 32/66 vs EV 252/508).
        mon["stat_system"] = "SP" if champions else "EV"
        if champions:
            mon["tera_type"] = "Not specified"  # Champions has no Tera
        spread = {_EV_KEYS[k]: v for k, v in mon["ev_spread"].items()}
        spread["total"] = sum(spread.values())
        mon["ev_spread"] = spread
    return result
