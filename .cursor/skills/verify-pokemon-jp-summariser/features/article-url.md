# Enter an article URL

A user can paste a link or pick a sample, is told when the link is incomplete, and gets a plain warning when a page cannot be read.

## Sub-features

- `url-blank` asks for a link when the box is empty.
- `url-sample` fills in a sample link and does nothing else.
- `url-format` calls out a link without `https://`.
- `url-refused` refuses an address inside the private network.
- `url-fetch` reads a public page and shows its team preview. Not driven: it needs the internet.

## How to get to it (user POV)

- On Analysis Home, use the `Article URL` box and `Fetch & preview`.
- Choose `Try a sample article`, then a title.

## Driving it with verify.py

Run `verify.py drive article-url --run <ID>`. It does this:

- **Blank.** Press `Fetch & preview`. The page says `Paste an article URL first.`
- **Sample.** Choose `Try a sample article`, then the yakkun one. The box holds `https://yakkun.com/bbs/party/n8774` and no preview appears.
- **Incomplete link.** Enter `note.com/example`. The page says `Enter the full link, starting with https://`.
- **Private address.** Enter `http://127.0.0.1/private` and press `Fetch & preview`. A warning says no article text came through, and there is no preview.

## Gotchas

- Pressing `Fetch & preview` with a public link makes the server fetch it: the browser's network block does not cover the server. `python scripts/smoke_scrape.py` is the check for live sites.
- The sidebar has a second `Article URL` box, in Report Issue. Look inside `stMain`.
- The warning for a refused address is the same as for an unreadable page. `tests/test_safe_fetch.py` proves the refusal itself.
- Seen 16 December 2026: in the Dark theme the `Try a sample article` button is near-white on white until the pointer is on it.
