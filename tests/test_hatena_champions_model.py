"""Offline regression tests: Hatena Blog extraction, Gemini request config, Champions vs Scarlet/Violet handling."""

from pathlib import Path
from types import SimpleNamespace

from bs4 import BeautifulSoup

from core.analyzer import GeminiVGCAnalyzer
from core.prompts import ANALYSIS_PROMPT
from core.scraper import ArticleScraper
from core.schema import TeamAnalysis, to_result_dict
from ui.components import _render_ev_html
from utils.config import Config
from utils.utils import create_pokepaste

FIXTURE = Path(__file__).parent / "fixtures" / "hatenablog_laic2027.html"


def test_hatena_returns_article_not_sidebar():
    soup = BeautifulSoup(FIXTURE.read_text(encoding="utf-8"), "html.parser")
    text = ArticleScraper()._extract_hatenablog_content_specialized(soup)
    # Before the fix this was 413 chars of the sidebar archive list ("2025-08-17 ミライ黒馬…").
    assert text and len(text) > 2000
    assert "Pokemon Champions" in text and "努力値: HP 32 / 特攻 2 / 特防 21 / 素早さ 11" in text
    assert "ミライ黒馬" not in text


def test_hatena_cleaner_keeps_long_lines_and_starmie():
    cleaned = ArticleScraper()._clean_hatenablog_content_specialized(
        "スターを付けました\nシェア\nスターミー @ きあいのタスキ\n"
        "この構築はタグを気にせずシェアされた並びをベースにしたもので、長い本文の行は残るべきです。"
    )
    assert cleaned.splitlines() == [
        "スターミー @ きあいのタスキ",
        "この構築はタグを気にせずシェアされた並びをベースにしたもので、長い本文の行は残るべきです。",
    ]


def test_generation_config_has_no_sampling_params(monkeypatch):
    import core.analyzer as analyzer_mod
    monkeypatch.setattr(analyzer_mod, "initialize_gemini_client", lambda key: object())
    monkeypatch.delenv("GEMINI_MODEL", raising=False)
    analyzer = GeminiVGCAnalyzer(api_key="fake-key")
    cfg = analyzer.generation_config
    assert cfg.temperature is None and cfg.top_p is None and cfg.top_k is None
    assert cfg.response_schema is TeamAnalysis
    assert analyzer.model_name == Config.DEFAULT_GEMINI_MODEL
    assert not Config.DEFAULT_GEMINI_MODEL.startswith("gemini-2.")


def _analysis(game, tera, evs, spread, name="Gengar", item="Gengarite"):
    mon = dict(name=name, ability="Cursed Body", held_item=item, tera_type=tera, nature="Modest",
               ev_spread=spread, evs=evs, moves=["Shadow Ball"], ev_explanation="", role_in_team="Mega")
    return TeamAnalysis(title="t", author="a", regulation="M-C", game=game, pokemon_team=[mon],
                        overall_strategy="", team_strengths="", team_weaknesses="", team_synergies="",
                        meta_analysis="", tournament_context="", full_translation="", translation_notes="",
                        content_summary="")


def test_champions_result_uses_stat_points_and_drops_tera():
    result = to_result_dict(_analysis("Champions", "Ghost", "32/0/0/2/21/11",
                                      dict(hp=32, special_attack=2, special_defense=21, speed=11)))
    mon = result["pokemon_team"][0]
    assert mon["stat_system"] == "SP" and mon["tera_type"] == "Not specified"
    assert mon["ev_spread"]["total"] == 66
    paste = create_pokepaste(result["pokemon_team"])
    assert "Gengar @ Gengarite" in paste and "Tera Type" not in paste
    assert "32 HP / 2 SpA / 21 SpD / 11 Spe" in paste  # SP copied as-is, never scaled to EVs
    # Bars scale to 32 for Stat Points: 32 SP is a full bar
    assert "width:100.0%" in _render_ev_html(mon["evs"], 0, 32)


def test_scarlet_violet_result_keeps_evs_and_tera():
    result = to_result_dict(_analysis("Scarlet/Violet", "Fairy", "4/0/0/252/0/252",
                                      dict(hp=4, special_attack=252, speed=252),
                                      name="Flutter Mane", item="Booster Energy"))
    mon = result["pokemon_team"][0]
    assert mon["stat_system"] == "EV" and mon["tera_type"] == "Fairy"
    assert mon["ev_spread"]["total"] == 508
    assert "Tera Type: Fairy" in create_pokepaste(result["pokemon_team"])


def test_prompt_covers_both_games():
    for needle in ["Champions", "Scarlet/Violet", "Stat Points", "≤66", "≤508", "メガ", "NO Terastallization",
                   '"game"']:
        assert needle in ANALYSIS_PROMPT, needle


