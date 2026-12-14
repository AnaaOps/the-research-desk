# The Research Desk

Multi-agent investment research assistant. A user signs up, enters a stock ticker, four research agents
collect market, news, economic and company-fundamentals data in parallel, a fourth agent combines the evidence into a
short memo, and a reliability module scores how good that evidence is.

**CA-2 Project** | Department of CSE (Artificial Intelligence), KIET Group of Institutions

> For research purposes only. This is not financial advice, and it does not predict prices or give buy/sell calls.

## Team
- Anushka Rajput
- Alok Kharwar
- Arpit
- Angelina

## Run it
Python 3.9 or newer. No Node.js needed.
```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env               # Windows: copy .env.example .env
uvicorn app.main:app --port 8000
```
Open http://localhost:8000. Pages: home, sign up, log in and the dashboard (reports need an account).
Live deployment: https://the-research-desk-f68t.onrender.com/ (free plan: accounts reset on restart, first load may take a minute).

The app works with no API keys. Add them to `backend/.env` for the full experience
(`GROQ_API_KEY` for an LLM-written memo, `FINNHUB_API_KEY` for better news, `FRED_API_KEY`
for the official economic data API). Restart the server after editing `.env`. Never commit it.

## Repository layout
```
the-research-desk/
├── backend/     FastAPI + LangGraph agents + reliability scoring + SQLite + tests
├── frontend/    React page (no build step), served by the backend
├── docs/        project report, scripts that build it, and fundamentals-design.md
└── render.yaml  Render deployment blueprint
```

## How it works
```
User enters ticker
      |
Input check (ticker format)
      |
 +----+----------------+
 |         |           |
Market     News       Macro        <- run in parallel
agent      agent      agent
 |         |           |
 +----+----------------+
      |
Synthesis agent -> structured memo  <--+
      |                                | rewrite once
Fact-check agent ----------------------+
      |
Reliability module -> score 0-100 -> saved to SQLite
```

## Rebuild the report
```bash
backend/.venv/bin/pip install -r docs/requirements.txt
backend/.venv/bin/python docs/capture.py        # needs Google Chrome
backend/.venv/bin/python docs/build_report.py
```
The report follows the SB project template in `docs/template/`. Rebuilding overwrites the file in `docs/`.

More detail: [backend/README.md](backend/README.md).
