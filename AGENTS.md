# AGENTS.md

Code layout, commands and conventions are in [docs/CLAUDE.md](docs/CLAUDE.md).

Product, design and threat model: [docs/PRODUCT.md](docs/PRODUCT.md), [docs/DESIGN.md](docs/DESIGN.md), [docs/SECURITY.md](docs/SECURITY.md). Read them before deciding a trade-off.
Before calling a change done, use the `verify` skill (`.claude/skills/verify/SKILL.md`).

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

`.githooks/pre-push` runs this gate before every push, so a red gate stops the push. Never skip it. Turn it on once per
clone: `git config --local core.hooksPath .githooks`. (`pre-commit install` refuses to run while that is set. Use
`pre-commit run` by hand.)

To prove a feature as a user would see it, with screenshots, follow `.cursor/skills/verify-pokemon-jp-summariser/SKILL.md`.

1. Run the gate until it prints `GATE GREEN`.
2. Have a different model review the diff.
3. Squash to one commit, then merge and push to `dev`.

GitHub Actions is manual only. Vercel and Render never build from Git. Production changes only on Manraj's
explicit yes: `vercel pull --yes --environment=production`, `vercel build --prod`, then
`vercel deploy --prebuilt --prod` (or a manual Render deploy for Render services), then check the live URL.
This repo has no Vercel or Render config and no working public deployment today (see "Hosting" in the README).

## Safety guard

`.claude/settings.json` runs `scripts/hooks/safety-guard.mjs` before Claude Code uses Bash, PowerShell, Read, Edit,
Write, MultiEdit or NotebookEdit. It blocks force pushes, skipped git hooks, hard resets, secret files (`.env.example`
and similar stay readable), recursive deletes and file writes outside the repo, pipe-to-shell and system commands. Writes to the temp
folder and `~/.t3/grokbot-briefs` are allowed. When it blocks a call, follow the reason it prints. Do not work around it.
A cd can fail, so write `cd src && rm -rf ../build`, not `cd src; rm -rf ../build`.
It reads command text and is not a sandbox. Tests: `tests/test_safety_guard.py`.

`.codex/config.toml` keeps Codex in the `workspace-write` sandbox. Codex reads it only when this project is trusted in
`~/.codex/config.toml`.
