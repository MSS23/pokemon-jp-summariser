# CLAUDE.md

Guidance for coding agents working on this repo. Last checked against the code: 2026-11-30.

## What this is

A single Streamlit app that turns Japanese Pokemon VGC team reports (note.com, Hatena Blog,
liberty-note.com, other public blogs) into English: a Showdown paste, EV / Stat Point
spreads with the author's reasoning, strategy notes and a full translation. Google Gemini
does the analysis with the **user's own API key** (BYOK).

Supports **Scarlet/Violet** (EVs, 252/508, Tera) and **Pokemon Champions** (Stat Points,
32/66, Mega Evolution, no Tera). Gemini returns a `game` field and the app sets each
Pokemon's `stat_system` to `"EV"` or `"SP"` from it.

## Dev commands

```bash
python -m venv .venv
.venv/Scripts/python -m pip install -r requirements-dev.txt   # .venv/bin/python on macOS/Linux
.venv/Scripts/python -m streamlit run app.py                    # http://localhost:8501
.venv/Scripts/python -m pytest -q
.venv/Scripts/ruff check .
```

Before merging, run the local gate (`scripts/check.ps1`, see `AGENTS.md` "Local gate"). It runs ruff,
pytest, a compile/import check and a browser smoke (`scripts/gate_smoke.py`), one gate at a time per PC
(`scripts/with-heavy-lock.mjs`, from the fleet-ops template. Its direct path, used without fleet-ops, differs:
it passes arguments verbatim without a shell. Keep that when re-copying; `tests/test_heavy_lock_shim.py` checks it).
The same gate runs on every push through `.githooks/pre-push`. Claude Code calls pass `scripts/hooks/safety-guard.mjs`
first (see `AGENTS.md` "Safety guard").
To drive a feature in a browser and keep proof, use `.cursor/skills/verify-pokemon-jp-summariser/SKILL.md`. It reuses
`start_server`, `open_screen`, `screenshot` and `SCREENS` from `gate_smoke.py`.
CI (`.github/workflows/ci.yml`) runs `ruff check .` and `pytest -q` only when started by hand
(`workflow_dispatch`). A newer run cancels the running one on the same ref (concurrency group), and
the job times out after 8 minutes. `tests/test_ci_workflow.py` pins these settings. Lint is ruff only (config in `pyproject.toml`); there is no black or flake8.
`.pre-commit-config.yaml` is optional local tooling and is not run in CI.

Live scripts (network; not run by pytest or CI, their offline tests are):

- `scripts/smoke_scrape.py`: scrapes the 5 reference articles (`scripts/_reference.py`) through
  `ArticleScraper.scrape_article` and checks expected Japanese substrings. Imports only
  `core.scraper`: `core/__init__.py` exports lazily (module `__getattr__`), so it never loads
  `core.analyzer` / `google.genai`. Keep it lazy. Options `--urls`, `--timeout`. Exit 1 on any failure.
- `scripts/live_e2e.py`: scrape + text-only `analyze_article`, scored against
  `tests/fixtures/golden/*.json` by `score_analysis()`. `score` is still the share of name, spread,
  game and (Champions) paste checks that passed. Alongside it, `omitted` / `unsupported` count golden
  name, item, ability and spread facts the result left out vs filled values that differ from golden
  (unknown golden fields skipped). The analyzer is built with
  `max_overload_retries=0` (no primary retry) but keeps the overload fallbacks, so an article is one
  request, or up to 3 when the primary is overloaded. Every `generate_content` call, fallbacks
  included, is counted (`report["gemini_attempts"]`, plus per article with `gemini_model` /
  `gemini_used_fallback`) and `--budget N` (default 5) caps attempts, not articles. Stops at the
  first quota / 429 (never a fallback), or when an article is still overloaded after every
  fallback. `--dry-scrape`, `--out report.json`. It is the one place
  that reads `GEMINI_API_KEY` from the environment (a dev tool, not the app). During the run a
  `logging.Filter` on every logger and handler, wrapped stdout/stderr and a recursive report scrub
  replace the key with `***`, including SDK errors the analyzer logs itself.

## Configuration

- **API key:** none in config. Users paste a Gemini key in the sidebar; it stays in their
  Streamlit session. Do not add `GOOGLE_API_KEY` as a required setting or read keys from env.
- **`GEMINI_MODEL`** (optional): env var or `.streamlit/secrets.toml`. Default
  `gemini-3.8-flash` (`Config.DEFAULT_GEMINI_MODEL`, read via `Config.get_gemini_model()`).
  Do not send `temperature` / `top_p` / `top_k`; newer Gemini models reject them.
