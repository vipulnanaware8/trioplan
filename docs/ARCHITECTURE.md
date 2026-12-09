# TrioPlan architecture

How a plan request becomes a checked plan, and why the code is shaped the way it is. For the full requirements, see [SRS.md](SRS.md).

## Components

```mermaid
flowchart LR
    subgraph Browser["Browser (vanilla JS, no framework)"]
        UI["index.html + app.js<br/>form, live timeline, results"]
        LS[("localStorage<br/>checklist ticks only")]
    end

    subgraph Server["Container (FastAPI, non-root)"]
        MW["Middleware<br/>security headers, 8 KB body cap, gzip"]
        API["api/<br/>routes, rate limit, deadline, SSE"]
        ORC["orchestrator.py<br/>bounded review loop"]
        AG["agents/<br/>Mastermind, Workhorse, Devil's Advocate"]
        VAL["validators/<br/>14 pure checks + safe repair"]
        FB["fallback.py<br/>offline planner"]
        CACHE[("TTL cache")]
    end

    GEM["Gemini API<br/>structured JSON output"]

    UI -- "POST /api/plan/stream" --> MW --> API --> ORC
    ORC --> AG
    AG -- "LLMClient protocol" --> GEM
    AG --> VAL
    ORC --> FB
    ORC <--> CACHE
    UI <--> LS
```

## Layers

Each layer has one job and depends only on the layers below it.

| Layer | Code | Does | Never does |
|---|---|---|---|
| Presentation | `static/` | Form validation, streaming timeline, rendering with `textContent`, export | Hold secrets or call Gemini |
| HTTP | `app/api/`, `app/core/` | Routing, JSON-only and rate-limit guards, overall deadline, SSE framing, security headers | Contain planning logic |
| Orchestration | `app/orchestrator.py` | Runs the loop, emits progress events, picks fallbacks, uses the cache | Build prompts or know about HTTP |
| Agents | `app/agents/` | Build prompts, call the model, parse into schemas | Decide when to stop the loop |
| Rules | `app/validators/`, `app/domain.py` | Pure functions: plan in, issues out; conservative repairs | Do any I/O |
| Models | `app/models/` | Pydantic schemas for input, agent output and the response | Call anything |

The only seam that touches the network is the `LLMClient` protocol in [app/agents/llm.py](../app/agents/llm.py). Production passes a `GeminiClient`; tests pass a scripted `FakeLLM`. Everything else runs unchanged in both.

## One request, step by step

```mermaid
sequenceDiagram
    participant B as Browser
    participant A as API
    participant O as Orchestrator
    participant M as Mastermind
    participant W as Workhorse
    participant D as Devil's Advocate

    B->>A: POST /api/plan/stream (validated EventRequest)
    A->>O: run(request), 45 s deadline
    O->>M: break the event into steps
    M-->>O: TaskPlan (who does what, dependencies)
    par wave 1
        O->>W: schedule
    and
        O->>W: budget
    end
    O->>W: wave 2: checklist (sees the budget)
    loop at most 3 review rounds
        O->>D: review draft
        D-->>O: code checks + AI risk review
        alt blocking issues and rounds left
            O->>W: revise ONLY the failing sections, with their issues
        end
    end
    O->>O: safe auto-repair if still failing, attach warnings
    O-->>B: SSE events: agent_start, agent_output, review, revision, final
```

1. **Input** is validated by [app/models/request.py](../app/models/request.py) before any agent runs: enums, ranges, length limits, unknown fields rejected, control characters stripped.
2. **Mastermind** returns a `TaskPlan`. If the model fails, a default plan is used. `execution_waves` turns the dependencies into waves, and sections in the same wave run in parallel.
3. **Workhorse** builds each section against a strict schema. A failure for one section switches only that section to the offline planner (`mode = "partial_fallback"`).
4. **Devil's Advocate** runs two layers:
   - 14 deterministic checks: budget B1–B6, schedule S1–S4, checklist C1–C4.
   - An AI risk review, which is told what the code already found so it does not repeat it.
   
   Critical or major issues send their section back. Minor issues are shown but never block.
5. **The loop is bounded.** After `max_revisions` send-backs (default 2), [app/validators/repair.py](../app/validators/repair.py) applies conservative, logged fixes. The user sees every repair and any remaining warning.
6. **Final response** (`PlanResponse`) carries the plan plus its full audit trail: the task plan, every review round, every repair, warnings, mode and duration.

## Failure handling

A request always ends with a valid plan. The worst case is the offline planner, which passes every check for every event type (tested).

| Failure | What happens | Where |
|---|---|---|
| No API key configured | Whole plan from the offline planner, `mode = "fallback"` | `build_llm_client`, `fallback.py` |
| Model timeout, API error or invalid JSON | One retry, then the offline planner for that section only | `GeminiClient.generate`, `Orchestrator._work` |
| Mastermind fails | Default task plan; Workhorse still uses the model | `Orchestrator._plan` |
| AI reviewer fails | Code checks still run and still block bad plans | `agents/devils_advocate.py` |
| Model keeps producing a bad section | Stops after the round limit, auto-repairs, shows warnings | `finalise.py`, `validators/repair.py` |
| Whole run exceeds 45 s | Cancelled and replaced by an offline plan | `api/planning.py` |
| Abuse | 413 over 8 KB, 415 non-JSON, 422 invalid, 429 over the rate limit | `core/`, `api/dependencies.py` |

## Data and privacy

- Nothing is stored on the server. There is no database, no accounts and no cookies. The cache holds finished plans in memory for a few minutes, keyed by a hash of the request.
- Request bodies and prompts are never logged. Error responses never echo input.
- The browser keeps only checklist ticks, in `localStorage`, keyed by a hash of the request.

## Where it runs

```mermaid
flowchart LR
    U[User] -->|HTTPS| H[Firebase Hosting<br/>global CDN] -->|rewrite| R[Cloud Run<br/>asia-south1, scale to zero]
    S[Secret Manager<br/>GEMINI_API_KEY] -. env var .-> R
    R --> G[Gemini API]
    U -.->|alternative| RD[Render web service<br/>render.yaml]
```

The same container image runs anywhere that provides HTTPS and an environment variable for the key. [render.yaml](../render.yaml) is the no-billing alternative to Cloud Run.

## Testing seams

| Level | What it proves | Code |
|---|---|---|
| Unit | Each check, repair, model, prompt, cache and client behaviour | `tests/unit/` |
| Integration | The loop with a scripted model: send-back, section-only revision, outages, deadline, streaming order, HTTP security | `tests/integration/` |
| End to end | Real browser: keyboard-only use, axe-core in light and dark themes, 320–1440 px, error summary, saved ticks, the visible send-back, exports | `tests/e2e/` |
| Deployed | Live health, home page, headers, a real plan and a rejected bad request | `scripts/smoke_test.sh` |

## Key decisions

- **Code checks before AI review.** Rules such as "the budget must add up" are exact. Code enforces them reliably and they can be tested. The model is used for judgement that code cannot make, such as weather, crowd safety and timing.
- **Section-only revisions.** Only the failing section goes back, together with its own issues. This saves tokens and time, and stops a fix in one section from breaking another.
- **Bounded loop with a guaranteed exit.** Two send-backs, then repair. Users get a plan in seconds, not an endless argument between agents.
- **No frontend framework.** Under 40 KB of HTML, CSS and JS, rendered with `textContent` under a strict CSP. This is fast on low-end phones and leaves no XSS surface from model output.
