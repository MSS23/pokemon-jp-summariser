# Product

How it works is in [`../README.md`](../README.md). This file says how to decide trade-offs.

## Who it is for

Pokémon VGC players who cannot read Japanese and want to use a Japanese team report ([`REVIEW-2026-10-10.md`](REVIEW-2026-10-10.md)).

## The job

Paste a report's URL or text. Get the team in English, with a Showdown-importable paste, the spreads and the author's reasons for them, the strategy and a full translation.

## Principles

1. **The article is the source of truth.** A spread that cannot be checked against the text is shown as "Unverified", never as verified (`src/core/spread_parser.py`, `src/ui/components.py`).
2. **Show nothing rather than guess.** The preview takes items and abilities only from labelled fields or set headers, and only when exactly one value is given (`src/core/team_preview.py`).
3. **The user's key and quota are theirs.** Each user brings a Gemini key. Repeat inputs are served from cache. Image calls are capped at 3. Quota and rate-limit errors are not retried (`app.py`, `src/core/analyzer.py`).
4. **Useful before a key.** "Fetch & preview" works without a key and without Gemini (`app.py`).
5. **Only Analyze replaces results.** Preview and sample buttons never start or overwrite an analysis (`app.py`, `src/ui/components.py`).
6. **Both games are first class.** Champions (Stat Points 32/66, Mega, no Tera) and Scarlet/Violet (EVs 252/508, Tera) each get correct labels and limits (`src/core/schema.py`).
7. **The output must paste into Showdown.** Placeholder values are left out of the paste (`src/utils/utils.py`).
8. **Failures say what to do next.** For example, a page that cannot be read points the user to "Article Text" (`app.py`).
9. **Stay one small app.** One Streamlit process, no backend service and no database ([`ARCHITECTURE.md`](ARCHITECTURE.md)).

## What it deliberately does not do

- Hold a server-side Gemini key or pay for users' calls.
- Offer accounts or saved history across sessions. History lives in the browser session.
- Get past paywalls. Only the free part of a note.com article is read.
- Keep the old FastAPI backend or its controls. Do not rebuild it from old docs ([`CLAUDE.md`](CLAUDE.md)).

## Not built yet

"Switch Translation" (screenshot upload) says "Coming Soon" and processes nothing. Settings has no options yet (`src/ui/pages.py`).
