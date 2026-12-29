"""Offline tests for scripts/live_e2e.py: fake scraper and analyzer, no Gemini, no network, no real key."""

import json
import logging
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import live_e2e  # noqa: E402
from _reference import REFERENCE_URLS  # noqa: E402
from utils.errors import APILimitError  # noqa: E402

KEY = "SENTINEL-KEY-do-not-print-7f3a"
GOLDEN = Path(__file__).parent / "fixtures" / "golden"


class FakeScraper:
    def __init__(self):
        self.calls = []

    def scrape_article(self, url):
        self.calls.append(url)
        return "構築記事の本文 " * 100


class FakeAnalyzer:
    """errors maps url -> exception to raise; everything else returns a one-mon result. Each article sends
    `requests` generate_content calls through .client, like the real analyzer, so the runner can count them."""

    def __init__(self, errors=None, requests=1):
        self.errors, self.calls, self.requests = errors or {}, [], requests
        self.client = SimpleNamespace(models=SimpleNamespace(generate_content=lambda **kw: None))

    def analyze_article(self, content, url=None):
        self.calls.append(url)
        for _ in range(self.requests):
            self.client.models.generate_content(contents=content)
        if url in self.errors:
            raise self.errors[url]
        return {"game": "Champions", "pokemon_team": [{"name": "Empoleon"}]}


def _run(analyzer, budget=5, dry=False, key=KEY):
    built = []

    def factory(api_key):
        built.append(api_key)
        return analyzer

    lines = []
    code, report = live_e2e.run(REFERENCE_URLS, api_key=key, dry_scrape=dry, budget=budget, scraper=FakeScraper(),
                                analyzer_factory=factory, out=lines.append, err=lines.append)
    return code, report, lines, built


@pytest.mark.parametrize("error", [
    APILimitError("Daily quota used up", error_type="quota_exceeded"),
    APILimitError("Too many requests", error_type="rate_limit", retry_after=30),
    ValueError("Analysis failed: 429 RESOURCE_EXHAUSTED. Check the article."),
])
def test_quota_or_429_stops_the_run(error):
    analyzer = FakeAnalyzer({REFERENCE_URLS[1]: error})
    code, report, lines, built = _run(analyzer)
    assert code == 1
    assert analyzer.calls == REFERENCE_URLS[:2]  # nothing sent after the failing article
    assert report["gemini_attempts"] == 2 and report["aborted"]
    assert [s["url"] for s in report["skipped"]] == REFERENCE_URLS[2:]
    assert any(ln.startswith("ABORT") for ln in lines) and lines[-2].startswith("skipped 3:")
    assert built == [KEY]  # one analyzer, built once


def test_persistent_overload_stops_the_run():  # the analyzer only raises this after every fallback
    analyzer = FakeAnalyzer({REFERENCE_URLS[0]: APILimitError("Gemini is overloaded", error_type="overloaded")})
    code, report, _, _ = _run(analyzer)
    assert code == 1 and report["aborted"] == "overloaded"
    assert analyzer.calls == REFERENCE_URLS[:1] and len(report["skipped"]) == 4


def test_other_errors_do_not_stop_the_run():
    analyzer = FakeAnalyzer({REFERENCE_URLS[0]: ValueError("Analysis failed: model returned invalid JSON")})
    code, report, _, _ = _run(analyzer)
    assert code == 1 and report["aborted"] is None
    assert analyzer.calls == REFERENCE_URLS and report["gemini_attempts"] == 5


def test_budget_is_respected():
    analyzer = FakeAnalyzer()
    code, report, _, _ = _run(analyzer, budget=2)
    assert analyzer.calls == REFERENCE_URLS[:2] and report["gemini_attempts"] == 2
    assert [s["url"] for s in report["skipped"]] == REFERENCE_URLS[2:]
    assert code == 0


def test_dry_scrape_never_builds_the_analyzer():
    code, report, lines, built = _run(FakeAnalyzer(), dry=True, key=None)
    assert code == 0 and built == [] and report["gemini_attempts"] == 0
    assert all(a["status"] == "scraped" for a in report["articles"])


def test_missing_key_exits_2_before_scraping(monkeypatch, capsys):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)

    class NoScrape:
        def scrape_article(self, url):
            raise AssertionError("scraped without a key")

    assert live_e2e.main([], scraper=NoScrape()) == 2
    assert "GEMINI_API_KEY is not set" in capsys.readouterr().err


