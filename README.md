# TrioPlan: AI Event Planner (The Agent Trio)

[![CI](https://github.com/vipulnanaware8/trioplan/actions/workflows/ci.yml/badge.svg)](https://github.com/vipulnanaware8/trioplan/actions/workflows/ci.yml)
![Coverage 99%](https://img.shields.io/badge/coverage-99%25-brightgreen)
![Lighthouse 100](https://img.shields.io/badge/Lighthouse-100%20%C2%B7%20100%20%C2%B7%20100%20%C2%B7%20100-brightgreen)
![axe-core 0 violations](https://img.shields.io/badge/axe--core-0%20violations-brightgreen)

Enter an **event type, date, budget and number of guests**. Three AI agents work as a team to produce a **schedule**, a **budget split** and a **checklist**, and the plan is checked for mistakes before you see it.

| Agent | Role | Code |
|---|---|---|
| **Mastermind** | Breaks the task into steps and assigns them | [app/agents/mastermind.py](app/agents/mastermind.py) |
| **Workhorse** | Completes each step | [app/agents/workhorse.py](app/agents/workhorse.py) |
| **Devil's Advocate** | Checks for mistakes and risks, and sends work back to be fixed | [app/agents/devils_advocate.py](app/agents/devils_advocate.py) |

Built with **Google Antigravity** and the **Gemini API** for PromptWars x Syntax Squad (Hack2skill). Requirements: [docs/SRS.md](docs/SRS.md). Architecture: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

![TrioPlan: Devil's Advocate finds a budget error in round 1, sends the budget back to Workhorse, and approves the fixed plan in round 2](docs/screenshot.png)

## The problem

Organising a college fest, workshop or birthday party means deciding the schedule, splitting a limited budget and tracking many small tasks. Mistakes such as overspending, clashing timings or forgotten items show up too late. A single AI can draft a plan quickly, but it does not catch its own mistakes.

## How TrioPlan solves it

```mermaid
flowchart TD
    A[Event details] --> M[Mastermind: break into steps, assign]
    M --> W[Workhorse: build schedule, budget, checklist<br/>independent parts in parallel]
    W --> D1[Devil's Advocate: 14 code checks]
    D1 --> D2[Devil's Advocate: AI risk review]
    D2 --> V{Critical or major issues?}
    V -- yes, rounds left --> R[Send ONLY the failing parts back with the issues] --> W
    V -- yes, no rounds left --> F[Safe automatic fixes + visible warnings]
    V -- no --> OK[Approved plan]
    F --> OK
```

- **The send-back is real and provable.** Devil's Advocate runs deterministic code checks (budget adds up exactly, at least 5% contingency, no category over 60%, realistic food cost per guest, no overlapping or out-of-hours slots, breaks in long events, a task for every budget category, due dates in range, essentials such as permission letters and first aid). Because these are code, the loop is tested: [tests/integration/test_orchestrator.py](tests/integration/test_orchestrator.py) shows a ₹1,000 budget error caught in round 1, sent back, and fixed in round 2.
- **The AI review adds judgment** the code cannot: monsoon season for outdoor events, exam periods, crowd safety, missing power backup.
- **Bounded and reliable:** at most 2 send-back rounds, a 45-second deadline, and an offline planner that takes over if Gemini fails or is slow. A request always ends with a valid plan.
- **Transparent:** a live timeline shows each agent's work, and the plan includes every review round, every issue found and every fix.
- **Ready to use:** interactive checklist with progress saved in the browser, print/PDF, Markdown and calendar (`.ics`) export.

## Code quality

- Layered design with one responsibility per module ([docs/ARCHITECTURE.md](docs/ARCHITECTURE.md)): `api/` (HTTP only), `orchestrator.py` (the loop), `agents/` (prompts and model calls), `validators/` (pure functions), `models/` (Pydantic schemas), `core/` (security, rate limit, time).
- Agents depend on a small `LLMClient` protocol, so production uses Gemini and tests use a scripted fake with no code changes.
- Domain rules live in one place ([app/domain.py](app/domain.py)) and are shared by the checker, the repairer and the offline planner, so they cannot disagree.
- Full type hints with `mypy --strict`, `ruff` lint (including security rules) and formatting, docstrings on public functions.

## Security

See [SECURITY.md](SECURITY.md). In short:

- The Gemini API key exists only on the server, read from the environment and masked in logs; it is never sent to the browser or committed.
- Every input is validated (enums, ranges, lengths, unknown fields rejected, control characters stripped). Bodies over 8 KB are refused, only JSON is accepted, and each client is rate-limited.
- **Prompt-injection resistant:** user text is passed as JSON data or inside `<user_notes>` tags that cannot be closed early, the system prompts forbid following it, model output must match a strict schema, and the code checks catch a plan that was manipulated anyway (tested).
- **XSS-safe rendering:** the frontend never uses `innerHTML`; a strict Content Security Policy blocks inline scripts.
- Security headers (CSP, HSTS, nosniff, frame deny, no-referrer), no caching of API responses, generic error messages, API docs disabled in production, container runs as non-root.
- Pinned dependencies, scanned for known vulnerabilities by `pip-audit` on every push.
- **Privacy:** no database, accounts or cookies. Checklist progress stays in your browser.
- **Responsible AI:** Gemini safety settings are on, the plan says it is AI-generated and must be verified, and remaining warnings are always shown.

## Efficiency

- 4 runtime dependencies; no frontend framework (the whole page is under 40 KB).
- Workhorse builds independent deliverables in parallel; revisions resend only the failing section.
- The AI reviewer is told what the code already found, so it does not repeat it.
- Identical requests are served from a short-lived in-memory cache; responses stream so the first feedback is immediate; gzip for static files.
- Gemini Flash with structured JSON output: no wasted retries from malformed text.

## Testing

```bash
pytest --cov                      # 198 unit and integration tests
playwright install chromium
pytest -m e2e                     # 10 browser tests
```

198 unit and integration tests with 99%+ line coverage (CI fails under 90%), plus 10 browser tests. All run on every push ([.github/workflows/ci.yml](.github/workflows/ci.yml)):

- **Core functions:** every validator, the repairer, the offline planner for all 7 event types, the cache, prompts and the Gemini client (timeouts, retries, bad output).
- **Invalid and unexpected input:** past dates, out-of-range budgets and guests, strings or decimals for numbers, unknown fields, unknown event types, oversized and chunked bodies, non-JSON requests, malformed JSON, prompt injection.
- **Key workflows:** happy path, send-back and fix, always-wrong model (bounded rounds and auto-repair), only-failing-section revision, model outage, slow model hitting the deadline, streaming event order, rate limiting, error hygiene.
- **In a real browser** ([tests/e2e/test_ui.py](tests/e2e/test_ui.py), Playwright): keyboard-only planning, axe-core scans of the form, error and results states in light and dark themes, no horizontal scroll at 320, 768 and 1440 px, focused error summary, checklist ticks surviving a reload, the send-back visible in the timeline, and Markdown and `.ics` downloads.
- **Deployed reliability:** `scripts/smoke_test.sh <url>` checks the live health check, home page, security headers, a real plan and a rejected bad request.

## Accessibility

- Semantic landmarks, one `h1`, logical headings, skip link, real tables with captions and header cells.
- Every field has a visible label; errors appear next to the field and in a summary that receives focus, linked with `aria-describedby` and `aria-invalid`.
- The agent timeline is an `aria-live` log; when the plan is ready, focus moves to its heading.
- Fully keyboard operable with a visible focus ring; touch targets at least 44 px.
- Colour contrast at least 4.5:1 in light and dark themes; severity is shown with text, not only colour.
- Responsive from 320 px; respects `prefers-reduced-motion` and `prefers-color-scheme`; print stylesheet.
- Verified automatically: **0 axe-core violations** in every UI state, light and dark (browser tests in CI).

| Lighthouse 12.8 (production mode) | Performance | Accessibility | Best Practices | SEO |
|---|---|---|---|---|
| Mobile | 100 | 100 | 100 | 100 |
| Desktop | 100 | 100 | 100 | 100 |

## Run locally

Requires Python 3.13.

```bash
python -m venv .venv
.venv/Scripts/activate            # Windows; use `source .venv/bin/activate` on macOS/Linux
pip install -r requirements-dev.txt
cp .env.example .env              # add GEMINI_API_KEY (optional: without it, the offline planner is used)
uvicorn app.main:app --reload
```

Open http://127.0.0.1:8000.

## Deploy

**Google Cloud Run** (served through Firebase Hosting, see [firebase.json](firebase.json)):

```bash
gcloud run deploy trioplan --source . --region asia-south1 --allow-unauthenticated   --max-instances 5 --memory 512Mi   --set-env-vars "ENV=production,TRUSTED_PROXY_HOPS=1"   --set-secrets "GEMINI_API_KEY=gemini-api-key:latest"
firebase deploy --only hosting
```

**Render** (free tier, no billing account): [![Deploy to Render](https://render.com/images/deploy-to-render-button.svg)](https://render.com/deploy?repo=https://github.com/vipulnanaware8/trioplan). Uses [render.yaml](render.yaml); paste `GEMINI_API_KEY` when asked.

Then verify the live service: `./scripts/smoke_test.sh https://<your-service-url>`.

## API

| Method | Path | Purpose |
|---|---|---|
| GET | `/api/health` | Liveness check |
| POST | `/api/plan` | Returns the checked plan as JSON |
| POST | `/api/plan/stream` | Same, streamed as Server-Sent Events |

## Limitations and next steps

- Plans cover one day (up to 16 hours, ending by midnight); preparation is covered by the checklist.
- Prices are estimates, not live vendor quotes.
- Next: multi-day events, vendor shortlists by city, sharing a plan with co-organisers.
