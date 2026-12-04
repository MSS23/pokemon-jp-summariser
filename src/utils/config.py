"""
Configuration management for Pokemon VGC Analysis application
"""

import os
import streamlit as st

# Re-export translations from centralized module for backward compatibility
from data.translations import (
    ITEM_TRANSLATIONS,
    POKEMON_NAME_TRANSLATIONS,
    MOVE_NAME_TRANSLATIONS,
    EV_STAT_TRANSLATIONS,
    NATURE_TRANSLATIONS,
    ABILITY_TRANSLATIONS,
)


def init_session_state():
    """Initialize all session state keys with defaults. Call once at app startup."""
    defaults = {
        "analysis_result": None,
        "current_url": None,
        "analysis_complete": False,
        "current_page": "Analysis Home",
        "user_api_key": None,
        "analyzer": None,
        "feedback_url": "",
        "feedback_description": "",
        "feedback_submitted": False,
        "analysis_history": [],
        "theme": "dark",
    }
    for key, value in defaults.items():
        if key not in st.session_state:
            st.session_state[key] = value


class Config:
    """Application configuration management"""

    GOOGLE_API_KEY = None
    # Override with GEMINI_MODEL (env var or Streamlit secret). 2.5 Flash reroutes to 3.5 Flash-Lite on 2026-12-01.
    DEFAULT_GEMINI_MODEL = "gemini-3.8-flash"
    # Tried once each, in order, when the primary model is still overloaded (503) after its retries. Stable text
    # models from https://ai.google.dev/gemini-api/docs/models. Override with GEMINI_FALLBACK_MODELS.
    DEFAULT_FALLBACK_MODELS = ("gemini-3.5-flash-lite", "gemini-3.6-flash")

    # Article text cap shared by the analyzer (which cuts and reports truncated_chars) and the scraper's
    # truncation helper. 50k chars is far below Gemini 3.8 Flash's context; it only stops abusive pages.
    MAX_CONTENT_CHARS = 50_000

    @classmethod
    def init_config(cls, user_api_key: str = None):
        """Initialize configuration from user input, environment, or Streamlit secrets"""
        if user_api_key:
            cls.GOOGLE_API_KEY = user_api_key
            return

        try:
            cls.GOOGLE_API_KEY = st.secrets.get("google_api_key") or st.secrets.get("GOOGLE_API_KEY")
            if cls.GOOGLE_API_KEY:
                return
        except (KeyError, FileNotFoundError, AttributeError):
            pass

        cls.GOOGLE_API_KEY = os.getenv("GOOGLE_API_KEY")

    @classmethod
    def get_google_api_key(cls, user_api_key: str = None) -> str:
        """Get Google API key, initializing if needed"""
        if cls.GOOGLE_API_KEY is None or user_api_key:
            cls.init_config(user_api_key)
        return cls.GOOGLE_API_KEY

    @classmethod
    def get_gemini_model(cls) -> str:
        """Gemini model id: GEMINI_MODEL from Streamlit secrets or env, else the default."""
        try:
            model = st.secrets.get("GEMINI_MODEL")
        except Exception:  # no secrets.toml
            model = None
        return model or os.getenv("GEMINI_MODEL") or cls.DEFAULT_GEMINI_MODEL

    @classmethod
    def get_fallback_models(cls) -> tuple:
        """Overload fallback model ids: GEMINI_FALLBACK_MODELS (comma-separated) from Streamlit secrets or env,
        else the defaults. Empty, "off" or "0" turns fallbacks off."""
        try:
            raw = st.secrets.get("GEMINI_FALLBACK_MODELS")
        except Exception:  # no secrets.toml
            raw = None
        if raw is None:
            raw = os.getenv("GEMINI_FALLBACK_MODELS")
        if raw is None:
            return cls.DEFAULT_FALLBACK_MODELS
        if isinstance(raw, (list, tuple)):  # a TOML array in secrets.toml
            raw = ",".join(map(str, raw))
        if raw.strip().lower() in ("", "off", "0"):
            return ()
        return tuple(dict.fromkeys(m.strip() for m in raw.split(",") if m.strip()))  # ordered, no repeats
