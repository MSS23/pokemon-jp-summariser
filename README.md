# VGC Team Analyzer (Japanese article summariser)

Paste a Japanese Pokémon VGC team report (note.com, Hatena Blog, liberty-note.com, or any public blog) and get it back in English:

- the team as a **Showdown-importable paste** (item, ability, Tera type, nature, EVs, moves), with a copy button
- works for both **Pokémon Champions** (Stat Points 32/66, Mega Evolution, no Tera) and **Scarlet/Violet** (EVs 252/508, Tera). Gemini sets a `game` field and the cards, bars and paste follow it
- EV / Stat Point spreads, plus the author's reasoning for them ("survives X", "outspeeds Y") translated with full stat names
- team strategy, strengths/weaknesses, synergies and a full English translation of the article
- downloadable translation and paste `.txt` files

It is a single Streamlit app. Analysis is done by Google Gemini using **the user's own API key**, which they paste into the sidebar. The key is kept in their Streamlit session only and never stored on the server.

## Run locally

```bash
python -m venv .venv
.venv/Scripts/python -m pip install -r requirements-dev.txt   # Windows; use .venv/bin/python on macOS/Linux
.venv/Scripts/python -m streamlit run app.py
```

Open http://localhost:8501, paste a Gemini API key from [Google AI Studio](https://aistudio.google.com/app/apikey) into the sidebar, then paste an article URL or its text.

## Configuration

| Setting | Where | Default | Purpose |
|---|---|---|---|
| Gemini API key | Sidebar (per user) | none | Required. Each user brings their own. |
| `GEMINI_MODEL` | env var or `.streamlit/secrets.toml` | `gemini-3.8-flash` | Model used for text and image analysis. Change it here when Google retires a model. The app sends no `temperature`/`top_p`/`top_k` (newer Gemini models reject them). |

## Hosting

There is **no working public URL** right now. Run the app locally (above).

The old Streamlit Community Cloud address, `https://pokemonvgctranslation.streamlit.app/`, is not a working public deployment: it does not serve the app.

To deploy your own copy to Streamlit Community Cloud, point a new app at this repo with `app.py` as the entry file. Cloud installs `requirements.txt` and uses Python 3.11 (`runtime.txt`). No secrets are needed. Optionally set `GEMINI_MODEL` in the app's secrets.

## How it works

`app.py` (routing, analysis flow, result cache) → `src/core/scraper.py` (fetch and extract the article; note.com is read through its public JSON API) → `src/core/analyzer.py` + `src/core/prompts.py` (Gemini call returning JSON) → `src/core/pokemon_validator.py` (fixes known name mistranslations) → `src/ui/` (rendering, Showdown export).

- **Caching:** successful results are cached in memory per (model, URL or text), so analysing the same article again costs no Gemini call. The cache holds 100 entries and is lost when the app restarts.
- **URL safety:** only `http(s)` URLs that resolve to public IPs are fetched, and redirects into private or internal addresses are refused (SSRF guard in `src/utils/utils.py`). This also covers images found on the page.
- **Paywalled note.com articles:** only the free part is available. The app analyses whatever text is public.

## Tests and lint

```bash
.venv/Scripts/python -m pytest -q
.venv/Scripts/ruff check .
```

Tests are offline. They cover the SSRF guard, the Showdown paste export, API-error handling, model config, the name-correction rules, and Champions Stat Point handling (validation and the image fallback). GitHub Actions (`.github/workflows/ci.yml`) runs ruff and pytest on every pull request and on pushes to `main`.

## Docs

- `docs/ARCHITECTURE.md`: layout, analysis flow, cache, security.
- `docs/CLAUDE.md`: notes for coding agents.
- `docs/REVIEW-2026-10-10.md`: dated review, kept as a record.
- `docs/historical/COMPLIANCE_CHECKLIST.md`: archived checklist for the v2.0 FastAPI backend (domain allowlist, robots.txt checks, PII redaction, rate limiting, age gate). That backend was removed in commit `e0edf6d`; none of those controls exist today except the SSRF guard.

## License

This repo has no LICENSE file yet. A license has not been chosen, so no reuse rights are granted by default.
