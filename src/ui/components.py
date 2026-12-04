"""
UI Components for Pokemon VGC Analysis application
Neon Dex design system with holographic cards and animated elements.
"""

import html as _html
import re
import streamlit as st
from typing import Dict, List, Any
from urllib.parse import urlparse
from datetime import datetime
from utils import (
    get_pokemon_sprite_url,
    get_pokemon_type_class,
    create_pokepaste,
)
from ui.samples import SAMPLE_ARTICLES


def esc(value: Any) -> str:
    """Escape a value for safe HTML interpolation."""
    return _html.escape(str(value)) if value is not None else ""


TRUNCATION_KEYS = ("truncated_chars", "chars_truncated", "content_truncated", "truncated")


def get_truncated_chars(result: Dict[str, Any]) -> int:
    """Characters cut from the article before analysis: 0 if none, -1 if cut but the count is unknown."""
    for key in TRUNCATION_KEYS:
        value = result.get(key)
        if isinstance(value, bool):
            if value:
                return -1
        elif isinstance(value, (int, float)) and value > 0:
            return int(value)
    return 0


def format_model_note(result: Dict[str, Any]) -> str:
    """Plain text naming the Gemini model behind a result, or "" for results that predate the field."""
    model = result.get("gemini_model")
    if not model:
        return ""
    return f"Translated with {model}" + (" (fallback)" if result.get("gemini_used_fallback") else "")


def render_truncation_notice(result: Dict[str, Any]) -> None:
    """Calm notice when a long article was cut to the analysis cap (renders nothing otherwise)."""
    cut = get_truncated_chars(result)
    if not cut:
        return
    from utils.config import Config
    cap = getattr(Config, "MAX_CONTENT_CHARS", None)
    amount = f"The last {cut:,} characters" if cut > 0 else "The end of the article"
    limit = f" ({cap:,} characters)" if cap else ""
    st.markdown(
        f"""
        <div class="info-block info-block--warning trunc-notice" role="status">
            <h4>Long article: partly analysed</h4>
            <p>{amount} went past the length limit{limit} and were not analysed,
            so details near the end may be missing. To cover them, paste just the team
            section using Article Text.</p>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_page_header():
    """Render the hero header. Compact when results are showing."""
    analysis_available = bool(st.session_state.get("analysis_result"))
    history_count = len(st.session_state.get("analysis_history", []))
    if analysis_available:
        status = "Analysis ready"
    elif history_count > 0:
        status = f"{history_count} previous {'analysis' if history_count == 1 else 'analyses'} saved"
    else:
        status = "Paste a URL or article text to begin"

    # Compact header when results are displayed to save vertical space
    if analysis_available:
        st.markdown(
            f"""
            <div class="page-hero" style="padding: var(--sp-4) var(--sp-2) var(--sp-3); margin-bottom: var(--sp-3);">
                <div class="hero-content">
                    <h1 style="font-size: 1.3rem; margin-bottom: var(--sp-1);">VGC Team Analyzer</h1>
                    <p class="hero-status">{esc(status)}</p>
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )
    else:
        st.markdown(
            f"""
            <div class="page-hero">
                <div class="hero-content">
                    <div class="hero-badge">
                        <span class="dot"></span>
                        AI-Powered Translation Engine
                    </div>
                    <h1>VGC Team Analyzer</h1>
                    <p class="hero-sub">Translate Japanese VGC articles into full team breakdowns instantly</p>
                    <p class="hero-status">{esc(status)}</p>
                </div>
                <div class="hero-divider"></div>
            </div>
            """,
            unsafe_allow_html=True,
        )


_KEY_ICON = (
    '<svg viewBox="0 0 24 24" width="28" height="28" fill="none" stroke="currentColor" stroke-width="2" '
    'stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" focusable="false">'
    '<circle cx="7.5" cy="15.5" r="4.5"/><path d="M10.7 12.3 21 2"/><path d="m16 7 3 3"/><path d="m19 4 2 2"/></svg>'
)

API_KEY_URL = "https://aistudio.google.com/app/apikey"


