"""Streamlit AppTest coverage for the Analysis Home UI. Offline: no Gemini key or network needed."""

from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from ui.components import format_model_note, get_truncated_chars, uses_stat_points

APP = str(Path(__file__).resolve().parent.parent / "app.py")


def _mon(name, evs, system):
    return {
        "name": name, "ability": "Intimidate", "held_item": "Sitrus Berry", "nature": "Careful",
        "tera_type": "Not specified", "moves": ["Fake Out", "Knock Off", "Parting Shot", "Protect"],
        "evs": evs, "ev_explanation": "Bulk benchmark.", "role": "Support", "stat_system": system,
    }


CHAMPIONS_RESULT = {
    "title": "Sun Team", "author": "Kuroko", "regulation": "Reg MA", "game": "Pokemon Champions",
    "tournament_context": "Not specified", "overall_strategy": "Sun offense.",
    "pokemon_team": [_mon("Incineroar", "32/0/10/0/24/0", "SP")],
}
SV_RESULT = {**CHAMPIONS_RESULT, "game": "Scarlet/Violet", "regulation": "Reg H",
             "pokemon_team": [_mon("Incineroar", "252/0/4/0/252/0", "EV")]}


def _run(**state):
    at = AppTest.from_file(APP, default_timeout=60)
    for key, value in state.items():
        at.session_state[key] = value
    at.run()
    assert not at.exception, at.exception
    return at


def _markdown(at) -> str:
    return "\n".join(m.value for m in at.markdown)


def _button(at, label):
    return next(b for b in at.button if b.label == label)


def test_home_without_key_shows_onboarding_and_disables_analyze():
    at = _run()
    assert "Add your Gemini API key to start" in _markdown(at)
    assert _button(at, "Analyze").disabled
    assert any("enable Analyze" in c.value for c in at.caption)


def test_onboarding_form_saves_key_and_enables_analyze():
    at = _run()
    at.text_input(key="onboarding_api_key").input("test-key")
    _button(at, "Save key").click()
    at.run()
    assert at.session_state["user_api_key"] == "test-key"
    assert "Add your Gemini API key to start" not in _markdown(at)
    assert not _button(at, "Analyze").disabled


def test_onboarding_form_rejects_blank_key():
    at = _run()
    _button(at, "Save key").click()
    at.run()
    assert at.session_state["user_api_key"] is None
    assert at.error


def test_input_method_switches_between_url_and_text():
    at = _run(user_api_key="k")
    assert any(t.label == "Article URL" for t in at.text_input)
    next(r for r in at.radio if r.label == "Input method").set_value("Article Text").run()
    assert any(t.label == "Article text" for t in at.text_area)


def test_analyze_with_empty_input_warns():
    at = _run(user_api_key="k")
    _button(at, "Analyze").click()
    at.run()
    assert any("Paste an article URL" in w.value for w in at.warning)


def test_truncation_notice_renders_only_when_text_was_cut():
    at = _run(user_api_key="k", analysis_result={**CHAMPIONS_RESULT, "truncated_chars": 4200})
    assert "The last 4,200 characters" in _markdown(at)
    at = _run(user_api_key="k", analysis_result={**CHAMPIONS_RESULT, "truncated_chars": 0})
    assert "partly analysed" not in _markdown(at)


def test_results_label_stat_points_for_champions_and_evs_for_sv():
    md = _markdown(_run(user_api_key="k", analysis_result=CHAMPIONS_RESULT))
    assert "Stat Points" in md and "max 32 per stat" in md
    md = _markdown(_run(user_api_key="k", analysis_result=SV_RESULT))
    assert ">EVs<" in md and "max 252 per stat" in md


def test_results_put_input_behind_expander():
    at = _run(user_api_key="k", analysis_result=CHAMPIONS_RESULT)
    assert any(e.label == "Analyze another article" for e in at.expander)
    assert at.code  # Showdown paste with its copy button


@pytest.mark.parametrize("page,heading", [
    ("Help", "Getting Started"), ("Settings", "Display Preferences"), ("Switch Translation", "Coming Soon"),
])
def test_secondary_pages_render(page, heading):
    at = _run()
    at.selectbox[0].set_value(page).run()
    assert not at.exception
    assert heading in _markdown(at)


@pytest.mark.parametrize("theme", ["dark", "light"])
def test_theme_tokens_follow_session_theme(theme):
    assert f"active theme: {theme}" in _markdown(_run(theme=theme))


@pytest.mark.parametrize("result,expected", [
    ({}, 0), ({"truncated_chars": 0}, 0), ({"truncated_chars": 1234}, 1234),
    ({"content_truncated": True}, -1), ({"truncated": False}, 0),
])
def test_get_truncated_chars(result, expected):
    assert get_truncated_chars(result) == expected


@pytest.mark.parametrize("result,expected", [
    ({}, ""), ({"gemini_model": None}, ""),  # cached results from before the field: no note
    ({"gemini_model": "gemini-3.8-flash", "gemini_used_fallback": False}, "Translated with gemini-3.8-flash"),
    ({"gemini_model": "gemini-3.5-flash-lite", "gemini_used_fallback": True},
     "Translated with gemini-3.5-flash-lite (fallback)"),
])
def test_format_model_note(result, expected):
    assert format_model_note(result) == expected


def test_model_note_rendered_escaped_and_hidden_when_missing():
    md = _markdown(_run(user_api_key="k", analysis_result={**CHAMPIONS_RESULT, "gemini_model": "<b>m</b>",
                                                           "gemini_used_fallback": True}))
    assert "Translated with &lt;b&gt;m&lt;/b&gt; (fallback)" in md and "<b>m</b>" not in md
    assert "Translated with" not in _markdown(_run(user_api_key="k", analysis_result=CHAMPIONS_RESULT))


def test_uses_stat_points_falls_back_to_game():
    assert uses_stat_points({"stat_system": "SP"})
    assert not uses_stat_points({"stat_system": "EV"}, "Pokemon Champions")
    assert uses_stat_points({}, "Pokemon Champions")
    assert not uses_stat_points({}, "Scarlet/Violet")
