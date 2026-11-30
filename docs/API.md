# Python API

The main entry points inside `src/`. This is not a web API: the app has no HTTP backend.
Imports assume `src/` is on `sys.path` (as `app.py` and `pytest` set up). Last checked
against the code: 2026-11-30. For how the pieces fit together see `ARCHITECTURE.md`.

## `core.analyzer.GeminiVGCAnalyzer`

```python
from core.analyzer import GeminiVGCAnalyzer

analyzer = GeminiVGCAnalyzer(api_key=user_key)   # the app passes the key from the sidebar
analyzer.model_name                              # Config.get_gemini_model(), default "gemini-3.8-flash"

text = analyzer.scrape_article(url)              # str | None (delegates to ArticleScraper)
result = analyzer.analyze_article(text)          # text only
result = analyzer.analyze_article_with_images(text, url)  # text, then up to 3 page images if spreads are incomplete
```

- Calls Gemini with `response_schema=core.schema.TeamAnalysis` (JSON output).
- Article text is cleaned and capped at `Config.MAX_CONTENT_CHARS` (50,000 characters),
  then fenced with `core.prompts.wrap_article()`.
- Auth, quota and rate-limit failures raise `utils.errors.APILimitError` on the first
  failure (no retries). Use `get_user_friendly_api_error_message(err)` for UI text.

### Result dict

Built by `core.schema.to_result_dict()` and then validated. Main keys:

| Key | Notes |
|---|---|
| `title`, `author`, `regulation` | Strings from the article |
| `game` | `"Champions"` or `"Scarlet/Violet"` |
| `pokemon_team` | List of Pokemon dicts (below) |
| `overall_strategy`, `team_strengths`, `team_weaknesses`, `team_synergies`, `meta_analysis`, `tournament_context` | Strings |
| `full_translation`, `translation_notes`, `content_summary` | Strings |
| `is_cached_result`, `analysis_timestamp` | Added by the app / analyzer |
| `truncated_chars` | Characters dropped by the 50,000-char cap; 0 when nothing was cut. Not part of `TeamAnalysis`. |

Each Pokemon: `name`, `ability`, `held_item`, `tera_type` (`"Not specified"` for Champions),
`nature`, `moves`, `evs` (string), `ev_spread` (dict keyed `HP`, `Attack`, `Defense`,
`Special Attack`, `Special Defense`, `Speed`, plus `total`), `ev_explanation`,
`role_in_team`, and `stat_system` (`"EV"` = 252/508, `"SP"` = Champions Stat Points 32/66).

## `core.scraper.ArticleScraper`

- `scrape_article(url) -> str | None`: fetch and extract article text. note.com `/n/` URLs
  use note's public JSON API first; Hatena Blog and liberty-note.com have site handling;
  other pages use generic HTML extraction. All requests use the SSRF guard.
- `validate_url(url) -> bool`

## `core.pokemon_validator.PokemonValidator`

- `apply_pokemon_validation(result) -> dict`: name/form corrections and spread checks
  (EV or Stat Point limits from `core.schema.SPREAD_LIMITS`).
- `fix_pokemon_name_translations(result) -> dict`
- `is_valid_pokemon_name(name) -> bool`, `get_pokemon_suggestions(partial) -> list[str]`

## `utils.config`

- `Config.get_gemini_model() -> str`: `GEMINI_MODEL` from `.streamlit/secrets.toml`, then
  env, then `Config.DEFAULT_GEMINI_MODEL` (`"gemini-3.8-flash"`).
- `Config.MAX_CONTENT_CHARS = 50_000`: article text cap used by the analyzer.
- `init_session_state()`: sets Streamlit session defaults (including `user_api_key`).

API keys are not read from config. Users paste their key in the sidebar.

## `utils.utils`

- `assert_public_url(url)`: raises `ValueError` unless the URL is `http(s)` and resolves only
  to public IPs. `SAFE_HOOKS` (uses `block_private_redirects`) must be passed as
  `hooks=SAFE_HOOKS` on every request whose URL comes from users or scraped pages.
- `create_pokepaste(pokemon_team, team_name="VGC Team") -> str`: Showdown paste; skips
  placeholder values.
- `get_pokemon_sprite_url(name, form=None) -> str`: Showdown animated sprite, PokeAPI
  artwork fallback, then a placeholder.
- `create_content_hash(content) -> str`: used for result cache keys.

## Result cache (`app.py`)

`_result_cache()` is a `@st.cache_resource` dict shared across sessions, keyed by
`create_content_hash(f"{model}|{input_type}|{input}")`. Max 100 entries, in memory only.

## Tests

```bash
.venv/Scripts/python -m pytest -q
```

Offline tests live in `tests/` (SSRF guard, paste export, API errors, model config, name
corrections, Champions Stat Points, content truncation).
