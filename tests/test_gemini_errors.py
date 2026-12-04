"""Offline checks for Gemini error classification, overload retries and the accuracy-helper wiring.
No network: generate_content is a fake and sleep is patched."""

from types import SimpleNamespace

import pytest
from google.genai import errors as genai_errors

import core.analyzer as analyzer_mod
from core.analyzer import GeminiError
from utils.errors import APILimitError, get_user_friendly_api_error_message
from tests.test_safety_and_export import ARTICLE, _offline_analyzer, _team


def _overloaded():
    return genai_errors.ServerError(503, {"error": {
        "code": 503, "status": "UNAVAILABLE",
        "message": "This model is currently experiencing high demand. Please try again later."}})


def _quota():
    return genai_errors.ClientError(429, {"error": {
        "code": 429, "status": "RESOURCE_EXHAUSTED", "message": "You exceeded your current quota",
        "details": [{"@type": "type.googleapis.com/google.rpc.RetryInfo", "retryDelay": "7s"}]}})


def _auth():
    return genai_errors.ClientError(400, {"error": {
        "code": 400, "status": "INVALID_ARGUMENT", "message": "API key not valid. Please pass a valid API key."}})


@pytest.fixture
def sleeps(monkeypatch):
    waits = []
    monkeypatch.setattr(analyzer_mod, "_sleep", waits.append)
    return waits


def _scripted(*outcomes):
    """generate_content fake that raises/returns outcomes in order and counts calls."""
    calls = []

    def generate(**kw):
        outcome = outcomes[min(len(calls), len(outcomes) - 1)]
        calls.append(kw)
        if isinstance(outcome, Exception):
            raise outcome
        return outcome

    return generate, calls


OK = SimpleNamespace(text="{}", parsed=_team())


def test_overload_then_success_retries_once(sleeps):
    generate, calls = _scripted(_overloaded(), OK)
    result = _offline_analyzer(generate).analyze_article(ARTICLE)
    assert result["pokemon_team"][0]["name"] == "Incineroar"
    assert len(calls) == 2 and len(sleeps) == 1 and 2 <= sleeps[0] <= 2.5


def test_persistent_overload_gives_up_after_three_calls(sleeps):
    generate, calls = _scripted(_overloaded())  # _offline_analyzer has no fallback models
    with pytest.raises(APILimitError) as exc:
        _offline_analyzer(generate).analyze_article(ARTICLE, "https://note.com/u/n/x")
    assert exc.value.error_type == "overloaded"
    assert len(calls) == 3 and len(sleeps) == 2 and sum(sleeps) < 30
    friendly = get_user_friendly_api_error_message(exc.value)
    assert "note" not in str(exc.value).lower() and "note.com" not in friendly["message"].lower()
    assert "Gemini is overloaded right now" in friendly["message"]


# ---------------------------------------------------------------- overload fallback models

FALLBACKS = ("fb-lite", "fb-flash")


def _not_found(model="fb-lite"):
    return genai_errors.ClientError(404, {"error": {
        "code": 404, "status": "NOT_FOUND", "message": f"models/{model} is not found for API version v1beta, "
        "or is not supported for generateContent."}})


def test_fallback_used_after_primary_retries_are_exhausted(sleeps):
    generate, calls = _scripted(_overloaded(), _overloaded(), _overloaded(), OK)
    analyzer = _offline_analyzer(generate, FALLBACKS)
    result = analyzer.analyze_article(ARTICLE)
    assert [c["model"] for c in calls] == ["test-model"] * 3 + ["fb-lite"]
    assert result["gemini_model"] == "fb-lite" and result["gemini_used_fallback"] is True
    assert result["pokemon_team"][0]["name"] == "Incineroar"
    assert analyzer.model_name == "test-model" and len(sleeps) == 2  # no wait before the fallback


def test_primary_success_is_recorded_as_not_fallback(sleeps):
    generate, calls = _scripted(OK)
    result = _offline_analyzer(generate, FALLBACKS).analyze_article(ARTICLE)
    assert result["gemini_model"] == "test-model" and result["gemini_used_fallback"] is False


def test_all_models_overloaded_gives_friendly_error(sleeps):
    generate, calls = _scripted(_overloaded())
    with pytest.raises(APILimitError) as exc:
        _offline_analyzer(generate, FALLBACKS).analyze_article(ARTICLE)
    assert exc.value.error_type == "overloaded" and len(calls) == 3 + len(FALLBACKS)
    assert "Gemini is overloaded right now" in get_user_friendly_api_error_message(exc.value)["message"]