def render_onboarding():
    """Onboarding card shown when no API key is set, with an inline key form (the sidebar is
    collapsed on phones, so the key must be enterable without it)."""
    st.markdown(
        f"""
        <div class="onboarding-card">
            <div class="onboarding-card__icon">{_KEY_ICON}</div>
            <h2>Add your Gemini API key to start</h2>
            <p>The analyzer runs on your own free Google Gemini key. It is kept for this browser session only.</p>
            <ol class="onboarding-card__steps">
                <li class="onboarding-card__step"><span class="num">1</span> Get a free key</li>
                <li class="onboarding-card__step"><span class="num">2</span> Paste it below</li>
                <li class="onboarding-card__step"><span class="num">3</span> Analyze an article</li>
            </ol>
        </div>
        """,
        unsafe_allow_html=True,
    )
    with st.form("onboarding_key_form", border=False):
        key_col, btn_col = st.columns([3, 1], vertical_alignment="bottom")
        with key_col:
            key = st.text_input(
                "Gemini API key",
                type="password",
                placeholder="Paste your key (starts with AIza...)",
                key="onboarding_api_key",
            )
        with btn_col:
            submitted = st.form_submit_button("Save key", type="primary", width="stretch")
    if submitted:
        if key and key.strip():
            st.session_state.user_api_key = key.strip()
            st.session_state.analyzer = None
            st.rerun()
        else:
            st.error("Paste your API key into the box above, then press Save key.")
    st.link_button("Get a free API key from Google AI Studio", API_KEY_URL, icon=":material/open_in_new:")


SUPPORTED_HOSTS = ("note.com", "hatenablog", "hatena.ne.jp", "hateblo.jp")
URL_KEY = "article_url"  # session_state key of the Article URL widget


def fill_sample_url(url: str) -> None:
    """Quick-fill callback: puts a sample URL in the URL box. Callbacks run before the rerun renders the widget,
    so setting its state here is allowed. It never starts an analysis."""
    st.session_state[URL_KEY] = url


