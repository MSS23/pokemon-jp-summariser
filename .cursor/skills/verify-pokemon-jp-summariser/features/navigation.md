# Move between pages and themes

The sidebar switches between four pages and between a dark and a light look.

## Sub-features

- `nav-pages` opens Switch Translation, Settings and Help. Analysis Home is the first page.
- `nav-theme` switches from Dark to Light.
- `nav-phone` does the same at phone width. The gate's smoke covers the pages at 390 px.

## How to get to it (user POV)

- Use `Navigate to:` in the sidebar. On a phone, open the sidebar first.
- Use `Appearance` in the sidebar.

## Driving it with verify.py

Run `verify.py drive navigation --run <ID>`. It does this:

- **Pages.** For each page, reload, pick it under `Navigate to:` and wait for text that only it shows: `Upload Team Screenshot`, `Settings`, `Help & Guide`.
- **Theme.** On Help, choose `Light`. The app's background colour changes; both values are in the transcript.
- **Proof.** Four screenshots, one per page and one in the light theme.

## Gotchas

- Page names and their texts come from `SCREENS` in `scripts/gate_smoke.py`. Update them there.
- Switch Translation is marked "Coming Soon" and only shows the uploaded picture. That is the expected state.
- The theme lasts for the session, so a reload returns to Dark.
