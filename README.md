# TrioPlan: AI Event Planner

Enter an event type, date, budget and number of guests. Three AI agents work as a team to produce a **schedule**, a **budget split** and a **checklist**:

- **Mastermind** breaks the task into steps and assigns them.
- **Workhorse** completes each step.
- **Devil's Advocate** checks for mistakes and risks, and sends work back to be fixed.

Built with Google Antigravity for PromptWars x Syntax Squad (Hack2skill).

> Status: in development. The full requirements, architecture and build plan are in [docs/SRS.md](docs/SRS.md).

## Run locally

Requires Python 3.13.

```bash
python -m venv .venv
.venv/Scripts/activate          # Windows; use `source .venv/bin/activate` on macOS/Linux
pip install -r requirements-dev.txt
cp .env.example .env            # then add your GEMINI_API_KEY
uvicorn app.main:app --reload
```

Open http://127.0.0.1:8000/api/health to check the server is running.

## Quality checks

```bash
ruff check .
ruff format --check .
mypy app tests
pytest --cov
```
