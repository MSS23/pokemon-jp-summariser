# Architecture

Last checked against the code: 2026-11-30 (after PR #3, commit `108cbd89`).

The app is a single Streamlit process. There is no backend service, no database and no
server-held API key. Each user brings their own Gemini API key.

## Layout

```
app.py              Entry point: page routing, analysis flow, in-memory result cache
src/core/
  scraper.py        ArticleScraper: fetch + extract article text (note.com JSON API,
                    Hatena Blog, liberty-note.com, generic HTML fallback)
  analyzer.py       GeminiVGCAnalyzer: preprocess text, call Gemini, merge image data,
                    validate and score the result
  prompts.py        Analysis prompt + wrap_article() fence for untrusted article text
  schema.py         Pydantic TeamAnalysis response schema, is_champions(), to_result_dict()
  pokemon_validator.py  PokemonValidator: fixes known name/form mistranslations,
                    validates EV / Stat Point spreads
src/ui/
  components.py     Input form, Pokemon cards, team showcase, summary, export section
  sidebar.py        Navigation, API key input, history, theme, feedback
  pages.py          Switch Translation, Settings, Help, feedback viewer pages
  css.py            Theme tokens and custom CSS
src/utils/
  config.py         Config (Gemini model, MAX_CONTENT_CHARS) and init_session_state()
  utils.py          SSRF guard, sprite URLs, EV parsing, Showdown paste builder, hashing
  image_analyzer.py Image extraction from the article page and Gemini vision prompts
  errors.py         APILimitError and user-facing API error messages
src/data/
  translations.py   Japanese to English tables (Pokemon, moves, items, abilities, natures, stats)
tests/              Offline pytest suite
```

## Analysis flow

```mermaid
flowchart LR
    U[User: URL or pasted text<br/>+ Gemini key in sidebar] --> A[app.py process_analysis]
    A -->|cache hit| R[UI render]
    A -->|URL| S[scraper.py<br/>SSRF-guarded fetch]
    S --> G[analyzer.py + prompts.py<br/>Gemini, structured JSON]
    A -->|text| G
    G -->|fewer than 6 full spreads| I[image_analyzer.py<br/>up to 3 image calls]
    I --> G
    G --> V[pokemon_validator.py]
    V --> R
    R --> P[Showdown paste / .txt exports]
```

1. **Input.** The user pastes a URL or the article text. `app.py` builds a cache key from
   the model id, the input type and the input, and returns a cached result if there is one.
2. **Scrape** (URL only). `ArticleScraper` fetches the page. note.com articles are read
   through note's public JSON API; other sites fall back to HTML extraction. Paywalled
   note.com content is not available; only the free part is analysed.
3. **Analyse.** `GeminiVGCAnalyzer` cleans the text and caps it at
   `Config.MAX_CONTENT_CHARS` (50,000 characters, cut at a sentence/paragraph boundary).
   This is the single truncation point for URLs and pasted text; the result's
   `truncated_chars` says how many characters were dropped (0 if none). It then wraps it
   in an `<article>` fence (`prompts.wrap_article`) so the model treats it as data, and calls
   Gemini with `response_mime_type="application/json"` and `response_schema=TeamAnalysis`.
   No `temperature` / `top_p` / `top_k` are sent.
4. **Images** (URL only). If the text result does not already have six full spreads, up to
   3 images from the page are sent to Gemini vision and merged into the result.
5. **Validate.** `PokemonValidator` corrects known mistranslations and checks spreads.
6. **Render.** `src/ui/` shows the team cards, spreads with the author's reasoning, strategy
   sections, the full translation, and a Showdown paste (`create_pokepaste` in `utils.py`)
   in a copyable code block, plus downloadable `.txt` files.

## Games: Scarlet/Violet and Champions

Gemini fills a `game` field in the schema. `schema.to_result_dict()` sets each Pokemon's
`stat_system`:

- **Scarlet/Violet:** EVs, 252 per stat / 508 total, Tera types.
- **Champions:** Stat Points, 32 per stat / 66 total (`SPREAD_LIMITS` in `schema.py`),
  Mega Evolution, no Tera (Tera is set to "Not specified").

Cards, stat bars, validation and the paste all follow `stat_system`.

## Model selection

`Config.get_gemini_model()` returns `GEMINI_MODEL` from `.streamlit/secrets.toml`, then the
`GEMINI_MODEL` env var, then the default `gemini-3.8-flash`. Text and image calls use the
same model.

## API key (BYOK)

The user pastes a Gemini key in the sidebar. It lives in `st.session_state` for that browser
session only and is never written to disk or logged. `app.get_analyzer()` builds a
`GeminiVGCAnalyzer` per session from that key.

## Result cache

`app._result_cache()` is a plain dict behind `@st.cache_resource`, so it is shared by all
sessions in the process. Keys are a hash of model + input type + input (URL or pasted text).
Only successful results with a team are stored. It holds at most 100 entries (oldest evicted
first) and is lost when the process restarts. There is no disk or SQLite cache.

## Sprites

`get_pokemon_sprite_url()` in `src/utils/utils.py` prefers Pokemon Showdown animated sprites
and falls back to PokeAPI static artwork, then to a placeholder. PokeAPI is used for sprites
only; team data comes from Gemini.

## Security

- **SSRF guard** (`assert_public_url`, `block_private_redirects` in `src/utils/utils.py`):
  user URLs, every redirect hop and scraped image URLs must be `http(s)`, carry no userinfo,
  and resolve only to public IPs (any blocked address rejects the URL). Still blocked:
  loopback, private, link-local/metadata, CGNAT, reserved, multicast, IPv6 ULA/link-local
  and IPv4-mapped forms of these. `198.18.0.0/15` is allowed because fake-IP DNS in
  Clash / sing-box / VPN apps answers real hostnames with it.
- **Prompt injection:** article text is fenced as untrusted data (see step 3). Rendered
  output is HTML-escaped (`ui.components.esc`).
- **Keys:** BYOK, session-only (see above).

There is no domain allowlist, robots.txt check, rate limiting or PII redaction. Those
belonged to the deleted FastAPI backend; see `docs/historical/COMPLIANCE_CHECKLIST.md`.

## Deployment

Runs locally with `streamlit run app.py`. It can be deployed to Streamlit Community Cloud
(`app.py` entry, `requirements.txt`, Python 3.11 via `runtime.txt`, no required secrets).
There is no working public deployment at the moment.
