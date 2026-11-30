# Compliance checklist (archived)

The old compliance checklist has moved to
[`docs/historical/COMPLIANCE_CHECKLIST.md`](docs/historical/COMPLIANCE_CHECKLIST.md).

It described the v2.0 FastAPI backend (domain allowlist, robots.txt checks, PII redaction,
Redis rate limiting, age gate, server-held Gemini key). That backend was deleted in commit
`e0edf6d`. **None of those controls exist in the current Streamlit bring-your-own-key app,
except the SSRF guard on URL fetches** (`src/utils/utils.py`).

For the current design see [`README.md`](README.md) and
[`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md).
