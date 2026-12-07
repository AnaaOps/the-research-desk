# The Research Desk

Multi-agent investment research assistant. A user enters a stock ticker, three research agents
collect market, news and economic data in parallel, a fourth agent combines the evidence into a
short memo, and a reliability module scores how good that evidence is.

**CA-2 Project** | Department of CSE (Artificial Intelligence), KIET Group of Institutions

> For research purposes only. This is not financial advice, and it does not predict prices or give buy/sell calls.

## Team
- Anushka Rajput
- Alok Kharwar
- Arpit
- Angelina

## Repository layout
```
the-research-desk/
├── backend/     FastAPI + LangGraph agents + reliability scoring  (working, see backend/README.md)
├── frontend/    React app                                          (not started yet)
└── README.md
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
Synthesis agent -> structured memo
      |
Reliability module -> score 0-100
```

## Current status
- [x] Backend API with all three research agents
- [x] Live data: Yahoo Finance (prices), Finnhub (news), FRED (economic data)
- [x] Reliability score, error reporting and fallback handling
- [ ] LLM-written memo (a template memo is used until an LLM key is added)
- [ ] Automated tests
- [ ] Frontend

## Getting started
Backend setup and API details are in [backend/README.md](backend/README.md).

Never commit API keys. Keys live in `backend/.env`, which is ignored by git.
