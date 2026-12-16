# AGENTS.md

Code layout, commands and conventions are in [docs/CLAUDE.md](docs/CLAUDE.md).

## Local gate

Checks run on this machine, not in the cloud. From the repo root:

```
powershell -NoProfile -ExecutionPolicy Bypass -File scripts/check.ps1
```

It stops at the first failure: ruff, pytest, compile and import check, then a browser smoke that opens
the four sidebar pages at 1280 and 390 px. Streamlit has no production build (hosts run `app.py` from source),
so the compile and import steps are the build equivalent. The smoke runs the same `streamlit run app.py` in
production-like mode (`server.headless true`, `server.runOnSave false`, `server.fileWatcherType none`), bound
to 127.0.0.1 only. Screenshots go to `gate-artifacts/screenshots/` (git-ignored).
It uses `.venv` if there is one, otherwise `python` on PATH. It needs `requirements-dev.txt`, plus Playwright
with its Chromium: `pip install playwright`, then `python -m playwright install chromium`.
No API key is needed, and the gate removes any Gemini key from its own environment.

The gate runs under this PC's heavy lock (`scripts/with-heavy-lock.mjs`). If another repo's check is running it prints
`[heavy-lock] waiting` and starts when that ends. Without fleet-ops or node it runs directly.

To prove a feature as a user would see it, with screenshots, follow `.cursor/skills/verify-pokemon-jp-summariser/SKILL.md`.

1. Run the gate until it prints `GATE GREEN`.
2. Have a different model review the diff.
3. Squash to one commit, then merge and push to `dev`.

GitHub Actions is manual only. Vercel and Render never build from Git. Production changes only on Manraj's
explicit yes: `vercel pull --yes --environment=production`, `vercel build --prod`, then
`vercel deploy --prebuilt --prod` (or a manual Render deploy for Render services), then check the live URL.
This repo has no Vercel or Render config and no working public deployment today (see "Hosting" in the README).