def test_fallback_runs_at_once_when_retries_are_off(sleeps):
    generate, calls = _scripted(_overloaded(), OK)
    analyzer = _offline_analyzer(generate, FALLBACKS)
    analyzer.max_overload_retries = 0
    assert analyzer.analyze_article(ARTICLE)["gemini_model"] == "fb-lite"
    assert [c["model"] for c in calls] == ["test-model", "fb-lite"] and sleeps == []


@pytest.mark.parametrize("error, error_type", [(_quota(), "quota_exceeded"), (_auth(), "authentication")])
def test_no_fallback_on_quota_or_auth(sleeps, error, error_type):
    generate, calls = _scripted(error, OK)
    with pytest.raises(APILimitError) as exc:
        _offline_analyzer(generate, FALLBACKS).analyze_article(ARTICLE)
    assert exc.value.error_type == error_type and len(calls) == 1


def test_no_fallback_on_invalid_request(sleeps):
    generate, calls = _scripted(genai_errors.ClientError(400, {"error": {
        "code": 400, "status": "INVALID_ARGUMENT", "message": "Request contains an invalid argument."}}), OK)
    with pytest.raises(ValueError):
        _offline_analyzer(generate, FALLBACKS).analyze_article(ARTICLE)
    assert len(calls) == 1


def test_quota_on_a_fallback_stops_there(sleeps):
    generate, calls = _scripted(_overloaded(), _overloaded(), _overloaded(), _quota(), OK)
    with pytest.raises(APILimitError) as exc:
        _offline_analyzer(generate, FALLBACKS).analyze_article(ARTICLE)
    assert exc.value.error_type == "quota_exceeded" and len(calls) == 4  # second fallback never tried


def test_missing_fallback_model_is_skipped(sleeps):
    generate, calls = _scripted(_overloaded(), _overloaded(), _overloaded(), _not_found(), OK)
    result = _offline_analyzer(generate, FALLBACKS).analyze_article(ARTICLE)
    assert [c["model"] for c in calls][3:] == ["fb-lite", "fb-flash"] and result["gemini_model"] == "fb-flash"


def test_only_fallback_missing_raises_the_overload(sleeps):
    generate, calls = _scripted(_overloaded(), _overloaded(), _overloaded(), _not_found())
    with pytest.raises(APILimitError) as exc:
        _offline_analyzer(generate, ("fb-lite",)).analyze_article(ARTICLE)
    assert exc.value.error_type == "overloaded" and len(calls) == 4


def test_fallback_equal_to_primary_is_skipped(sleeps):
    generate, calls = _scripted(_overloaded(), _overloaded(), _overloaded(), OK)
    result = _offline_analyzer(generate, ("test-model", "fb-flash")).analyze_article(ARTICLE)
    assert [c["model"] for c in calls] == ["test-model"] * 3 + ["fb-flash"] and result["gemini_used_fallback"]


@pytest.mark.parametrize("raw, expected", [
    (None, None), ("", ()), ("off", ()), (" OFF ", ()), ("0", ()),
    ("gemini-a", ("gemini-a",)), (" gemini-a , gemini-b ,", ("gemini-a", "gemini-b")),
    ("gemini-b,gemini-a, gemini-b,gemini-a", ("gemini-b", "gemini-a")),
])
def test_fallback_models_config(monkeypatch, raw, expected):
    from utils.config import Config
    if raw is None:
        monkeypatch.delenv("GEMINI_FALLBACK_MODELS", raising=False)
        expected = Config.DEFAULT_FALLBACK_MODELS
    else:
        monkeypatch.setenv("GEMINI_FALLBACK_MODELS", raw)
    assert Config.get_fallback_models() == expected


def test_default_fallbacks_are_documented_stable_models():
    from utils.config import Config
    assert Config.DEFAULT_FALLBACK_MODELS == ("gemini-3.5-flash-lite", "gemini-3.6-flash")


def test_constructor_fallbacks_override_config(monkeypatch):
    monkeypatch.setattr(analyzer_mod, "initialize_gemini_client", lambda key: None)
    monkeypatch.setenv("GEMINI_FALLBACK_MODELS", "gemini-a,gemini-b")
    assert analyzer_mod.GeminiVGCAnalyzer("k").fallback_models == ("gemini-a", "gemini-b")
    assert analyzer_mod.GeminiVGCAnalyzer("k", fallback_models=[]).fallback_models == ()
    monkeypatch.setenv("GEMINI_FALLBACK_MODELS", "off")
    assert analyzer_mod.GeminiVGCAnalyzer("k").fallback_models == ()