- **`GEMINI_FALLBACK_MODELS`** (optional): env var or `.streamlit/secrets.toml`, comma-separated.
  Default `gemini-3.5-flash-lite,gemini-3.6-flash` (`Config.DEFAULT_FALLBACK_MODELS`, read via
  `Config.get_fallback_models()`). Empty, `off` or `0` disables fallbacks. Only use stable text
  model ids from https://ai.google.dev/gemini-api/docs/models (no `-latest` aliases, image/TTS/Live/Gemma, or ids
  missing from that page).

## Layout

```
app.py              Routing, process_analysis(), in-memory result cache (_result_cache)
src/core/
  scraper.py        ArticleScraper (note.com JSON API, Hatena, liberty-note, FC2, livedoor, yakkun,
                    HTML fallback)
  spread_parser.py  Deterministic spread finder; cross_check_spreads() checks Gemini's spreads
                    against the article text and sets result["accuracy"] (per-card badges)
  team_preview.py   preview_team(): team, game and spreads from the article text alone (no Gemini)
  analyzer.py       GeminiVGCAnalyzer (preprocess, Gemini call, image merge, validation)
  prompts.py        Analysis prompt; wrap_article() fences untrusted article text
  schema.py         Pydantic TeamAnalysis response_schema; SPREAD_LIMITS; to_result_dict()
  pokemon_validator.py  Name/form corrections, spread validation (EV or SP)
src/ui/             components.py, sidebar.py, pages.py, css.py, samples.py (quick-fill articles)
src/utils/          config.py, utils.py (SSRF checks, sprites, paste), safe_fetch.py (pinned fetch),
                    image_analyzer.py, errors.py
src/data/translations.py  Japanese to English tables
src/data/name_lookup.py   Official JP -> EN names (PokeAPI data + Showdown forms); prompt glossary
scripts/            smoke_scrape.py, live_e2e.py, _reference.py (live checks, see Dev commands)
tests/              Offline pytest suite (pythonpath = src); fixtures/sites (saved articles),
                    fixtures/golden (expected teams for live_e2e)
```

Imports inside `src/` are top-level (`from core.analyzer import ...`, `from utils.config import ...`)
because pytest and the app put `src/` on the path.

## Facts that are easy to get wrong

- **Fetch & preview** (`app.fetch_preview`, `core.team_preview.preview_team`) scrapes with
  `ArticleScraper` only: no Gemini, no API key, and it never touches `analysis_result` (only the
  Analyze click replaces results). Analyze reuses `st.session_state.scraped_article` when the URL is
  unchanged. Preview items/abilities come only from labelled fields (持ち物 / 特性 / item / ability,
  plain or table cells) or `name @ item` set headers in that Pokémon's own section, and only when
  exactly one value is given; prose near a heading is never used.
- **Accuracy badges** read `result["accuracy"]` (matched / corrected / missing → "Unverified"); an
  unknown status never shows as verified. Corrections are listed under Export.
- **Samples** (`ui/samples.py`) must match `scripts/_reference.py` URLs (a test checks it); the
  quick-fill callback sets only `st.session_state["article_url"]`.
- **Share pack** (`ui.components.format_share_text`) is shown only through `st.code`; Discord text
  backslash-escapes markdown and `<` (blocks `<@id>` mentions) and breaks `@everyone` / `@here`.

- Article text is capped at **50,000 characters** (`Config.MAX_CONTENT_CHARS`) in
  `analyzer._preprocess_content_for_analysis`, the single truncation point for URL and pasted
  text. The result dict carries `truncated_chars` (0 when nothing was cut). It was 30,000
  before commit `bae2b4b`.
- Gemini output is **structured JSON** (`response_schema=TeamAnalysis`), not free text parsing.
- Image analysis runs only for URLs, only when the text result lacks six full spreads, and
  sends at most **3** images (`MAX_IMAGE_CALLS`).
- Spread limits: EV 252/508, Champions Stat Points 32/66 (`schema.SPREAD_LIMITS`). EVs step
  by 4; Stat Points do not.
- Result cache: process-wide dict, keyed by model + input, max **100** entries, lost on
  restart. No SQLite, no `CacheManager`.
- Sprites: Showdown animated sprites first, PokeAPI static artwork as fallback. PokeAPI is
  not used for team data.
