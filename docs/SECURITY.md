# Security: threat model

A local or single-process Streamlit app with no accounts and no database. There is no working public deployment (`../README.md`). Judge risks as if someone may host it publicly.

## What is protected

1. The user's Gemini API key and quota.
2. The host's network: the server fetches URLs that users type.
3. Other users of the same process: sessions and the shared result cache.
4. The page a user sees, and the paste or share text they copy elsewhere.
5. The owner's PC, where agents and the gate run.

## Trust boundaries (treat all as untrusted)

- The URL and pasted text from the user.
- Fetched pages, redirects, the note.com API and image links.
- Gemini's reply. It is shaped by the untrusted article.
- Feedback form fields.

## Realistic attackers

- An article author who plants instructions or markup to skew the output or inject into the page.
- A link that points the server at internal addresses, directly, by redirect or by DNS rebinding.
- On a public host: a stranger using the app to probe the network or fill the disk.
- A coding agent that runs a destructive command or reads secrets by mistake.

## Controls that exist

- SSRF guard: public `http(s)` addresses only, IP pinned per hop, redirects re-checked (`src/utils/safe_fetch.py`, `src/utils/utils.py`). Tests: `tests/test_safe_fetch.py`. Every fetch of a user or scraped URL must use `safe_request`.
- Article text is fenced as data (`wrap_article` in `src/core/prompts.py`). Gemini output follows a schema (`src/core/schema.py`).
- HTML escaping with `esc()` (`src/ui/components.py`) is the rule for values placed in HTML. Discord share text escapes markdown and mentions.
- Keys: typed by the user into a password box and kept in session state. The app's UI never calls Gemini without one. `scripts/live_e2e.py` reads the environment and scrubs the key from output.
- Image calls capped at 3 and article text at 50,000 characters.
- XSRF protection and CORS are on in `.streamlit/config.toml`.
- `.gitignore` excludes env files, secrets and feedback files. `.pre-commit-config.yaml` has an optional secret scan.
- Agent guard hook and Codex sandbox (`scripts/hooks/safety-guard.mjs`, `.codex/config.toml`). The hook is not a sandbox.

## Accepted risks

- The result cache is shared by all sessions in a process. A user with the same model and input gets the cached result. It holds public article analyses, not keys.
- `198.18.0.0/15` is allowed so VPN fake-IP DNS works ([`ARCHITECTURE.md`](ARCHITECTURE.md)).
- No rate limiting, domain allowlist, robots.txt check or PII redaction.
- A manipulated article can still produce a wrong summary. Spread badges catch part of that.

## Not worth defending against

- A user attacking their own local instance, or reading their own session.
- Abuse of the user's own key by that user.
- Login, roles or audit logs. There are no accounts.
- Encrypting the result cache.

Do not loosen the SSRF guard, escaping or key handling to make a test or a site work.
