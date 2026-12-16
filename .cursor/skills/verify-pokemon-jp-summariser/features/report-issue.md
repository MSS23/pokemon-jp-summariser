# Report an issue

A user can report a bad analysis with a link and a description of at least 20 characters. The app appends it to files on the server.

## Sub-features

- `report-short` keeps `Submit Feedback` disabled until the form is valid.
- `report-submit` saves the report.
- `report-clear` empties the form. Not driven.

## How to get to it (user POV)

- Open `Report Issue` in the sidebar, on any page.

## Driving it with verify.py

Run `verify.py drive report-issue --run <ID>`. It does this:

- **Too short.** Enter `https://example.com/verify` and `too short`. The form counts `9/20 characters` and `Submit Feedback` is disabled.
- **Submit.** Enter a longer description that names the run and press `Submit Feedback`.
- **Proof.** A new entry with that link and description is in `feedback_data.json`. A copy is kept with the evidence.

## Gotchas

- The files are written to the server's working directory. `launch` makes that a scratch folder, so never drive this on a server started by hand in the repo root.
- Seen 16 December 2026: after a successful submit no confirmation stays on screen and the form keeps its text, because the app reruns at once. The saved file is the only proof.
- Seen 16 December 2026: in the Dark theme the description box and the open `Report Issue` header are near-white on white.
