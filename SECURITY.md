# Security

## Controls

| Threat | Control | Code |
|---|---|---|
| API key leak | Key read only from the server environment (Secret Manager on Cloud Run), stored as `SecretStr` so it is masked in logs; `.env` is git-ignored; the browser never calls Gemini | `app/config.py`, `app/agents/llm.py` |
| Malicious or oversized input | Pydantic models with enums, ranges, length limits and `extra="forbid"`; control characters stripped; 8 KB body limit (also for chunked bodies); JSON-only | `app/models/request.py`, `app/core/security.py`, `app/api/dependencies.py` |
| Prompt injection | User text is JSON-encoded or wrapped in `<user_notes>` with angle brackets neutralised; system prompts forbid following it; output must match a strict schema; deterministic checks catch manipulated plans | `app/agents/prompts.py`, `app/validators/` |
| Cross-site scripting | No `innerHTML` anywhere; strict Content Security Policy (`default-src 'self'`, no inline scripts) | `static/js/`, `app/core/security.py` |
| Abuse and cost | Per-client token-bucket rate limit (10 plans per minute) using the proxy-appended client address; overall 45 s deadline; Cloud Run max instances | `app/core/rate_limit.py`, `app/api/planning.py` |
| Clickjacking, sniffing, leaks | `X-Frame-Options: DENY`, `frame-ancestors 'none'`, `nosniff`, `Referrer-Policy: no-referrer`, HSTS, restrictive `Permissions-Policy`, `Cache-Control: no-store` on API responses | `app/core/security.py` |
| Information disclosure | Validation errors never echo input; unexpected errors return a generic message (details only in server logs); prompts and inputs are never logged; API docs disabled in production | `app/api/errors.py`, `app/main.py` |
| Privacy | No database, accounts or cookies; checklist progress stays in the user's browser | design |
| Container | Slim base image, non-root user, only `app/` and `static/` copied | `Dockerfile` |
| Unsafe AI output | Gemini safety settings block harmful content; plans state they are AI-generated and must be verified; unresolved issues are shown as warnings | `app/agents/llm.py`, `static/js/render.js` |

## Reporting a vulnerability

Please open a private security advisory on this repository rather than a public issue.