def test_key_never_printed_or_reported(monkeypatch, capsys, tmp_path):
    monkeypatch.setenv("GEMINI_API_KEY", KEY)
    seen = []

    def factory(api_key):
        seen.append(api_key)
        # An SDK error that echoes the key must still not leak it
        return FakeAnalyzer({REFERENCE_URLS[2]: APILimitError(f"quota exceeded for key {api_key}",
                                                              error_type="quota_exceeded")})

    out = tmp_path / "report.json"
    assert live_e2e.main(["--out", str(out)], scraper=FakeScraper(), analyzer_factory=factory) == 1
    captured = capsys.readouterr()
    report = out.read_text(encoding="utf-8")
    assert seen == [KEY]
    assert KEY not in captured.out and KEY not in captured.err and KEY not in report
    assert json.loads(report)["aborted"] == "quota_exceeded" and "***" in report


def test_budget_caps_requests_not_articles():
    analyzer = FakeAnalyzer(requests=3)  # an analyzer that would send 3 requests for one article
    code, report, _, _ = _run(analyzer, budget=2)
    assert report["gemini_attempts"] == 2 and analyzer.calls == REFERENCE_URLS[:1]
    assert "budget of 2" in report["articles"][0]["error"]  # the 3rd request was refused, not sent
    assert len(report["skipped"]) == 4 and code == 1


# ---------------------------------------------------------------- real analyzer, fake transport

@pytest.fixture
def transport(monkeypatch):
    """The real GeminiVGCAnalyzer (via live_e2e.make_analyzer) on a fake client: set .generate to script it."""
    import core.analyzer as analyzer_mod
    client = SimpleNamespace(models=SimpleNamespace())
    sent = []

    def generate(**kw):
        sent.append(kw)
        outcome = fake.outcomes[min(len(sent), len(fake.outcomes)) - 1]
        if isinstance(outcome, Exception):
            raise outcome
        return outcome

    client.models.generate_content = generate
    fake = SimpleNamespace(outcomes=[], sent=sent)
    monkeypatch.delenv("GEMINI_FALLBACK_MODELS", raising=False)  # the default two fallbacks
    monkeypatch.setattr(analyzer_mod, "initialize_gemini_client", lambda key: client)
    monkeypatch.setattr(analyzer_mod, "_sleep", lambda seconds: None)
    return fake


class LeakyScraper(FakeScraper):
    def scrape_article(self, url):
        return f"{KEY} " + super().scrape_article(url)  # scraped text that echoes the key


def test_key_redacted_on_real_analyzer_error_path(transport, monkeypatch, capsys, caplog, tmp_path):
    transport.outcomes = [RuntimeError(f"Permission denied: api key {KEY} is not valid")]
    monkeypatch.setenv("GEMINI_API_KEY", KEY)
    caplog.set_level(logging.DEBUG)
    out = tmp_path / "report.json"
    assert live_e2e.main(["--urls", REFERENCE_URLS[0], "--out", str(out)], scraper=LeakyScraper()) == 1
    captured, report = capsys.readouterr(), out.read_text(encoding="utf-8")
    assert len(transport.sent) == 1
    assert "API authentication error: Permission denied: api key *** is not valid" in caplog.text  # analyzer's own log
    assert KEY not in caplog.text and KEY not in captured.out and KEY not in captured.err and KEY not in report
    assert "scraped" in captured.out and "***" in captured.out
    assert not any(isinstance(f, live_e2e.Redactor) for lg in live_e2e._all_loggers()
                   for t in (lg, *lg.handlers) for f in t.filters)  # filters removed after the run


def _live_run(budget=5):
    lines = []
    code, report = live_e2e.run(REFERENCE_URLS, api_key=KEY, dry_scrape=False, budget=budget, scraper=FakeScraper(),
                                out=lines.append, err=lines.append)
    return code, report, lines


def test_primary_overload_then_fallback_keeps_the_run_going(transport):
    from tests.test_gemini_errors import OK, _overloaded
    from utils.config import Config
    transport.outcomes = [_overloaded(), OK]  # then every request succeeds
    code, report, lines = _live_run()
    first = report["articles"][0]
    assert first["gemini_attempts"] == 2 and first["gemini_used_fallback"] is True  # no primary retry was sent
    assert first["gemini_model"] == transport.sent[1]["model"] == Config.DEFAULT_FALLBACK_MODELS[0]
    assert report["aborted"] is None and report["gemini_attempts"] == 5  # budget still caps the run
    assert [a["status"] for a in report["articles"]][:4] == ["analysed"] * 4
    assert report["articles"][1]["gemini_used_fallback"] is False and report["articles"][1]["gemini_attempts"] == 1
    assert [s["url"] for s in report["skipped"]] == REFERENCE_URLS[4:] and code == 0
    assert lines[-1] == "Gemini requests (attempts): 5"


