---
name: verify-pokemon-jp-summariser
description: Drive the real VGC Team Analyzer (the Streamlit web app in this repo) in Chromium as a user would and keep screenshots, ARIA snapshots and written files as proof. Use after changing the home page, team preview, article input, key onboarding, sidebar, theme or feedback form, or when asked to show that a feature of this app works.
---

# Verify pokemon-jp-summariser

The surface is one Streamlit web app (`app.py`). Run everything from the repo root, in PowerShell or Bash, with the
Python that has the app's dependencies (`.venv\Scripts\python` if there is a `.venv`):

```text
python .cursor/skills/verify-pokemon-jp-summariser/verify.py <command> --run <ID>
```

`<ID>` names one verification run (letters, digits and `-`). It is also the evidence folder, so pick a new one each time.

Needs `requirements-dev.txt` and Playwright: `pip install playwright`, then `python -m playwright install chromium`.
No Gemini key is needed or used. Not covered: a real Gemini analysis (`scripts/live_e2e.py`, needs a key and the
network) and scraping live sites (`scripts/smoke_scrape.py`, needs the network). Both are run by hand.

## Launch

`verify.py launch --run <ID>`

Starts the app in the background through the gate's own `start_server` (`scripts/gate_smoke.py`), on a free 127.0.0.1
port, under the path `/verify-<ID>`, with Gemini keys removed from its environment. Its working directory is a scratch
folder, so feedback the app writes never lands in the checkout. There is no database and nothing to seed.

It is ready when it prints `READY http://127.0.0.1:<port>/verify-<ID> (pid <n>)`. It gives up after 60 s.
Runs with different IDs can be up at the same time.

## Doctor

`verify.py doctor --run <ID>`

Read-only. `DOCTOR OK` means that this run's own server answers (the path holds the run ID, so another server on the
port gives 404), `app.py` and `src/` have not changed since launch, and the server log has no traceback. Run it first
when anything looks off. `drive` runs it before and after by itself.

## Drive

`verify.py drive <feature> --run <ID>`

| Feature | Recipe |
| --- | --- |
| `pasted-text` | [features/pasted-text.md](features/pasted-text.md) |
| `article-url` | [features/article-url.md](features/article-url.md) |
| `onboarding` | [features/onboarding.md](features/onboarding.md) |
| `navigation` | [features/navigation.md](features/navigation.md) |
| `report-issue` | [features/report-issue.md](features/report-issue.md) |

Each drive opens a new browser tab, which is a new Streamlit session, so features do not affect each other. In the
browser only 127.0.0.1 resolves. It ends with `DRIVE OK`, or exits non-zero and leaves `FAILED.png`.

To drive something else, add a function to `verify.py` and its name to `FEATURES`. Use labels and roles inside
`stMain` or `stSidebar` (both have an `Article URL` box), leave a text box with `Tab` so Streamlit receives the
value (`fill` does it), and wait for a result with `expect`, never with a sleep.

## Evidence

Everything goes to `gate-artifacts/verify/<ID>/<feature>/` (git-ignored, and the gate leaves it alone): for each step
`NN-name.png` and `NN-name.aria.txt`, plus `transcript.txt` with what was seen. `server.log` is one level up.

A proof:

- uses the clicks and typing a user would, never `session_state` or a Python call into the app;
- shows the action and the state after it, not only the last screen;
- checks the side effect too, for example the feedback file that was written;
- has screenshots you opened. A text match does not show that the text can be read.

Never press Analyze with a key set: that calls Gemini.

## Cleanup

`verify.py cleanup --run <ID>`

Stops the server this run started (by its PID, and only while its own URL still answers), deletes the scratch
working directory and lists the evidence, which stays. Run it after failed attempts too. After a failed `launch` there
is no server left to stop.

## Maintenance

When a screen, label or entry point changes, update its file in `features/` and its function in `verify.py` in the
same change. Run `/maintain-verification-skill` to check the whole map against the app. If that skill is not installed,
drive all five features and compare each file with what you see.