def render_analysis_input() -> tuple[str, str]:
    """Render input section for article analysis.

    Returns:
        Tuple of (input_type, content)
    """
    # "How it works" only on a ready-to-go first visit; onboarding covers the no-key case.
    if st.session_state.get("user_api_key") and not st.session_state.get("analysis_result"):
        st.markdown(
            """
            <div class="steps-grid">
                <div class="step-card">
                    <div class="step-card__num">01</div>
                    <div class="step-card__title">Input</div>
                    <div class="step-card__desc">Paste a Japanese VGC article URL or text</div>
                </div>
                <div class="step-card">
                    <div class="step-card__num">02</div>
                    <div class="step-card__title">Analyze</div>
                    <div class="step-card__desc">Gemini translates and extracts the team</div>
                </div>
                <div class="step-card">
                    <div class="step-card__num">03</div>
                    <div class="step-card__title">Export</div>
                    <div class="step-card__desc">Copy the Showdown paste or download the translation</div>
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )

    input_method = st.radio(
        "Input method",
        ["Article URL", "Article Text"],
        horizontal=True,
        help="Use Article Text if the page can't be read from its URL (paywalls, X/Twitter, images).",
    )

    if input_method == "Article URL":
        with st.popover("Try a sample article", icon=":material/science:"):
            st.caption("Fills in the URL only. Nothing is analysed until you press a button.")
            for i, sample in enumerate(SAMPLE_ARTICLES):
                st.button(sample["title"], key=f"sample_article_{i}", on_click=fill_sample_url,
                          args=(sample["url"],), type="tertiary")
        url = st.text_input(
            "Article URL",
            placeholder="https://note.com/example/article",
            help="Supported: note.com, Hatena blogs, and most public Japanese blogs",
            key=URL_KEY,
        )

        if url and url.strip():
            try:
                parsed = urlparse(url.strip())
            except ValueError:
                parsed = None
            if parsed is None or parsed.scheme not in ("http", "https") or not parsed.netloc:
                st.caption(":material/error: Enter the full link, starting with https://")
            elif any(h in parsed.netloc.lower() for h in SUPPORTED_HOSTS):
                st.caption(f":material/check_circle: Supported site ({parsed.netloc})")
            else:
                st.caption(":material/info: We'll try to read this page. If it fails, paste the article text instead.")

        return "url", url

    else:
        text = st.text_area(
            "Article text",
            height=200,
            placeholder="Paste the article content here for analysis...",
            help="Works well if the URL method doesn't support your article",
        )

        if text and text.strip():
            char_count = len(text.strip())
            if char_count > 100:
                st.caption(f":material/check_circle: {char_count:,} characters, ready to analyze")
            else:
                st.caption(f":material/info: {char_count} characters. Include the team section for best results.")

        return "text", text


_GAME_LABELS = {"champions": "Pokémon Champions", "sv": "Scarlet/Violet"}


def render_team_preview(preview: Dict[str, Any]) -> None:
    """The pre-analysis team preview from core.team_preview.preview_team (article text only, no AI)."""
    preview = preview if isinstance(preview, dict) else {}
    pokemon = [p for p in preview.get("pokemon") or [] if isinstance(p, dict)]
    warnings = [str(w) for w in preview.get("warnings") or []]
    if pokemon:
        rows = ""
        for p in pokemon:
            extras = " · ".join(esc(v) for v in (p.get("item"), p.get("ability")) if v)
            spread = f' <code>{esc(p["spread"])}</code>' if p.get("spread") else ""
            rows += f'<li><strong>{esc(p.get("name"))}</strong>{" · " + extras if extras else ""}{spread}</li>'
        game = _GAME_LABELS.get(preview.get("game"), "game not detected")
        st.markdown(
            f'<div class="info-block info-block--info team-preview">'
            f'<h4>Team preview: {len(pokemon)} found · {esc(game)}</h4>'
            f'<ul class="team-preview__list">{rows}</ul>'
            f'<p class="team-preview__note">Read from the article text only, before any AI call. '
            f'Press Analyze for the full translation.</p></div>',
            unsafe_allow_html=True,
        )
    if warnings:
        st.warning("\n".join(f"- {w}" for w in warnings), icon=":material/warning:")


_ACCURACY_BADGES = {
    "matched": ("Matched article", "acc-badge--matched", "Spread matches the numbers in the article text."),
    "corrected": ("Corrected from article", "acc-badge--corrected", ""),
    "missing": ("Unverified", "acc-badge--unverified", "No spread in the article text to check against."),
}


def accuracy_badge_html(entry: Any) -> str:
    """Badge for one result["accuracy"] entry (core.spread_parser.cross_check_spreads); "" without an entry.
    An unknown status shows as Unverified, never as verified."""
    if not isinstance(entry, dict):
        return ""
    status = entry.get("spread_status")
    label, cls, tip = _ACCURACY_BADGES.get(status, _ACCURACY_BADGES["missing"])
    if status == "corrected":
        tip = f"The AI read {entry.get('before') or 'none'}; the article says {entry.get('after') or 'unknown'}."
    if entry.get("name_source") == "model":
        tip += " Name not found in the article text."
    return f'<span class="acc-badge {cls}" title="{esc(tip.strip())}">{label}</span>'


def uses_stat_points(pokemon: Dict[str, Any], game: str = "") -> bool:
    """Champions spreads are Stat Points (32/66); Scarlet/Violet spreads are EVs (252/508)."""
    system = pokemon.get("stat_system")
    if system:
        return system == "SP"
    return "champions" in (game or "").lower()


def render_pokemon_card(pokemon: Dict[str, Any], index: int, game: str = "", accuracy: Any = None):
    """Render a Pokemon card with stats, moves, EVs, and strategy."""
    name = pokemon.get("name", "Unknown Pokemon")
    tera_type = pokemon.get("tera_type", "Unknown")
    ability = pokemon.get("ability", "Not specified")
    item = pokemon.get("held_item", "Not specified")
    nature = pokemon.get("nature", "Not specified")
    moves = pokemon.get("moves", [])
    evs = pokemon.get("evs", "Not specified")
    ev_explanation = pokemon.get("ev_explanation", "No explanation provided")

    sprite_url = get_pokemon_sprite_url(name)
    has_tera = tera_type not in ("Not specified", "Unknown", "", None)
    # No Tera (Champions, or not given): no type colour, so the top bar falls back to the accent.
    type_class = get_pokemon_type_class(tera_type).lower() if has_tera else ""
    stat_points = uses_stat_points(pokemon, game)
    tera_badge = f'<span class="pkmn-card__badge {type_class}">Tera: {esc(tera_type)}</span>' if has_tera else ""

    # Stagger animation delay based on card index
    delay = index * 0.1

    # Build the card as one continuous HTML string (no leading indentation,
    # no blank lines). Streamlit's Markdown parser ends a raw-HTML block at
    # the first blank line, which would cause everything after the first
    # `<div class="pkmn-stats">…</div>` to be printed as literal text.
    card_html = (
        f'<div class="pkmn-card" style="animation-delay: {delay}s;">'
        f'<div class="pkmn-card__hero {type_class}">'
        f'<span class="pkmn-card__slot">#{index + 1}</span>'
        f'<img src="{esc(sprite_url)}" alt="{esc(name)}" class="pkmn-card__sprite" '
        f'onerror="this.style.display=\'none\'" style="animation-delay: {delay + 0.2}s;"/>'
        f'<div class="pkmn-card__info">'
        f'<h2 class="pkmn-card__name">{esc(name)}</h2>'
        f'{tera_badge}{accuracy_badge_html(accuracy)}'
        f'</div>'
        f'</div>'
        f'<div class="pkmn-card__body">'
        f'<div class="pkmn-stats">'
        f'<div class="pkmn-stat">'
        f'<span class="pkmn-stat__label">Ability</span>'
        f'<span class="pkmn-stat__value">{esc(ability)}</span>'
        f'</div>'
        f'<div class="pkmn-stat pkmn-stat--accent">'
        f'<span class="pkmn-stat__label">Item</span>'
        f'<span class="pkmn-stat__value">{esc(item)}</span>'
        f'</div>'
        f'<div class="pkmn-stat">'
        f'<span class="pkmn-stat__label">Nature</span>'
        f'<span class="pkmn-stat__value">{esc(nature)}</span>'
        f'</div>'
        f'</div>'
        f'<div class="pkmn-card__section-title">Moves</div>'
        f'{_render_moves_html(moves)}'
        f'<div class="pkmn-card__section-title">{"Stat Points" if stat_points else "EVs"}'
        f'<span class="pkmn-card__section-hint">max {32 if stat_points else 252} per stat</span></div>'
        f'{_render_ev_html(evs, delay, 32 if stat_points else 252)}'
        f'{_render_strategy_html(ev_explanation)}'
        f'</div>'
        f'</div>'
    )
    st.markdown(card_html, unsafe_allow_html=True)


def _render_moves_html(moves: List[str]) -> str:
    """Generate HTML for move grid."""
    moves_list = moves[:4] if moves else []
    while len(moves_list) < 4:
        moves_list.append(None)

    html = '<div class="pkmn-moves">'
    for move in moves_list:
        if move and move != "Not specified":
            html += f'<div class="pkmn-move">{esc(move)}</div>'
        else:
            html += '<div class="pkmn-move pkmn-move--empty">--</div>'
    html += "</div>"
    return html


def _render_ev_html(evs, base_delay: float = 0, stat_max: int = 252) -> str:
    """Generate HTML for animated EV bars."""
    if evs == "Not specified" or not evs:
        label = "Stat Points" if stat_max == 32 else "EV spread"
        return f'<div class="pkmn-ev-empty">{label} not given in the article</div>'

    html = f'<div class="pkmn-ev-summary"><code>{esc(evs)}</code></div>'

    if "/" in str(evs):
        try:
            ev_values = [int(x.strip()) for x in str(evs).split("/")]
            if len(ev_values) == 6:
                labels = ["HP", "Atk", "Def", "SpA", "SpD", "Spe"]
                colors = [
                    "var(--ev-hp)", "var(--ev-atk)", "var(--ev-def)",
                    "var(--ev-spa)", "var(--ev-spd)", "var(--ev-spe)",
                ]

                html += '<div class="pkmn-evs">'
                for i, (label, value, color) in enumerate(zip(labels, ev_values, colors)):
                    pct = min((value / stat_max) * 100, 100) if value > 0 else 0
                    bar_delay = base_delay + 0.3 + (i * 0.08)
                    # Solid colour from the design token. Older versions used
                    # `linear-gradient(90deg, var(--ev-X), var(--ev-X)dd)` which
                    # is invalid CSS (you cannot concatenate `dd` to a var()
                    # token), so the fill rendered transparent and the bars
                    # looked empty.
                    fill_style = (
                        f'width:{pct:.1f}%;background:{color};'
                        f'animation-delay:{bar_delay:.2f}s;'
                    )
                    row_class = 'pkmn-ev' if value > 0 else 'pkmn-ev pkmn-ev--zero'
                    html += (
                        f'<div class="{row_class}">'
                        f'<span class="pkmn-ev__label">{label}</span>'
                        f'<div class="pkmn-ev__track">'
                        f'<div class="pkmn-ev__fill" style="{fill_style}"></div>'
                        f'</div>'
                        f'<span class="pkmn-ev__value">{value}</span>'
                        f'</div>'
                    )
                html += "</div>"
        except Exception:
            pass

    return html


def _render_strategy_html(ev_explanation: str) -> str:
    """Generate HTML for strategy reasoning block."""
    if not ev_explanation or ev_explanation == "No explanation provided":
        return ""

    return (
        f'<div class="pkmn-strategy">'
        f'<h4>Strategic Reasoning</h4>'
        f'<p>{esc(ev_explanation)}</p>'
        f'</div>'
    )


# Fallback strings the analyzer writes when it has no strategy text.
_STRATEGY_PLACEHOLDERS = {
    "Team strategy analysis recovered",
    "Team strategy details not fully extracted",
    "Strategy not specified",
    "Unable to process due to type error in validation",
    "",
}


def render_article_summary(analysis_result: Dict[str, Any]):
    """Render article summary with metadata and strategic analysis."""
    title = analysis_result.get("title", "VGC Team Analysis")
    author = analysis_result.get("author", "Unknown Author")
    tournament_context = analysis_result.get("tournament_context", "Not specified")
    regulation = analysis_result.get("regulation", "Not specified")
    game = analysis_result.get("game", "")

    tournament_html = f"<span>Tournament: <strong>{esc(tournament_context)}</strong></span>" if tournament_context != "Not specified" else ""
    game_html = f"<span>Game: <strong>{esc(game)}</strong></span>" if game and game != "Not specified" else ""
    model_note = format_model_note(analysis_result)
    model_html = f"<span>{esc(model_note)}</span>" if model_note else ""
    st.markdown(
        f"""
        <div class="summary-card">
            <h1>{esc(title)}</h1>
            <div class="summary-meta">
                <span>Author: <strong>{esc(author)}</strong></span>
                <span>Regulation: <strong>{esc(regulation)}</strong></span>
                {game_html}
                {tournament_html}
                {model_html}
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    # Team name pills
    pokemon_team = analysis_result.get("pokemon_team", [])
    if pokemon_team:
        names_html = ""
        for i, p in enumerate(pokemon_team):
            name = esc(p.get("name", "Unknown"))
            if i > 0:
                names_html += '<span class="team-inline__sep">/</span>'
            names_html += f'<span class="team-inline__name">{name}</span>'

        st.markdown(
            f"""
            <div class="team-inline">
                <span class="team-inline__label">Team</span>
                {names_html}
            </div>
            """,
            unsafe_allow_html=True,
        )

    overall_strategy = analysis_result.get("overall_strategy", "")
    if overall_strategy and overall_strategy not in _STRATEGY_PLACEHOLDERS:
        st.markdown(
            f"""
            <div class="info-block info-block--info">
                <h4>Overall Strategy</h4>
                <p>{esc(overall_strategy)}</p>
            </div>
            """,
            unsafe_allow_html=True,
        )

    col1, col2 = st.columns(2)

    with col1:
        team_strengths = analysis_result.get("team_strengths", "")
        _strengths_placeholders = {
            "Team strengths analysis not available",
            "Team strengths analysis not fully extracted",
            "Team strengths not specified",
            "",
        }
        if team_strengths and team_strengths not in _strengths_placeholders:
            st.markdown(
                f"""
                <div class="info-block info-block--success">
                    <h4>Strengths</h4>
                    <div>{esc(team_strengths).replace(chr(10), '<br>')}</div>
                </div>
                """,
                unsafe_allow_html=True,
            )

    with col2:
        team_weaknesses = analysis_result.get("team_weaknesses", "")
        _weakness_placeholders = {
            "Team weaknesses analysis not available",
            "Team weaknesses analysis not fully extracted",
            "Team weaknesses not specified",
            "",
        }
        if team_weaknesses and team_weaknesses not in _weakness_placeholders:
            st.markdown(
                f"""
                <div class="info-block info-block--danger">
                    <h4>Weaknesses</h4>
                    <div>{esc(team_weaknesses).replace(chr(10), '<br>')}</div>
                </div>
                """,
                unsafe_allow_html=True,
            )

    team_synergies = analysis_result.get("team_synergies", "")
    if team_synergies and not team_synergies.startswith("Team synergies analysis not available"):
        st.markdown(
            f"""
            <div class="info-block info-block--warning">
                <h4>Team Synergies</h4>
                <div>{esc(team_synergies).replace(chr(10), '<br>')}</div>
            </div>
            """,
            unsafe_allow_html=True,
        )

    meta_analysis = analysis_result.get("meta_analysis", "")
    if meta_analysis and not meta_analysis.startswith("Meta analysis not available"):
        st.markdown(
            f"""
            <div class="info-block info-block--info">
                <h4>Meta Analysis</h4>
                <div>{esc(meta_analysis).replace(chr(10), '<br>')}</div>
            </div>
            """,
            unsafe_allow_html=True,
        )

    # Full translation
    full_translation = analysis_result.get("full_translation", "")
    if full_translation and not full_translation.startswith("Full translation not available"):
        with st.expander("Full Article Translation", expanded=False):
            st.markdown(full_translation)


def render_pokemon_team(pokemon_team, game: str = "", accuracy: Any = None):
    """Render the Pokemon team with sprite grid and detailed cards."""
    st.markdown(
        """
        <h2 class="results-heading">Team</h2>
        """,
        unsafe_allow_html=True,
    )

    if not pokemon_team:
        st.warning("No Pokemon team data available")
        return

    # Handle both list and dictionary inputs
    if isinstance(pokemon_team, dict):
        if "pokemon" in pokemon_team:
            team_list = pokemon_team["pokemon"]
        else:
            team_list = list(pokemon_team.values())
    else:
        team_list = pokemon_team

    # Filter valid entries
    valid_pokemon = []
    for pokemon in team_list:
        if isinstance(pokemon, dict):
            valid_pokemon.append(pokemon)
        elif isinstance(pokemon, str):
            valid_pokemon.append({"name": pokemon, "role": "Unknown"})
    team_list = valid_pokemon

    if not team_list:
        st.warning("No valid Pokemon data found in team")
        return

    # Team sprite grid with staggered animations
    grid_html = '<div class="team-grid">'
    for pokemon in team_list:
        name = pokemon.get("name", "Unknown")
        sprite_url = get_pokemon_sprite_url(name)
        role = pokemon.get("role", "Unknown")
        grid_html += f"""
            <div class="team-grid__item">
                <img src="{esc(sprite_url)}" alt="{esc(name)}"
                     onerror="this.style.display='none'"/>
                <h4>{esc(name)}</h4>
                <p>{esc(role)}</p>
            </div>"""
    grid_html += "</div>"
    st.markdown(grid_html, unsafe_allow_html=True)

    # result["accuracy"] is in team order; the name check guards against entries the filter above dropped.
    acc = accuracy if isinstance(accuracy, list) else []
    entries = [acc[j] if j < len(acc) and isinstance(acc[j], dict) and acc[j].get("name") == p.get("name") else None
               for j, p in enumerate(team_list)]

    # Detailed cards, two per row (Streamlit stacks columns on phones)
    for i in range(0, len(team_list), 2):
        for col, j in zip(st.columns(2), range(i, min(i + 2, len(team_list)))):
            with col:
                render_pokemon_card(team_list[j], j, game, entries[j])


def render_export_section(analysis_result: Dict[str, Any]):
    """Render export functionality with one-click Pokepaste copy."""
    st.markdown('<h2 class="results-heading">Export</h2>', unsafe_allow_html=True)

    pokepaste_content = create_pokepaste(
        analysis_result.get("pokemon_team", []),
        analysis_result.get("title", "VGC Team"),
    )

    # st.code shows the paste and has a built-in copy button (replaces an inline-JS onclick button)
    st.markdown("**Showdown paste**")
    st.caption(
        "Copy with the button at the top right of the box, then in Showdown open "
        "Teambuilder, New team, Import from text."
    )
    st.code(pokepaste_content, language=None)

    corrections = [f"{e.get('name')}: {e.get('before')} → {e.get('after')}"
                   for e in analysis_result.get("accuracy") or []
                   if isinstance(e, dict) and e.get("spread_status") == "corrected"]
    corrections = corrections or [str(c) for c in analysis_result.get("spread_corrections") or []]
    if corrections:
        items = "".join(f"<li>{esc(c)}</li>" for c in corrections)
        st.markdown(
            f'<div class="info-block info-block--warning"><h4>Spreads corrected from the article</h4>'
            f'<ul class="team-preview__list">{items}</ul></div>',
            unsafe_allow_html=True,
        )

    share = format_share_text(analysis_result, st.session_state.get("current_url") or "")
    st.markdown("**Share**")
    st.caption("Copy a short summary of the team for Discord or a plain-text post.")
    discord_tab, plain_tab = st.tabs(["Discord", "Plain text"])
    with discord_tab:
        st.code(share["discord_md"], language=None)
    with plain_tab:
        st.code(share["compact"], language=None)

    col1, col2 = st.columns(2)

    with col1:
        translation_content = create_translation_export(analysis_result)
        st.download_button(
            label="Download Translation",
            data=translation_content,
            file_name=f"{analysis_result.get('title', 'vgc_translation')}.txt",
            mime="text/plain",
            help="Download complete English translation as text file",
            icon=":material/download:",
            width="stretch",
        )

    with col2:
        st.download_button(
            label="Download Pokepaste",
            data=pokepaste_content,
            file_name=f"{analysis_result.get('title', 'vgc_team')}_pokepaste.txt",
            mime="text/plain",
            help="Export team in pokepaste format",
            icon=":material/download:",
            width="stretch",
        )

    with st.expander("Raw JSON Data", expanded=False):
        st.json(analysis_result)


_PLACEHOLDERS = {"", "not specified", "unknown", "none", "n/a", "no item"}
_MENTION = re.compile(r"@(everyone|here)", re.IGNORECASE)


def _one_line(value: Any, limit: int = 0) -> str:
    """Collapse newlines and runs of whitespace; cut to limit characters with an ellipsis."""
    text = " ".join(str(value or "").split())
    return text[:limit - 1].rstrip() + "…" if limit and len(text) > limit else text


def _no_mentions(text: str) -> str:
    """Break @everyone / @here with a zero-width space so pasting the text pings nobody."""
    return _MENTION.sub("@​\\1", text)


def _discord_safe(text: str) -> str:
    """Backslash-escape Discord markdown. Escaping < also stops <@id>, <@&role> and <#channel> mentions."""
    return _no_mentions(re.sub(r"([\\`*_~|<>\[\]])", r"\\\1", text))


def _plain_safe(text: str) -> str:
    """Plain-text variant: drop <, > and backticks so no HTML tag or code span survives."""
    return _no_mentions(re.sub(r"[<>`]", "", text))


def format_share_text(result: Dict[str, Any], source_url: str) -> Dict[str, str]:
    """Share pack for a result: {"discord_md", "compact"}. Title, game / regulation, up to 6 "Name @ Item" lines,
    a one-line strategy (~200 chars) and the source URL (http/https only). Pure; neutralises markdown, HTML and
    mention injection from article or model text."""
    result = result if isinstance(result, dict) else {}
    title = _one_line(result.get("title"), 120) or "VGC Team"
    game = _one_line(result.get("game"))
    low = game.lower()
    game = ("Pokémon Champions" if "champions" in low
            else "Scarlet/Violet" if "scarlet" in low or "violet" in low or low == "sv"
            else "" if low in _PLACEHOLDERS else game)
    regulation = _one_line(result.get("regulation"))
    regulation = "" if regulation.lower() in _PLACEHOLDERS else regulation
    label = " · ".join(v for v in (game, regulation) if v)
    team = []
    for mon in (result.get("pokemon_team") or [])[:6]:
        mon = mon if isinstance(mon, dict) else {"name": mon}
        name = _one_line(mon.get("name"), 60) or "Unknown"
        item = _one_line(mon.get("held_item"), 60)
        team.append(name if item.lower() in _PLACEHOLDERS else f"{name} @ {item}")
    strategy = _one_line(result.get("overall_strategy"))
    strategy = "" if strategy in _STRATEGY_PLACEHOLDERS or strategy.lower() in _PLACEHOLDERS else _one_line(strategy, 200)
    url = re.sub(r"[\s<>`]", "", str(source_url or ""))
    url = _no_mentions(url) if re.match(r"https?://", url, re.IGNORECASE) else ""

    discord = [f"**{_discord_safe(title)}**"] + ([_discord_safe(label)] if label else [])
    discord += [f"- {_discord_safe(line)}" for line in team]
    discord += ([f"> {_discord_safe(strategy)}"] if strategy else []) + ([f"Source: <{url}>"] if url else [])
    compact = [_plain_safe(line) for line in (f"{title} ({label})" if label else title, " / ".join(team), strategy)
               if line] + ([url] if url else [])
    return {"discord_md": "\n".join(discord), "compact": "\n".join(compact)}


def create_translation_export(analysis_result: Dict[str, Any]) -> str:
    """Create formatted translation export content."""
    lines = []

    title = analysis_result.get("title", "VGC Team Analysis")
    lines.extend(["=" * 60, f"POKEMON VGC ANALYSIS: {title.upper()}", "=" * 60, ""])

    author = analysis_result.get("author", "Unknown")
    regulation = analysis_result.get("regulation", "Not specified")
    tournament = analysis_result.get("tournament_context", "Not specified")

    lines.extend([
        f"Author: {author}",
        f"Regulation: {regulation}",
        f"Game: {analysis_result.get('game', 'Not specified')}",
        f"Tournament Context: {tournament}",
        "",
    ])

    strategy = analysis_result.get("overall_strategy", "Not specified")
    lines.extend(["OVERALL STRATEGY:", "-" * 20, strategy, ""])

    pokemon_team = analysis_result.get("pokemon_team", [])
    if pokemon_team:
        lines.extend(["TEAM MEMBERS:", "-" * 15, ""])

        for i, pokemon in enumerate(pokemon_team, 1):
            name = pokemon.get("name", "Unknown")
            ability = pokemon.get("ability", "Not specified")
            item = pokemon.get("held_item", "Not specified")
            nature = pokemon.get("nature", "Not specified")
            tera = pokemon.get("tera_type", "Not specified")
            evs = pokemon.get("evs", "Not specified")
            role = pokemon.get("role", "Not specified")
            explanation = pokemon.get("ev_explanation", "Not specified")
            moves = pokemon.get("moves", [])

            lines.extend([
                f"{i}. {name}",
                f"   Ability: {ability}",
                f"   Item: {item}",
                f"   Nature: {nature}",
                f"   Tera Type: {tera}",
                f"   Role: {role}",
                f"   {'Stat Points' if pokemon.get('stat_system') == 'SP' else 'EVs'}: {evs}",
                f"   EV Reasoning: {explanation}",
                f"   Moves: {', '.join(moves)}",
                "",
            ])

    strengths = analysis_result.get("strengths", [])
    weaknesses = analysis_result.get("weaknesses", [])

    if strengths:
        lines.extend(["TEAM STRENGTHS:", "-" * 15])
        for strength in strengths:
            lines.append(f"  {strength}")
        lines.append("")

    if weaknesses:
        lines.extend(["TEAM WEAKNESSES:", "-" * 16])
        for weakness in weaknesses:
            lines.append(f"  {weakness}")
        lines.append("")

    meta_relevance = analysis_result.get("meta_relevance", "")
    if meta_relevance:
        lines.extend(["META RELEVANCE:", "-" * 15, meta_relevance, ""])

    lines.extend([
        "=" * 60,
        "Generated by Pokemon VGC Analysis Tool",
        "=" * 60,
    ])

    return "\n".join(lines)


def log_user_feedback(url: str, problem_type: str, description: str) -> bool:
    """Log user feedback to local file for developer review."""
    try:
        import json

        feedback_file = "feedback_log.txt"
        feedback_json = "feedback_data.json"
        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

        feedback_entry = {
            "timestamp": timestamp,
            "url": url,
            "problem_type": problem_type,
            "description": description,
            "id": hash(f"{timestamp}{url}{description}") % 10000,
        }

        text_entry = f"""
{'='*50}
FEEDBACK #{feedback_entry['id']} - {timestamp}
{'='*50}
URL: {url}
Problem Type: {problem_type}
Description: {description}
{'='*50}

"""

        with open(feedback_file, "a", encoding="utf-8") as f:
            f.write(text_entry)

        try:
            try:
                with open(feedback_json, "r", encoding="utf-8") as f:
                    feedback_data = json.load(f)
            except (FileNotFoundError, json.JSONDecodeError):
                feedback_data = {"feedback": []}

            feedback_data["feedback"].append(feedback_entry)

            with open(feedback_json, "w", encoding="utf-8") as f:
                json.dump(feedback_data, f, indent=2, ensure_ascii=False)
        except Exception:
            pass

        return True

    except Exception as e:
        st.error(f"Failed to log feedback: {str(e)}")
        return False


# Re-export from split modules for backward compatibility
from ui.sidebar import render_sidebar, render_image_analysis_section  # noqa: E402
from ui.css import apply_custom_css  # noqa: E402
