# VGC Team Analyzer (Japanese article summariser)

Paste a Japanese Pokémon VGC team report (note.com, Hatena Blog, liberty-note.com, or any public blog) and get it back in English:

- the team as a **Showdown-importable paste** (item, ability, Tera type, nature, EVs, moves), with a copy button
- works for both **Pokémon Champions** (Stat Points 32/66, Mega Evolution, no Tera) and **Scarlet/Violet** (EVs 252/508, Tera). Gemini sets a `game` field and the cards, bars and paste follow it
- EV / Stat Point spreads, plus the author's reasoning for them ("survives X", "outspeeds Y") translated with full stat names
- team strategy, strengths/weaknesses, synergies and a full English translation of the article
- downloadable translation and paste `.txt` files
- **Fetch & preview** before Analyze: reads the page and lists the team it names (items, abilities, spreads where the text states them) without Gemini and without an API key, so you know the page came through before spending quota. Analyze then reuses the fetched text. Pasted text is previewed as you go
- **accuracy badges** on each card: "Matched article", "Corrected from article" or "Unverified" (no spread in the text to check), from a deterministic parse of the article; corrections are listed under Export
- **Try a sample article**: five reference articles that fill the URL box (nothing runs until you press a button)
- **share pack** under Export: a Discord-safe summary and a plain-text one (title, game, up to 6 `Name @ Item`, one-line strategy, source URL)

It is a single Streamlit app. Analysis is done by Google Gemini using **the user's own API key**, which they paste into the sidebar. The key is kept in their Streamlit session only and never stored on the server.

## Run locally

```bash
python -m venv .venv
.venv/Scripts/python -m pip install -r requirements-dev.txt   # Windows; use .venv/bin/python on macOS/Linux
.venv/Scripts/python -m streamlit run app.py
```

Open http://localhost:8501, paste a Gemini API key from [Google AI Studio](https://aistudio.google.com/app/apikey) into the sidebar, then paste an article URL or its text.

The app only uses the key pasted into the sidebar, and keeps it in the session. The live test script `scripts/live_e2e.py` reads `GEMINI_API_KEY` from the environment only; `scripts/smoke_scrape.py` and `live_e2e.py --dry-scrape` need no key. See "Live checks" under [Tests and lint](#tests-and-lint).

## Configuration

| Setting | Where | Default | Purpose |
|---|---|---|---|
| Gemini API key | Sidebar (per user) | none | Required. Each user brings their own. |
| `GEMINI_MODEL` | env var or `.streamlit/secrets.toml` | `gemini-3.8-flash` | Model used for text and image analysis. Change it here when Google retires a model. The app sends no `temperature`/`top_p`/`top_k` (newer Gemini models reject them). |
| `GEMINI_FALLBACK_MODELS` | env var or `.streamlit/secrets.toml` | `gemini-3.5-flash-lite,gemini-3.6-flash` | Comma-separated models tried once each, in order, when the main model is still overloaded (503) after its retries. Text analysis only; quota, 429 and key errors never fall back. Set it to empty, `off` or `0` to disable. Use stable text model ids from the [official models page](https://ai.google.dev/gemini-api/docs/models). The summary notes which model translated the article. |

## Hosting

There is **no working public URL** right now. Run the app locally (above).

The old Streamlit Community Cloud address, `https://pokemonvgctranslation.streamlit.app/`, redirects to a Streamlit sign-in page, so it is not a working public deployment (most likely the app is private or no longer exists).

To deploy your own copy to Streamlit Community Cloud, point a new app at this repo with `app.py` as the entry file. Cloud installs `requirements.txt`. Community Cloud ignores `runtime.txt` and defaults to Python 3.12, so choose Python 3.11 in **Advanced settings** when you deploy. You can only change the Python version later by deleting and redeploying the app. `runtime.txt` is kept for other hosts. No secrets are needed. Optionally set `GEMINI_MODEL` in the app's secrets.

## How it works

`app.py` (routing, analysis flow, result cache) → `src/core/scraper.py` (fetch and extract the article; note.com is read through its public JSON API) → `src/core/analyzer.py` + `src/core/prompts.py` (Gemini call returning JSON) → `src/core/pokemon_validator.py` (fixes known name mistranslations) → `src/ui/` (rendering, Showdown export).

- **Caching:** successful results are cached in memory per (model, URL or text), so analysing the same article again costs no Gemini call. The cache holds 100 entries and is lost when the app restarts.
- **URL safety:** only `http(s)` URLs that resolve to public IPs are fetched (SSRF guard: `safe_request` in `src/utils/safe_fetch.py`, address rules in `src/utils/utils.py`). The host is resolved once and the connection is pinned to that validated IP, so a DNS-rebinding answer cannot swap in an internal address. Redirects are followed by hand and every hop is re-checked; https to http is refused. `198.18.0.0/15` is allowed because VPN / Clash fake-IP DNS answers from it. This also covers the note.com API and images found on the page.
- **Paywalled note.com articles:** only the free part is available. The app analyses whatever text is public.

## Tests and lint

```bash
.venv/Scripts/python -m pytest -q
.venv/Scripts/ruff check .
```

Tests are offline (200+ cases). Suites: site scrapers (real Japanese articles saved under `tests/fixtures/sites`), safe fetch / SSRF guard, spread parser, name lookup, Gemini error handling, overload retry and fallback models, Showdown paste export and Champions Stat Points, the UI pages, the CI workflow, and the two scripts below.

**Local gate** before merging to `dev`: `powershell -NoProfile -ExecutionPolicy Bypass -File scripts/check.ps1` (see [AGENTS.md](AGENTS.md#local-gate)). GitHub Actions (`.github/workflows/ci.yml`) runs ruff and pytest only when started by hand.

Live checks (they use the network, so they are not part of pytest):

```bash
python scripts/smoke_scrape.py                 # scrape the 5 reference articles, PASS/FAIL per URL, no API key
python scripts/live_e2e.py --dry-scrape        # same articles, scrape + preview only
GEMINI_API_KEY=... python scripts/live_e2e.py --budget 5 --out report.json   # at most 5 Gemini requests, fallbacks included
```

`live_e2e.py` scores each result against `tests/fixtures/golden/*.json`. It sends one Gemini request per article (the main model is never retried during the run). If that request is overloaded, it tries each fallback model once, so an article can cost up to 3 requests. `--budget` caps every request actually sent, fallbacks included. The report lists each article's attempts and the model that answered. The run stops at the first quota or rate-limit (429) error, which never falls back, or when an article is still overloaded after every fallback. The key is scrubbed from all logs, stdout/stderr and the report.

## Docs

- `AGENTS.md`: the local gate and how changes reach `dev` and production.
- `docs/ARCHITECTURE.md`: layout, analysis flow, cache, security.
- `docs/CLAUDE.md`: notes for coding agents.
- `docs/REVIEW-2026-10-10.md`: dated review, kept as a record.
- `docs/historical/COMPLIANCE_CHECKLIST.md`: archived checklist for the v2.0 FastAPI backend (domain allowlist, robots.txt checks, PII redaction, rate limiting, age gate). That backend was removed in commit `e0edf6d`; none of those controls exist today except the SSRF guard.

## License

This repo has no LICENSE file yet. A license has not been chosen, so no reuse rights are granted by default.