- Every fetch of a user- or scrape-derived URL (article, note.com API, images, every redirect
  hop) goes through `utils.safe_fetch.safe_request`. Never call `requests.get/head` or a bare
  `requests.Session` on such a URL; use `safe_request(..., session=s)` when cookies must persist.
  What it does:
  - Resolves the host **once** per hop (`utils.utils.resolve_public_ip`) and rejects the URL if
    **any** address is blocked: loopback, RFC 1918, link-local (incl. 169.254.169.254), CGNAT,
    0/8, reserved, multicast, `::1`, `fc00::/7`, `fe80::/10`, and IPv4-mapped/compatible IPv6
    forms of these. `198.18.0.0/15` is allowed (Clash / sing-box / VPN fake-IP DNS). Non-http(s)
    schemes, userinfo (`@`) and `\` in the host part are refused.
  - Pins that IP: `PinnedAdapter` connects to it while the URL, Host header, cookies, TLS SNI and
    certificate check keep the original hostname (verification stays on). That closes the
    DNS-rebinding gap of "check, then let requests resolve again". Pools are keyed by IP plus
    hostname and no proxy is ever used, so nothing re-resolves the name. `safe_request` calls
    `PinnedAdapter.send` itself, so adapters mounted on a caller's session are never used.
  - Fails closed: needs `requests>=2.32.4` (import fails if `HTTPAdapter` lacks the pool-key hooks),
    and every connection pool is checked to be bound to the pinned IP before sending.
  - Follows redirects by hand (max 5): each hop is re-resolved, re-validated and re-pinned
    before connecting, and a blocked hop raises `ValueError("Redirect to ... blocked: ...")`.
    https to http is refused. Once a hop leaves the starting origin (scheme, host, port),
    `Authorization`, `Proxy-Authorization` and `Cookie` are removed after the session merge,
    and `Cookie` is rebuilt from the session jar for the new URL.
  - With `stream=True` the per-call adapter (and owned session) closes when the response closes;
    on errors it closes at once.
  - `assert_public_url` (pre-check) and `SAFE_HOOKS`/`block_private_redirects` still exist for
    compatibility, but nothing in production relies on requests' own redirect following.
- `scrape_article` sends no HEAD pre-flight (yakkun.com answers HEAD 403 but GET 200). When
  every strategy fails, the error names the last failure, for example the HTTP status.
  `validate_url` still exists and retries a 403/405/501 HEAD as a streamed GET.
- Gemini overload retry (`analyzer._generate_standard`): HTTP 500/503/504 or status
  `UNAVAILABLE`/`INTERNAL`/`DEADLINE_EXCEEDED` become `APILimitError(error_type="overloaded")`.
  The text call is retried at most 2 times, waiting `OVERLOAD_BACKOFF` 2s then 6s plus 0-0.5s
  jitter. A server retry-after can lengthen a wait. Each wait is capped at 20s
  (`MAX_RETRY_WAIT`) and all waits at 26s total (`RETRY_BUDGET`). Never retried: 429 rate limit
  and quota errors, auth/permission/service-disabled errors, model-not-found, and image
  (vision) calls. `GeminiVGCAnalyzer(max_overload_retries=N)` caps the retries per instance
  (default None = all, which the app uses; `scripts/live_e2e.py` passes 0).
- Overload fallback (same function): when the primary is still overloaded after its retries,
  each `fallback_models` id is tried once with the same prompt and schema, no wait, no retry.
  Overload or model-not-found on a fallback moves to the next one; quota / 429 / auth /
  invalid-request raise at once. All overloaded raises the usual `overloaded` error.
  `self.model_name` never changes, so vision stays on the primary. The result records
  `gemini_model` and `gemini_used_fallback`; `ui.components.format_model_note()` shows them under
  the summary (hidden for older cached results). `GeminiVGCAnalyzer(fallback_models=())`
  disables them per instance (tests' `_offline_analyzer` defaults to none).
- Rendered strings must go through `ui.components.esc()` (HTML escaping).

## Not in this repo any more

`streamlit-app/`, `shared/`, `react-app/`, `database/`, `cache_manager.py`, `vgc_analyzer.py`,
a flat `config.py`, and the FastAPI backend (`app/backend/*`, deleted in `e0edf6d`). Do not
recreate them from old docs. `docs/historical/` holds archived material only.

## Docs to keep in sync

`README.md`, `docs/ARCHITECTURE.md`, this file, and `.env.example` when you change setup,
config, layout or behaviour.
