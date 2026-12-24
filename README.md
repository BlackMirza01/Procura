# Procura

Multi-agent sourcing helper for comparing supplier quotes. A supervisor routes research, document reading, analysis and a recommendation, and it stops for you at three points: plan, recommendation, and outbound email.

Built with **LangGraph** (checkpointed graph + `interrupt()`), FastAPI on `:8106`, and a small React UI on `:5206`. No paid model APIs — agents use fixtures and simple heuristics so demos stay free and deterministic.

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

Login: `buyer@procura.local` / `password123`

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
PYTHONPATH=. pytest -q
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

## About the code

This project was made with AI assistance. All fixing and code review was done by me ([BlackMirza01](https://github.com/BlackMirza01)).