def test_all_models_overloaded_aborts_after_primary_and_fallbacks(transport):
    from tests.test_gemini_errors import OK, _overloaded
    transport.outcomes = [_overloaded(), _overloaded(), _overloaded(), OK]
    code, report, lines = _live_run()
    assert len(transport.sent) == 3 and report["gemini_attempts"] == 3  # primary once + two fallbacks
    assert report["aborted"] == "overloaded" and len(report["skipped"]) == 4 and code == 1
    assert lines[-1] == "Gemini requests (attempts): 3"


def test_429_on_first_call_aborts_without_fallback(transport):
    from tests.test_gemini_errors import OK, _quota
    transport.outcomes = [_quota(), OK]
    code, report, _ = _live_run()
    assert len(transport.sent) == 1 and report["gemini_attempts"] == 1
    assert report["aborted"] == "quota_exceeded" and len(report["skipped"]) == 4 and code == 1


def test_fallback_attempts_count_against_the_budget(transport):
    from tests.test_gemini_errors import OK, _overloaded
    transport.outcomes = [_overloaded(), OK]
    code, report, _ = _live_run(budget=1)
    assert len(transport.sent) == 1 and report["gemini_attempts"] == 1  # the fallback was refused, not sent
    assert "budget of 1" in report["articles"][0]["error"] and len(report["skipped"]) == 4 and code == 1


def test_app_analyzer_keeps_its_overload_retries(transport):
    from core.analyzer import GeminiVGCAnalyzer
    from tests.test_gemini_errors import OK, _overloaded
    transport.outcomes = [_overloaded(), OK]
    GeminiVGCAnalyzer("k").analyze_article("構築記事の本文 " * 100)
    assert len(transport.sent) == 2


# ---------------------------------------------------------------- score_analysis

def _golden(name):
    return json.loads((GOLDEN / name).read_text(encoding="utf-8"))


def _result_from(golden, champions=True):
    """A result in the app's shape (core.schema.to_result_dict) that matches the golden file exactly."""
    team = []
    for mon in golden["pokemon"]:
        spread = dict(mon["spread"] or {k: 0 for k in live_e2e.STATS})
        team.append({"name": mon["name"], "held_item": mon["item"], "ability": mon["ability"] or "Not specified",
                     "nature": "Modest", "moves": ["Protect"], "tera_type": "Not specified" if champions else "Water",
                     "stat_system": "SP" if champions else "EV", "ev_spread": {**spread, "total": sum(spread.values())}})
    return {"game": golden["game"], "pokemon_team": team}


def test_every_golden_file_is_well_formed():
    files = sorted(GOLDEN.glob("*.json"))
    assert len(files) == 5 and {_golden(f.name)["url"] for f in files} == set(REFERENCE_URLS)
    for f in files:
        data = _golden(f.name)
        assert data["_source"] and data["game"] in ("Champions", "Scarlet/Violet") and len(data["pokemon"]) == 6
        for mon in data["pokemon"]:
            if mon["spread"]:
                assert set(mon["spread"]) == set(live_e2e.STATS)
                assert sum(mon["spread"].values()) <= (66 if data["game"] == "Champions" else 508)


def test_score_perfect_champions_with_mega_names():
    golden = _golden("yakkun_champions_mc_empoleon.json")
    result = _result_from(golden)
    result["pokemon_team"].reverse()  # order-insensitive
    for mon in result["pokemon_team"]:
        mon["name"] = {"Salamence": "Mega Salamence", "Tyranitar": "Tyranitar-Mega"}.get(mon["name"], mon["name"])
    score = live_e2e.score_analysis(result, golden)
    assert score["score"] == 1.0
    assert all(score["names"].values()) and len(score["spreads"]) == 6 and score["game"]
    assert score["paste"] == {"level_50": True, "stat_points": True, "no_tera": True, "no_ivs": True}
    assert score["omitted"] == 0 and score["unsupported"] == 0


def test_score_perfect_sv_has_no_paste_check():
    golden = _golden("notecom_aoniovgc_n8175ba307c8d.json")
    score = live_e2e.score_analysis(_result_from(golden, champions=False), golden)
    assert score["score"] == 1.0 and score["paste"] is None


def test_score_null_spreads_are_not_scored():
    golden = _golden("notecom_bellbird63_ne2ad76a9686d.json")
    score = live_e2e.score_analysis(_result_from(golden), golden)
    assert score["spreads"] == {} and score["score"] == 1.0
    assert live_e2e._species_key("Mega Raichu Y") == live_e2e._species_key("Raichu-Mega-Y") == "raichu"


def test_score_partial():
    golden = _golden("hatenablog_champions_soprano3yuiui.json")
    result = _result_from(golden)
    result["pokemon_team"] = [m for m in result["pokemon_team"] if m["name"] != "Politoed"]
    result["pokemon_team"][0]["ev_spread"]["Speed"] = 15  # Gengar
    result["game"] = "Scarlet/Violet"
    score = live_e2e.score_analysis(result, golden)
    assert score["names"]["Politoed"] is False and score["spreads"]["Politoed"] is False
    assert score["spreads"]["Gengar"] is False and score["spreads"]["Rillaboom"] is True
    assert score["game"] is False
    assert 0 < score["score"] < 1


