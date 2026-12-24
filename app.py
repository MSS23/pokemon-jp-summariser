"""
Pokemon VGC Analysis Platform - Streamlit App
Simple, direct entry point for Streamlit Cloud deployment
"""

import sys
import os
from pathlib import Path
import logging

logging.basicConfig(level=logging.WARNING)

# Add src directory to Python path for imports
src_path = Path(__file__).parent / "src"
if str(src_path) not in sys.path:
    sys.path.insert(0, str(src_path))

import streamlit as st

st.set_page_config(
    page_title="VGC Team Analyzer",
    page_icon="⚔️",
    layout="wide",
    initial_sidebar_state="auto",
    menu_items={
        'Get Help': None,
        'Report a bug': None,
        'About': "VGC Team Analyzer - AI-powered Japanese VGC article translation"
    }
)

# Import application components - protected to show a useful error on failure
try:
    from core.analyzer import GeminiVGCAnalyzer, APILimitError, get_user_friendly_api_error_message
    from core.scraper import ArticleScraper
    from core.team_preview import preview_team
    from ui.components import (
        render_page_header,
        render_onboarding,
        render_analysis_input,
        render_team_preview,
        render_empty_sheet,
        render_article_summary,
        render_truncation_notice,
        render_pokemon_team,
        render_export_section,
        render_image_analysis_section,
        render_sidebar,
        apply_custom_css
    )
    from ui.pages import render_switch_translation_page, render_settings_page, render_help_page
    from utils.config import Config, init_session_state
    from utils.utils import create_content_hash
except Exception as e:
    st.error("Application failed to load. Please check that all dependencies are installed.")
    st.info("Try running: `pip install -r requirements.txt`")
    with st.expander("Diagnostic Information"):
        st.write(f"- Python Version: {sys.version}")
        st.write(f"- Working Directory: {os.getcwd()}")
        st.write(f"- Source Path: {src_path}")
        st.exception(e)
    st.stop()

# Initialize all session state keys in one place
init_session_state()

# Apply custom styling
apply_custom_css()

# --- Sidebar: Navigation (renders header, nav, API key, history, feedback) ---
current_page = render_sidebar()
st.session_state.current_page = current_page


# --- Helper functions ---

def get_analyzer():
    """Get or create analyzer instance with user's API key"""
    if not st.session_state.user_api_key:
        return None
    if st.session_state.analyzer is None:
        try:
            st.session_state.analyzer = GeminiVGCAnalyzer(api_key=st.session_state.user_api_key)
        except Exception as e:
            st.error(f"Failed to initialize analyzer: {str(e)}")
            return None
    return st.session_state.analyzer


@st.cache_resource
def _result_cache() -> dict:
    """Process-wide cache of successful analyses, keyed by model + input (URL or pasted text)."""
    # ponytail: in-memory, lost on restart and capped at 100 entries; move to disk/DB if reuse across restarts matters
    return {}


def process_analysis(input_type: str, content: str):
    """Process analysis request"""
    analyzer = get_analyzer()
    if not analyzer:
        st.error(
            "**No API key set.** Add your Google Gemini key in the sidebar, then press Analyze again.",
            icon=":material/key_off:",
        )
        st.caption("Get a free key from [Google AI Studio](https://aistudio.google.com/app/apikey).")
        return

    cache = _result_cache()
    cache_key = create_content_hash(f"{analyzer.model_name}|{input_type}|{content.strip()}")
    if cache_key in cache:
        st.session_state.analysis_result = {**cache[cache_key], "is_cached_result": True}
        st.session_state.current_url = content if input_type == "url" else None
        st.session_state.analysis_complete = True
        st.rerun()

    try:
        with st.status("Analyzing content...", expanded=True) as status:
            if input_type == "url":
                status.update(label="Scraping article...", state="running")
                scraped = st.session_state.get("scraped_article") or {}
                if scraped.get("url") == content.strip() and scraped.get("text"):
                    st.write("Using the page already fetched for the preview.")
                    scraped_content = scraped["text"]
                else:  # no preview, or the URL changed since: scrape again
                    st.write("Fetching and extracting article content...")
                    scraped_content = analyzer.scrape_article(content)
                if not scraped_content:
                    status.update(label="Couldn't read the article", state="error")
                    st.error(
                        "**Couldn't read that page.** It may be private, blocked, or mostly images. "
                        "Switch to **Article Text** and paste the article instead.",
                        icon=":material/link_off:",
                    )
                    return

                st.write(f"Extracted {len(scraped_content):,} characters of content.")
                status.update(label="Analyzing with Gemini AI...", state="running")
                st.write("Translating and extracting team data...")
                result = analyzer.analyze_article_with_images(scraped_content, content)
                st.session_state.current_url = content
            else:
                status.update(label="Analyzing with Gemini AI...", state="running")
                st.write("Translating and extracting team data...")
                result = analyzer.analyze_article(content)
                st.session_state.current_url = None

            status.update(label="Validating results...", state="running")
            st.write("Checking extracted team data...")

            # Validate and store results
            if result and isinstance(result, dict):
                pokemon_team = result.get("pokemon_team", [])

                if pokemon_team:
                    st.session_state.analysis_result = result
                    cache[cache_key] = result
                    if len(cache) > 100:
                        cache.pop(next(iter(cache)))
                    st.session_state.analysis_complete = True

                    # Save to history
                    from datetime import datetime
                    history_entry = {
                        "title": result.get("title", "Untitled"),
                        "author": result.get("author", "Unknown"),
                        "pokemon_count": len(pokemon_team),
                        "timestamp": datetime.now().strftime("%H:%M"),
                        "url": st.session_state.current_url,
                        "result": result,
                    }
                    history = st.session_state.get("analysis_history", [])
                    # Avoid duplicate consecutive entries
                    if not history or history[-1].get("title") != history_entry["title"]:
                        history.append(history_entry)
                        st.session_state.analysis_history = history[-10:]  # Keep last 10

                    status.update(label=f"Complete - {len(pokemon_team)} Pokemon extracted", state="complete")

                    st.rerun()
                else:
                    status.update(label="No team found", state="error")
                    st.error(
                        "**No team found in this article.** Check that it lists the Pokemon with their "
                        "moves or items, or paste just the team section as Article Text.",
                        icon=":material/search_off:",
                    )
                    if input_type == "url":
                        with st.expander("Diagnostic Information"):
                            scraped_len = len(scraped_content) if scraped_content else 0
                            st.write(f"**Scraped content length:** {scraped_len} characters")
                            if scraped_content:
                                st.write("**Content preview (first 500 chars):**")
                                st.code(scraped_content[:500], language=None)
            else:
                status.update(label="Analysis failed", state="error")
                st.error(
                    "**The AI returned an unreadable result.** Press Analyze to try again.",
                    icon=":material/error:",
                )

    except APILimitError as e:
        error_info = get_user_friendly_api_error_message(e)
        st.error(f"**{error_info['title']}**", icon=":material/hourglass_top:")
        with st.expander("What does this mean and how to fix it", expanded=True):
            st.markdown(error_info['message'])
            if error_info.get('tips'):
                st.markdown("**Tips:**")
                for tip in error_info['tips']:
                    st.markdown(f"- {tip}")

    except Exception as e:
        st.error(
            "**Something went wrong during analysis.** Try again, or paste the article as Article Text.",
            icon=":material/error:",
        )
        with st.expander("Technical details"):
            st.code(str(e) or type(e).__name__, language=None)
        with st.expander("Troubleshooting Help"):
            st.markdown("""
**Common solutions:**
- Check your internet connection
- Try shorter content
- Refresh the page
- Try the 'Article Text' input instead of URL
""")


