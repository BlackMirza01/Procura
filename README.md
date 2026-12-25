# Procura

Multi-agent sourcing helper for comparing supplier quotes. A supervisor routes research, document reading, analysis and a recommendation, and it stops for you at three points: plan, recommendation, and outbound email.

Built with **LangGraph** (checkpointed graph + `interrupt()`), FastAPI on `:8106`, and a small React UI on `:5206`. No paid model APIs — agents use fixtures and simple heuristics so demos stay free and deterministic.

## What was fixed and improved

After the first version, the project went through a round of review, fixes and testing. The commit history shows each step.

**Security**

- The app refuses to start without a strong secret key. Keys and demo passwords come from `.env` instead of the source code.
- Login attempts are limited to 5 failures per 15 minutes for each address and email.
- Quote uploads are limited by file type, size and number per case.
- Email headers and outbox file names can no longer be manipulated through user input.
- Cross-origin access is limited to listed origins, methods and headers.

**Correctness**

- Two simultaneous decisions on one approval can no longer both resume the run.
- If resuming fails, the approval reopens so it can be decided again.

**Setup and packages**

- `run.sh` now also works on Windows (Git Bash).

**Testing**

- 22 automated backend tests pass, including new ones for these fixes.
- The app was started from a clean copy, then checked for page loading, login, rejected wrong passwords and API responses.
- GitHub Actions runs linting, tests, dependency audits and a secret scan on every push.

## Quick start

```bash
cd projects/06-Procura
./run.sh
```

Or separately:

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r backend/requirements.txt
mkdir -p data uploads outbox
export PYTHONPATH=backend
python -m app.seed
uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8106

# other terminal
cd frontend && npm install && npm run dev
```

`run.sh` creates a `.env` on first start with a random secret key and demo password. Sign in as `buyer@procura.local` with `PROCURA_DEMO_PASSWORD` from that file. Demo data only loads when `PROCURA_SEED_DEMO_DATA=true`.

Seed data: one 500 t film-grade LLDPE case with three quote files and a local `suppliers.json` “web search”.

## What it does

1. **Intake** — material, qty, place, date, budget, quote uploads  
2. **Plan** — supervisor proposes who to research (checkpoint)  
3. **Research** — supplier profiles + fake source URLs from fixtures  
4. **Documents** — extract price, Incoterm, payment, lead time, MOQ… with file/page cites  
5. **Analysis** — landed €/t + weighted scores  
6. **Decision** — ranking + rationale (checkpoint; you can edit)  
7. **Email** — draft clarification mail; only written to `outbox/` after you approve (Mailpit stand-in)  
8. **Ask-human** — if fields are missing, the graph interrupts instead of guessing  

Runs cap at **25 steps**. Token/cost counters are fake but logged on the case.

Checkpoints live in SQLite (`data/checkpoints.db`) via LangGraph’s SqliteSaver, so a paused case can resume after a restart. Case metadata and the state snapshot also sit in `data/procura.db`.

## Tests

```bash
source .venv/bin/activate
cd backend
PROCURA_SECRET_KEY=$(python3 -c 'import secrets; print(secrets.token_urlsafe(48))') PYTHONPATH=. pytest -q
```

Covers pause/resume (including after rebuilding the graph), extraction accuracy vs labelled fixtures, recommendation = labelled supplier on the seed case, step cap, and “no outbox file until email approved”.

## Layout

```
backend/app/graph/     LangGraph supervisor + interrupt nodes
backend/app/agents/    research / document / analysis / decision
backend/app/tools/     mocked search, quote reader, outbox writer
backend/fixtures/      suppliers.json + quote_*.txt + labels.json
frontend/              React case list, timeline, approvals, report
outbox/                approved emails land here as .eml files
```

## Notes

- Web search never leaves the box; it reads `fixtures/suppliers.json`.  
- Quote “PDFs” in the demo are text files with `--- page N ---` markers.  
- Rejecting the plan fails the case; rejecting the recommendation sends it back through analysis.

## Upload and approval rules

- Quote uploads accept `.txt`, `.md` and `.csv` up to 10 MB, ten files per case. Also cap request size at your reverse proxy.
- An approval is claimed with a single conditional update, so two simultaneous decisions cannot both resume the run; a failed resume re-opens the approval.
- Login is rate limited per client address and email.

## Development

```bash
make install   # Python dev tools and frontend dependencies
make check     # ruff, tests, bandit, pip-audit, frontend build
```

CI runs the same checks on every push and pull request, plus a secret scan with gitleaks. To run the linters before each commit: `pip install pre-commit && pre-commit install`.

## About the code

This project was made with AI assistance. All fixing and code review was done by me ([BlackMirza01](https://github.com/BlackMirza01)).
