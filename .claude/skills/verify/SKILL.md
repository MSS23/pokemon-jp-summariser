---
name: verify
description: Prove a change to the VGC Team Analyzer works, by running the local gate and driving the real Streamlit app in Chromium with screenshots. Use after changing app.py, src/ or the gate scripts, before saying a task is done, and before any push.
---

# Verify

Read and follow `.cursor/skills/verify-pokemon-jp-summariser/SKILL.md`. It has the full recipes. Claude Code does not load it by itself.

## Gate (every change, before push)

```
powershell -NoProfile -ExecutionPolicy Bypass -File scripts/check.ps1
```

Done means it prints `GATE GREEN`. It needs no API key. `.githooks/pre-push` runs it too. Never skip it.

## Drive the app (any change a user can see)

```
python .cursor/skills/verify-pokemon-jp-summariser/verify.py launch --run <ID>
python .cursor/skills/verify-pokemon-jp-summariser/verify.py drive <feature> --run <ID>
python .cursor/skills/verify-pokemon-jp-summariser/verify.py cleanup --run <ID>
```

Features: `pasted-text`, `article-url`, `onboarding`, `navigation`, `report-issue`. Drive each one you touched, open the screenshots, and always run `cleanup`.

## Not covered

Analysis results, exports and history need a real Gemini call. The offline tests (`python -m pytest -q`) cover the parts listed in `.cursor/skills/verify-pokemon-jp-summariser/features/README.md`. `scripts/live_e2e.py` spends the owner's quota, so run it only when asked. Say what you did not drive.