def test_missing_item_counts_as_one_omission():
    golden = _golden("yakkun_champions_mc_empoleon.json")
    result = _result_from(golden)
    baseline = live_e2e.score_analysis(result, golden)["score"]
    result["pokemon_team"][0]["held_item"] = "Not specified"  # Empoleon
    scored = live_e2e.score_analysis(result, golden)
    assert scored["omitted"] == 1
    assert scored["omitted_list"] == [{"pokemon": "Empoleon", "field": "item"}]
    assert scored["unsupported"] == 0
    assert scored["score"] == baseline == 1.0  # item is not part of the existing score


def test_blank_pokemon_name_is_omitted_not_unsupported():
    golden = _golden("yakkun_champions_mc_empoleon.json")
    result = _result_from(golden)
    result["pokemon_team"][0]["name"] = "Not specified"  # Empoleon left unnamed
    scored = live_e2e.score_analysis(result, golden)
    assert scored["omitted"] == 1
    assert scored["omitted_list"] == [{"pokemon": "Empoleon", "field": "pokemon"}]
    assert scored["unsupported"] == 0
    assert scored["unsupported_list"] == []


def test_wrong_ability_counts_as_one_unsupported_claim():
    golden = _golden("yakkun_champions_mc_empoleon.json")
    result = _result_from(golden)
    baseline = live_e2e.score_analysis(result, golden)["score"]
    result["pokemon_team"][0]["ability"] = "Torrent"  # Empoleon, golden is Competitive
    scored = live_e2e.score_analysis(result, golden)
    assert scored["unsupported"] == 1
    assert scored["unsupported_list"] == [
        {"pokemon": "Empoleon", "field": "ability", "expected": "Competitive", "got": "Torrent"}]
    assert scored["omitted"] == 0
    assert scored["score"] == baseline == 1.0  # ability is not part of the existing score


def test_unknown_golden_spread_is_skipped():
    golden = _golden("notecom_bellbird63_ne2ad76a9686d.json")
    result = _result_from(golden)
    for mon in result["pokemon_team"]:
        mon["ev_spread"] = {k: 8 for k in live_e2e.STATS}  # invented; golden spreads are all null
        mon["ev_spread"]["total"] = 48
    scored = live_e2e.score_analysis(result, golden)
    assert scored["spreads"] == {}
    assert scored["omitted"] == 0 and scored["unsupported"] == 0
    assert all(entry["field"] != "spread" for entry in scored["omitted_list"] + scored["unsupported_list"])
    assert scored["score"] == 1.0


def test_existing_score_unchanged_when_item_and_ability_are_wrong():
    golden = _golden("hatenablog_champions_soprano3yuiui.json")
    result = _result_from(golden)
    result["pokemon_team"] = [m for m in result["pokemon_team"] if m["name"] != "Politoed"]
    result["pokemon_team"][0]["ev_spread"]["Speed"] = 15  # Gengar
    result["game"] = "Scarlet/Violet"
    partial = live_e2e.score_analysis(result, golden)
    result["pokemon_team"][0]["held_item"] = "Leftovers"
    result["pokemon_team"][0]["ability"] = "Levitate"
    scored = live_e2e.score_analysis(result, golden)
    assert scored["score"] == partial["score"]
    assert 0 < scored["score"] < 1
    assert scored["names"] == partial["names"] and scored["spreads"] == partial["spreads"]
    assert scored["game"] is False


def test_champions_paste_violations():
    golden = _golden("libertynote_champions_mc_psyspam.json")
    result = _result_from(golden)
    result["pokemon_team"][0].update(stat_system="EV", tera_type="Psychic")  # exporter then writes Tera, no Level 50
    paste = live_e2e.score_analysis(result, golden)["paste"]
    assert paste["no_tera"] is False and paste["level_50"] is False

    good = "=== [T] ===\n\nEmpoleon @ Chople Berry\nAbility: Competitive\nLevel: 50\nEVs: 32 HP / 19 SpA / 15 Spe\n"
    assert all(live_e2e.check_champions_paste(good).values())
    assert live_e2e.check_champions_paste(good + "IVs: 0 Atk\n")["no_ivs"] is False
    assert live_e2e.check_champions_paste(good.replace("Level: 50\n", ""))["level_50"] is False
    assert live_e2e.check_champions_paste(good.replace("32 HP", "252 HP"))["stat_points"] is False
    assert live_e2e.check_champions_paste(good + "Tera Type: Water\n")["no_tera"] is False