def fetch_preview(url: str):
    """Scrape url for the team preview: plain HTTP, no Gemini, so it works without an API key. Keeps the text so
    Analyze can reuse it for the same URL. Never touches analysis_result."""
    with st.spinner("Reading the page..."):
        try:
            text = ArticleScraper().scrape_article(url) or ""
        except Exception:  # shown as the preview's "no article text" warning
            text = ""
    st.session_state.team_preview = {"url": url, "preview": preview_team(text)}
    st.session_state.scraped_article = {"url": url, "text": text} if text else None


def display_analysis_results():
    """Display analysis results"""
    result = st.session_state.analysis_result
    if not result:
        return

    render_truncation_notice(result)
    if result.get("is_cached_result"):
        st.caption(":material/bolt: Served from cache: this input was already analysed on this server, so no Gemini call was made.")
    render_article_summary(result)

    if result.get("pokemon_team"):
        render_pokemon_team(result.get("pokemon_team"), result.get("game", ""), result.get("accuracy"))

    # Show image analysis insights if available
    render_image_analysis_section(result)

    render_export_section(result)


# --- Page routing ---

if current_page == "Analysis Home":
    render_page_header()

    has_key = bool(st.session_state.user_api_key)
    has_result = bool(st.session_state.analysis_result)

    if not has_key:
        render_onboarding()

    # With results on screen the input steps back into an expander so the team is the focus.
    input_area = st.expander("Analyze another article", icon=":material/add:") if has_result else st.container()
    with input_area:
        input_type, content = render_analysis_input()
        clean = (content or "").strip()

        # Preview first (article text only, no Gemini, no key needed); only Analyze replaces results.
        preview_clicked = False
        if input_type == "url":
            preview_col, analyze_col = st.columns(2)
            with preview_col:
                preview_clicked = st.button("Fetch & preview", width="stretch", icon=":material/visibility:",
                                            help="Read the page and list the team it names, without using Gemini")
        else:
            analyze_col = st.container()
        with analyze_col:
            analyze_clicked = st.button("Analyze", type="primary", width="stretch", disabled=not has_key,
                                        icon=":material/translate:")
        if preview_clicked:
            if clean:
                fetch_preview(clean)
            else:
                st.warning("Paste an article URL first.", icon=":material/edit:")
        if analyze_clicked:
            if clean:
                process_analysis(input_type, content)
            else:
                st.warning("Paste an article URL or the article text first.", icon=":material/edit:")
        if not has_key:
            st.caption(":material/lock: Save your API key above to enable Analyze. Fetch & preview works without it.")

        preview = None
        if input_type == "url":
            stored = st.session_state.get("team_preview") or {}
            if clean and stored.get("url") == clean:  # a preview for another URL is stale
                preview = stored.get("preview")
        elif clean:
            preview = preview_team(clean)
        if preview is not None:
            render_team_preview(preview)
        if not has_result and not (isinstance(preview, dict) and preview.get("pokemon")):
            render_empty_sheet()  # the six slots the analysis fills

    if has_result:
        display_analysis_results()

elif current_page == "Switch Translation":
    render_switch_translation_page()

elif current_page == "Settings":
    render_settings_page()

elif current_page == "Help":
    render_help_page()