def test_champions_analysis_end_to_end_with_mocked_gemini():
    def generate(model, contents, config):
        assert "GAME DETECTION" in contents
        return SimpleNamespace(text="{}", parsed=_analysis(
            "Champions", "Ghost", "32/0/0/2/21/11", dict(hp=32, special_attack=2, special_defense=21, speed=11)))

    analyzer = GeminiVGCAnalyzer.__new__(GeminiVGCAnalyzer)
    analyzer.client = SimpleNamespace(models=SimpleNamespace(generate_content=generate))
    analyzer.model_name, analyzer.generation_config = "test-model", None
    analyzer.scraper = ArticleScraper()
    from core.pokemon_validator import PokemonValidator
    analyzer.pokemon_validator = PokemonValidator()
    article = "ポケモンチャンピオンズ 構築記事 メガゲンガー 努力値: HP 32 / 特攻 2 / 特防 21 / 素早さ 11 " * 3
    result = analyzer.analyze_article(article)
    assert result["game"] == "Champions"
    mon = result["pokemon_team"][0]
    assert mon["stat_system"] == "SP" and mon["evs"] == "32/0/0/2/21/11"
    assert "32 HP / 2 SpA / 21 SpD / 11 Spe" in create_pokepaste(result["pokemon_team"])
    assert "divisible" not in result["translation_notes"]  # SP 2/21/11 is valid, not an "inefficient EV"


def _champions_analyzer():
    from core.pokemon_validator import PokemonValidator
    analyzer = GeminiVGCAnalyzer.__new__(GeminiVGCAnalyzer)
    analyzer.client, analyzer.model_name, analyzer.generation_config = None, "test-model", None
    analyzer.scraper, analyzer.pokemon_validator = ArticleScraper(), PokemonValidator()
    return analyzer


def test_valid_champions_spread_has_no_ev_warnings():
    from core.pokemon_validator import PokemonValidator
    result = to_result_dict(_analysis("Champions", "Ghost", "32/0/0/2/21/11",
                                      dict(hp=32, special_attack=2, special_defense=21, speed=11)))
    notes = PokemonValidator().apply_pokemon_validation(result)["translation_notes"]
    assert "Gengar:" not in notes and "divisible" not in notes


def test_champions_spread_bounds_enforced():
    from core.pokemon_validator import PokemonValidator
    v = PokemonValidator()
    sp = lambda **kw: {"HP": 0, "Attack": 0, "Defense": 0, "Special Attack": 0, "Special Defense": 0, "Speed": 0, **kw}
    assert v._validate_ev_spread(sp(HP=32, Speed=11), "SP") == ""
    assert "out of range" in v._validate_ev_spread(sp(HP=33), "SP")
    assert "66" in v._validate_ev_spread(sp(HP=32, Attack=32, Speed=3), "SP")
    # Scarlet/Violet keeps the EV rules
    assert "divisible" in v._validate_ev_spread(sp(HP=2), "EV")


def test_image_extraction_accepts_champions_stat_points():
    from utils.image_analyzer import extract_ev_spreads_from_image_analysis
    text = "メガゲンガー 努力値: 32/0/0/2/21/11"
    assert extract_ev_spreads_from_image_analysis(text) == []  # EV mode rejects 2/21/11 (not multiples of 4)
    [spread] = extract_ev_spreads_from_image_analysis(text, champions=True)
    assert spread["format"] == "32/0/0/2/21/11" and spread["total"] == 66 and spread["stat_system"] == "SP"
    assert extract_ev_spreads_from_image_analysis("252/0/4/252/0/0", champions=True) == []  # EVs aren't SP


def test_champions_image_fallback_fills_missing_spread(monkeypatch):
    import core.analyzer as analyzer_mod
    seen = {}

    def vision(data, fmt, client, model, champions=False):
        seen["champions"] = champions
        return "Gengar 努力値: 32/0/0/2/21/11"

    monkeypatch.setattr(analyzer_mod, "extract_images_from_url", lambda url, max_images: [{"data": "x", "format": "png"}])
    monkeypatch.setattr(analyzer_mod, "filter_vgc_images", lambda imgs: imgs)
    monkeypatch.setattr(analyzer_mod, "analyze_image_with_vision", vision)
    analyzer = _champions_analyzer()
    text_result = to_result_dict(_analysis("Champions", "Ghost", "Not specified", {}))
    analyzer.analyze_article = lambda content, url=None: text_result

    result = analyzer.analyze_article_with_images("article", "https://example.com/post")
    mon = result["pokemon_team"][0]
    assert seen["champions"] is True
    assert mon["evs"] == "32/0/0/2/21/11" and mon["ev_spread"]["total"] == 66 and mon["stat_system"] == "SP"
