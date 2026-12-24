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
- Auth, quota, rate-limit, model-not-found and service-disabled failures raise
  `utils.errors.APILimitError` on the first failure (no retries, to protect the daily quota).
- Gemini overload (HTTP 500/503/504, `UNAVAILABLE`/`INTERNAL`/`DEADLINE_EXCEEDED`) raises
  `APILimitError(error_type="overloaded")` after at most 2 retries of the same request
  (waits about 2s then 6s, honouring a server retry-after, capped at 20s per wait and 26s total).
  Before giving up, each `analyzer.fallback_models` id (default `Config.get_fallback_models()`) is tried
  once; quota, 429, auth and invalid-request errors never fall back, and a missing fallback is skipped.
  `GeminiVGCAnalyzer(fallback_models=())` disables them.
  Image calls are never retried: the first error skips the remaining images and keeps the text result.
- An empty, blocked, cut-off or unparseable Gemini reply raises `core.analyzer.GeminiError`
  (a `ValueError`). Use `get_user_friendly_api_error_message(err)` for `APILimitError` UI text.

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
| `gemini_model`, `gemini_used_fallback` | Model id that produced the text result, and whether it was an overload fallback. Missing on results cached before this field. |

Each Pokemon: `name`, `ability`, `held_item`, `tera_type` (`"Not specified"` for Champions),
`nature`, `moves`, `evs` (string), `ev_spread` (dict keyed `HP`, `Attack`, `Defense`,
`Special Attack`, `Special Defense`, `Speed`, plus `total`), `ev_explanation`,
`role_in_team`, and `stat_system` (`"EV"` = 252/508, `"SP"` = Champions Stat Points 32/66).

## `core.scraper.ArticleScraper`

- `scrape_article(url) -> str | None`: fetch and extract article text. note.com `/n/` URLs
  use note's public JSON API first; Hatena Blog and liberty-note.com have site handling;
  other pages use generic HTML extraction. Every request goes through
  `utils.safe_fetch.safe_request`. There is no HEAD pre-flight. If every strategy fails, the
  `ValueError` names the last error (for example `403 Client Error`).
- `validate_url(url) -> bool`: HEAD through `safe_request`. A 403/405/501 answer is retried as a
  streamed GET whose body is not read (yakkun.com refuses HEAD).

## `core.pokemon_validator.PokemonValidator`

- `apply_pokemon_validation(result) -> dict`: name/form corrections and spread checks
  (EV or Stat Point limits from `core.schema.SPREAD_LIMITS`).
- `fix_pokemon_name_translations(result) -> dict`
- `is_valid_pokemon_name(name) -> bool`, `get_pokemon_suggestions(partial) -> list[str]`

## `utils.config`

- `Config.get_gemini_model() -> str`: `GEMINI_MODEL` from `.streamlit/secrets.toml`, then
  env, then `Config.DEFAULT_GEMINI_MODEL` (`"gemini-3.8-flash"`).
- `Config.get_fallback_models() -> tuple`: `GEMINI_FALLBACK_MODELS` (comma-separated) from secrets, then
  env, then `Config.DEFAULT_FALLBACK_MODELS` (`("gemini-3.5-flash-lite", "gemini-3.6-flash")`).
  Empty, `off` or `0` gives `()`.
- `Config.MAX_CONTENT_CHARS = 50_000`: article text cap used by the analyzer.
- `init_session_state()`: sets Streamlit session defaults (including `user_api_key`).

The app only uses the key pasted in the sidebar. `GeminiVGCAnalyzer()` called without
`api_key` falls back to Streamlit secrets or `GOOGLE_API_KEY` (`Config.get_google_api_key()`).

## `utils.utils`

- `assert_public_url(url)`: raises `ValueError` unless the URL is `http(s)`, has no
  userinfo (`@`) or `\` in the host part, and every resolved address is public. Blocked:
  loopback, RFC 1918, link-local (incl. 169.254.169.254), CGNAT 100.64/10, 0/8, reserved,
  multicast, `::1`, `fc00::/7`, `fe80::/10`, and IPv4-mapped/compatible IPv6 forms of these.
  Allowed exception: `198.18.0.0/15` (RFC 2544), which Clash / sing-box / VPN "fake-IP" DNS
  returns for real sites. It is a pre-check only: it does not pin the address.
- `resolve_public_ip(url) -> str`: the same checks, returning the validated address to pin.
- `SAFE_HOOKS` / `block_private_redirects`: legacy requests hook, kept for compatibility. It
  re-resolves on each redirect, so production code does not use it.

## `utils.safe_fetch`

- `safe_request(method, url, *, headers=None, timeout=20, stream=False, max_redirects=5,
  session=None) -> requests.Response`: the only way to fetch a user- or scrape-derived URL.
  It resolves the host once per hop, rejects the URL if any address is blocked, and connects to
  that exact IP. Host header, cookies, SNI and certificate verification use the original
  hostname, and verification stays on. Redirects are followed by hand: every hop is
  re-validated and re-pinned, 303 (and 301/302 after POST) becomes GET, https to http is
  refused, and once a hop leaves the starting origin (scheme, host, port) `Authorization`,
  `Proxy-Authorization` and `Cookie` are removed (Cookie is rebuilt from the session jar for the
  new URL). It raises `ValueError` for a blocked URL or hop, before connecting to it, and
  `requests.TooManyRedirects` past the cap. Pass a `requests.Session` to keep cookies; only its
  headers, auth and cookie jar are used, never its mounted adapters. `PinnedAdapter` refuses
  requests that safe_request did not pin. With `stream=True`, close the response to release
  the connection. Requires `requests>=2.32.4`.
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