def test_duplicate_fallbacks_are_tried_once(monkeypatch, sleeps):
    generate, calls = _scripted(_overloaded())
    monkeypatch.setattr(analyzer_mod, "initialize_gemini_client",
                        lambda key: SimpleNamespace(models=SimpleNamespace(generate_content=generate)))
    analyzer = analyzer_mod.GeminiVGCAnalyzer("k", max_overload_retries=0, fallback_models=["fb-a", "fb-b", "fb-a"])
    assert analyzer.fallback_models == ("fb-a", "fb-b")
    with pytest.raises(APILimitError):
        analyzer.analyze_article(ARTICLE)
    assert [c["model"] for c in calls] == [analyzer.model_name, "fb-a", "fb-b"]


def test_env_off_keeps_three_call_give_up(monkeypatch, sleeps):
    generate = _scripted(_overloaded())[0]
    sent = []
    monkeypatch.setattr(analyzer_mod, "initialize_gemini_client",
                        lambda key: SimpleNamespace(models=SimpleNamespace(
                            generate_content=lambda **kw: sent.append(kw) or generate(**kw))))
    monkeypatch.setenv("GEMINI_FALLBACK_MODELS", "off")
    with pytest.raises(APILimitError):
        analyzer_mod.GeminiVGCAnalyzer("k").analyze_article(ARTICLE)
    assert len(sent) == 3


def test_retry_after_is_honoured_and_capped(sleeps):
    err = genai_errors.ServerError(503, {"error": {"code": 503, "status": "UNAVAILABLE", "message": "overloaded",
                                                   "details": [{"retryDelay": "60s"}]}})
    generate, calls = _scripted(err)
    with pytest.raises(APILimitError):
        _offline_analyzer(generate).analyze_article(ARTICLE)
    assert sleeps[0] == analyzer_mod.MAX_RETRY_WAIT and sum(sleeps) <= analyzer_mod.RETRY_BUDGET


@pytest.mark.parametrize("message", ["500 INTERNAL: internal error", "504 DEADLINE_EXCEEDED",
                                     "The model is overloaded"])
def test_overload_string_fallback_for_non_sdk_errors(sleeps, message):
    generate, calls = _scripted(RuntimeError(message))
    with pytest.raises(APILimitError) as exc:
        _offline_analyzer(generate).analyze_article(ARTICLE)
    assert exc.value.error_type == "overloaded" and len(calls) == 3


@pytest.mark.parametrize("message, error_type", [
    ("429 RESOURCE_EXHAUSTED: quota unavailable", "quota_exceeded"),
    ("Quota exceeded; service UNAVAILABLE (503)", "quota_exceeded"),
    ("Too many requests, model overloaded", "rate_limit"),
    ("API key not valid. Backend 503 UNAVAILABLE", "authentication"),
    ("403 PERMISSION_DENIED: caller unavailable", "authentication"),
    ("models/gemini-x is not found (503 INTERNAL)", "model_not_found"),
])
def test_no_retry_errors_win_over_overload_words(sleeps, message, error_type):
    generate, calls = _scripted(RuntimeError(message), OK)
    with pytest.raises(APILimitError) as exc:
        _offline_analyzer(generate).analyze_article(ARTICLE)
    assert exc.value.error_type == error_type and len(calls) == 1 and sleeps == []


@pytest.mark.parametrize("message", ["parsed 5030 tokens", "service temporarily unavailable"])
def test_unbounded_overload_words_are_not_retried(sleeps, message):
    generate, calls = _scripted(RuntimeError(message), OK)
    with pytest.raises(ValueError):
        _offline_analyzer(generate).analyze_article(ARTICLE)
    assert len(calls) == 1


def test_quota_is_never_retried(sleeps):
    generate, calls = _scripted(_quota(), OK)
    with pytest.raises(APILimitError) as exc:
        _offline_analyzer(generate).analyze_article(ARTICLE)
    assert exc.value.error_type == "quota_exceeded" and len(calls) == 1 and sleeps == []


def test_auth_error_is_never_retried(sleeps):
    generate, calls = _scripted(_auth(), OK)
    with pytest.raises(APILimitError) as exc:
        _offline_analyzer(generate).analyze_article(ARTICLE)
    assert exc.value.error_type == "authentication" and len(calls) == 1 and sleeps == []


def test_model_not_found_is_not_reported_as_rate_limit(sleeps):
    generate, calls = _scripted(genai_errors.ClientError(404, {"error": {
        "code": 404, "status": "NOT_FOUND", "message": "models/gemini-x is not found for API version v1beta, "
        "or is not supported for generateContent. Call ListModels to see the list of available models."}}))
    with pytest.raises(APILimitError) as exc:
        _offline_analyzer(generate).analyze_article(ARTICLE)
    assert exc.value.error_type == "model_not_found" and len(calls) == 1


def test_unknown_api_error_has_no_site_hint(sleeps):
    generate, calls = _scripted(genai_errors.ClientError(400, {"error": {
        "code": 400, "status": "INVALID_ARGUMENT", "message": "Request contains an invalid argument."}}))
    with pytest.raises(ValueError) as exc:
        _offline_analyzer(generate).analyze_article(ARTICLE, "https://note.com/u/n/x")
    assert len(calls) == 1 and "note.com" not in str(exc.value).lower()


