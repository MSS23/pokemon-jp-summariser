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

CI (`.github/workflows/ci.yml`) runs `ruff check .` and `pytest -q` on pull requests and
pushes to `main`. Lint is ruff only (config in `pyproject.toml`); there is no black or flake8.
`.pre-commit-config.yaml` is optional local tooling and is not run in CI.

## Configuration

- **API key:** none in config. Users paste a Gemini key in the sidebar; it stays in their
  Streamlit session. Do not add `GOOGLE_API_KEY` as a required setting or read keys from env.
- **`GEMINI_MODEL`** (optional): env var or `.streamlit/secrets.toml`. Default
  `gemini-3.8-flash` (`Config.DEFAULT_GEMINI_MODEL`, read via `Config.get_gemini_model()`).
  Do not send `temperature` / `top_p` / `top_k`; newer Gemini models reject them.

## Layout

```
app.py              Routing, process_analysis(), in-memory result cache (_result_cache)
src/core/
  scraper.py        ArticleScraper (note.com JSON API, Hatena, liberty-note, HTML fallback)
  analyzer.py       GeminiVGCAnalyzer (preprocess, Gemini call, image merge, validation)
  prompts.py        Analysis prompt; wrap_article() fences untrusted article text
  schema.py         Pydantic TeamAnalysis response_schema; SPREAD_LIMITS; to_result_dict()
  pokemon_validator.py  Name/form corrections, spread validation (EV or SP)
src/ui/             components.py, sidebar.py, pages.py, css.py
src/utils/          config.py, utils.py (SSRF guard, sprites, paste), image_analyzer.py, errors.py
src/data/translations.py  Japanese to English tables
tests/              Offline pytest suite (pythonpath = src)
```

Imports inside `src/` are top-level (`from core.analyzer import ...`, `from utils.config import ...`)
because pytest and the app put `src/` on the path.

## Facts that are easy to get wrong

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
- Every outbound fetch (article, redirects, images) goes through the SSRF guard in
  `src/utils/utils.py`. Keep it that way for any new fetch.
- Rendered strings must go through `ui.components.esc()` (HTML escaping).

## Not in this repo any more

`streamlit-app/`, `shared/`, `react-app/`, `database/`, `cache_manager.py`, `vgc_analyzer.py`,
a flat `config.py`, and the FastAPI backend (`app/backend/*`, deleted in `e0edf6d`). Do not
recreate them from old docs. `docs/historical/` holds archived material only.

## Docs to keep in sync

`README.md`, `docs/ARCHITECTURE.md`, this file, and `.env.example` when you change setup,
config, layout or behaviour.
