# Add a Gemini key

A first-time user is asked for their own Gemini key. Saving one enables Analyze for this browser session only.

## Sub-features

- `key-blank` refuses an empty value.
- `key-save` hides the card and enables `Analyze`.
- `key-forget` starts again after a reload.
- `key-sidebar` sets or clears the key in the sidebar. Not driven.

## How to get to it (user POV)

- On Analysis Home without a key, use the `Gemini API key` box and `Save key`.
- In the sidebar, use `Google Gemini API Key` with `Set API Key` or `Clear API Key`.

## Driving it with verify.py

Run `verify.py drive onboarding --run <ID>`. It does this:

- **Blank.** Press `Save key`. An error asks for the key, and `Analyze` stays disabled.
- **Save.** Enter the dummy text `not-a-real-value` and press `Save key`. The card goes, `Analyze` is enabled and the sidebar says `API Key configured`.
- **Forget.** Reload the page. The card is back and `Analyze` is disabled.

## Gotchas

- The app does not check a key when it is saved, so the dummy value is accepted. Never use a real one here.
- Do not press `Analyze` afterwards: it would call Gemini with the dummy value.