@pytest.mark.parametrize("response, phrase", [
    (SimpleNamespace(text=None, parsed=None, prompt_feedback=SimpleNamespace(block_reason="SAFETY")), "refused"),
    (SimpleNamespace(text="{", parsed=None, candidates=[SimpleNamespace(finish_reason=SimpleNamespace(
        name="MAX_TOKENS"))]), "cut off"),
    (SimpleNamespace(text=None, parsed=None, candidates=[]), "empty"),
    (SimpleNamespace(text="{", parsed=None), "incomplete"),
])
def test_unusable_responses_give_clear_errors(response, phrase):
    with pytest.raises(ValueError) as exc:
        _offline_analyzer(lambda **kw: response).analyze_article(ARTICLE, "https://note.com/u/n/x")
    assert phrase in str(exc.value) and "note.com" not in str(exc.value).lower()


def test_text_property_raising_is_handled():
    class Blocked:
        parsed = None

        @property
        def text(self):
            raise ValueError("no candidates")

    with pytest.raises(GeminiError, match="empty"):
        analyzer_mod.GeminiVGCAnalyzer._parse_response(Blocked())


def test_error_context_site_hint_only_for_non_model_failures():
    analyzer = _offline_analyzer(None)
    url, content = "https://note.com/u/n/x", "x" * 500
    for model_error in (APILimitError("busy", "overloaded"), GeminiError("empty"), _overloaded()):
        assert analyzer._generate_error_context(content, url, model_error) == ""
    assert "Note.com" in analyzer._generate_error_context(content, url, KeyError("pokemon_team"))
    assert "Note.com" in analyzer._generate_error_context(content, "https://www.note.com/x", KeyError("x"))
    # hostname match, not substring
    assert "Note.com" not in analyzer._generate_error_context(content, "https://evilnote.com.example/x",
                                                              KeyError("x"))


def test_name_glossary_is_added_before_article(monkeypatch):
    seen = {}
    monkeypatch.setattr(analyzer_mod, "build_name_glossary", lambda text: "NAME GLOSSARY: ガオガエン = Incineroar")

    def generate(model, contents, config):
        seen["prompt"] = contents
        return OK

    _offline_analyzer(generate).analyze_article(ARTICLE)
    assert seen["prompt"].index("NAME GLOSSARY") < seen["prompt"].rindex("<article>")  # prompt text mentions <article> too


def test_broken_helpers_do_not_break_analysis(monkeypatch):
    def boom(*a):
        raise RuntimeError("helper bug")

    monkeypatch.setattr(analyzer_mod, "build_name_glossary", boom)
    monkeypatch.setattr(analyzer_mod, "cross_check_spreads", boom)
    result = _offline_analyzer(lambda **kw: OK).analyze_article(ARTICLE)
    assert result["pokemon_team"][0]["name"] == "Incineroar"


def test_cross_check_spreads_result_is_used(monkeypatch):
    seen = {}

    def cross_check(result, content):
        seen["content"] = content
        return {**result, "spread_check": "ok"}

    monkeypatch.setattr(analyzer_mod, "cross_check_spreads", cross_check)
    result = _offline_analyzer(lambda **kw: OK).analyze_article(ARTICLE)
    assert result["spread_check"] == "ok" and seen["content"] == ARTICLE


def test_image_calls_stop_after_first_api_error(monkeypatch):
    images = [{"data": "x", "format": "png", "url": f"https://e.com/{i}.png"} for i in range(3)]
    monkeypatch.setattr(analyzer_mod, "extract_images_from_url", lambda url, max_images: images)
    monkeypatch.setattr(analyzer_mod, "filter_vgc_images", lambda imgs: imgs)
    calls = []

    def vision(*a):
        calls.append(1)
        raise _overloaded()

    monkeypatch.setattr(analyzer_mod, "analyze_image_with_vision", vision)
    assert _offline_analyzer(None)._analyze_images_from_url("https://e.com/post") is None
    assert len(calls) == 1


def test_vision_errors_propagate_and_empty_reply_is_blank():
    from utils.image_analyzer import analyze_image_with_vision

    def client(outcome):
        def generate(**kw):
            if isinstance(outcome, Exception):
                raise outcome
            return outcome
        return SimpleNamespace(models=SimpleNamespace(generate_content=generate))

    with pytest.raises(genai_errors.ServerError):
        analyze_image_with_vision("eA==", "png", client(_overloaded()), "m")
    assert analyze_image_with_vision("eA==", "png", client(SimpleNamespace(text=None)), "m") == ""
