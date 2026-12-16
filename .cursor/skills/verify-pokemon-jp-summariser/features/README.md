# VGC Team Analyzer verification map

The maintained source for verifying what users see. Read this first, then use the matching feature file as the recipe.
`verify.py` below means `python .cursor/skills/verify-pokemon-jp-summariser/verify.py`.

## Baseline preconditions

- `verify.py launch --run <ID>` printed `READY` and `verify.py doctor --run <ID>` prints `DOCTOR OK`.
- No Gemini key. Article text comes from the saved pages in `tests/fixtures/sites/`.
- Never drive an instance that this run did not start.

## Proof and skip reporting

- Keep the screenshot, the ARIA snapshot and the transcript line of every step, and open the screenshots.
- Name the feature and the entry point with every claim.
- An entry point marked "not driven" is unverified, even if another one to the same feature passed.

## Feature entry contract

Each file has an H1, one paragraph, then four H2 sections: `Sub-features`, `How to get to it (user POV)`,
`Driving it with verify.py`, `Gotchas`.

## Features

- [Preview a pasted article](./pasted-text.md): the team list read from pasted text, without AI.
- [Enter an article URL](./article-url.md): samples, link checks and refused addresses.
- [Add a Gemini key](./onboarding.md): blank, saved and forgotten.
- [Move between pages and themes](./navigation.md): the four sidebar pages and Light / Dark.
- [Report an issue](./report-issue.md): validation and the saved entry.

Not mapped: analysis results, Showdown paste, share text, downloads and history. They only appear after a real Gemini
call. Offline tests in `tests/test_ui_app.py`, `tests/test_share.py` and `tests/test_champions_paste_and_md.py` cover them.
