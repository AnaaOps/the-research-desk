# The Research Desk: Backend

FastAPI + LangGraph. Three research agents run in parallel (market, news, macro), a synthesis step
builds a memo, and a reliability module scores the evidence.

## Setup (Ubuntu / Linux)
```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env        # then edit .env and add your keys
uvicorn app.main:app --reload
```
Open http://localhost:8000/docs to try the API in your browser. Python 3.9 or newer works. The web page is at http://localhost:8000.

On Windows, activate the environment with `.venv\Scripts\activate` instead.

## API keys (all optional, all have free tiers)
| Variable | Used for | Without it | Where to get it |
|---|---|---|---|
| `GROQ_API_KEY` | LLM-written memo (`openai/gpt-oss-120b`) | Template memo | console.groq.com |
| `ANTHROPIC_API_KEY` | Alternative LLM if no Groq key | Template memo | console.anthropic.com |
| `FINNHUB_API_KEY` | Company news | Yahoo Finance news | finnhub.io |
| `FRED_API_KEY` | Economic data API | FRED public CSV | fred.stlouisfed.org |
| `NGROK_AUTHTOKEN` | Public link (`python run_public.py`, needs `pip install pyngrok`) | Local only | ngrok.com |

Free-tier limits change, so check each provider's site. Market prices come from Yahoo Finance
through the `yfinance` library and need no key. It is an unofficial source and can break without warning.

Never commit `.env`. It is listed in `.gitignore`.

## API

### `GET /api/health`
Returns `status`, the LLM model in use (or null) and which data keys are set.

### `POST /api/research`
Starts a research job. Returns immediately (HTTP 202) with a `job_id`.
```json
{ "ticker": "AAPL" }
```
- Tickers are checked first. Invalid input such as `bad ticker!` returns HTTP 422.
- Results are cached for 5 minutes per ticker, so a repeat request may return a finished job at once.

### `GET /api/research/{job_id}/memo.md`
Downloads the finished memo as Markdown.

### `GET /api/history`
The 15 most recent saved reports.

### `GET /api/research/{job_id}`
Poll this every 1 to 2 seconds. Returns HTTP 404 if the job id is unknown.

`verification.status` is `passed`, `revised`, `flagged` or `skipped` (no LLM).

`stage` moves through: `queued` -> `collecting` -> `analysing` -> `memo_ready` (or `failed`).
`agents` shows each agent as `pending`, `running`, `done` or `failed`, which the frontend can use for a progress display.

Example (shortened):
```json
{
  "job_id": "06e9b16011f9",
  "ticker": "GOOGL",
  "stage": "memo_ready",
  "agents": { "market": "done", "news": "done", "macro": "done", "synthesis": "done" },
  "memo": {
    "market_overview": "GOOGL last closed at 288.06 (-20.66% over 6 months), below 50-day average.",
    "news_summary": "...",
    "economic_context": "Macro indicators: Federal funds rate (%) 3.88, inflation (CPI, year over year) 3.82%, ...",
    "final_summary": "...",
    "risks": ["..."],
    "disagreements": [],
    "disclaimer": "For research purposes only. Not financial advice or a buy/sell recommendation."
  },
  "reliability": {
    "score": 89, "freshness": 77, "completeness": 100,
    "source_quality": 79, "consistency": 100, "notes": []
  },
  "sources": [
    { "name": "FRED: FEDFUNDS", "url": "https://fred.stlouisfed.org/series/FEDFUNDS",
      "fetched_at": "2026-12-07T20:47:23+00:00", "data_as_of": "2026-11-01" }
  ],
  "errors": []
}
```
`memo`, `reliability` and the final `sources` are `null` or empty until the stage is `memo_ready`.

## Data sources
| Agent | Source | Notes |
|---|---|---|
| Market | Yahoo Finance (yfinance) | 6-month price, trend vs 20/50-day averages, volume |
| News | Finnhub (primary), Yahoo Finance (fallback) | Finnhub: last 7 days. Yahoo: last 45 days, only articles tagged with the ticker |
| Macro | FRED | Federal funds rate, CPI (shown as year-over-year inflation), unemployment |

With an LLM key, the model labels each headline (positive / neutral / negative) and removes articles that
are not about the company. Without one, tone is a simple keyword count.

## Fact check
After synthesis, `agents/verifier.py` checks that every number in the memo appears in the evidence and asks
the model to find wrong claims. Problems trigger one rewrite; anything left is shown as flagged.

## Reliability score
The score (0 to 100) describes **how good the evidence is**. It says nothing about whether a stock will rise or fall.

| Part | Weight | How it is measured |
|---|---|---|
| Completeness | 30% | Share of the three agents that returned data |
| Freshness | 30% | Age of the data: 100 when brand new, falling to 0 at 7 days (market, news) or 120 days (macro) |
| Source quality | 20% | Share of sources whose publisher is on a trusted list (see `reliability.py`). Minus 10 when a fallback source was used |
| Consistency | 20% | 100, minus 30 when news tone and price trend disagree |

**Cap:** a report with missing agents cannot look highly reliable. The score is limited to
`20 + 0.8 x completeness`, which is 74 with one agent missing and 46 with two missing.

## Error handling
- A failed agent never crashes the job. Its error appears in `errors`, the memo says "unavailable", and the score drops.
- Finnhub calls retry up to 3 times with waiting on rate-limit (429) and server errors. A bad API key is not retried.
- If Finnhub fails, news falls back to Yahoo Finance. The response says so, and the score is reduced.
- The memo only uses data the agents returned. Disagreements between sources are listed under `disagreements`.

## Project structure
```
backend/
├── app/
│   ├── main.py              API endpoints, rate limit, serves the web page
│   ├── graph.py             LangGraph workflow (3 agents in parallel -> synthesis)
│   ├── agents/              market.py, news.py, macro.py, synthesis.py, verifier.py
│   ├── llm.py               Groq / Anthropic calls
│   ├── database.py          SQLite: reports, agent_results, sources
│   ├── export.py            memo download
│   ├── finnhub_client.py    Finnhub HTTP client: rate limiting, retries
│   ├── reliability.py       evidence-quality scoring
│   ├── jobs.py              running jobs and 5-minute cache
│   └── schemas.py, validation.py, config.py
├── tests/                   offline tests
├── run_public.py            ngrok deployment
└── requirements.txt, requirements-dev.txt, .env.example
```

## Tests
```bash
pip install -r requirements-dev.txt
python -m pytest
```

## Quick manual test
```bash
ID=$(curl -s -X POST http://localhost:8000/api/research -H "Content-Type: application/json" \
  -d '{"ticker":"MSFT"}' | python3 -c "import sys,json; print(json.load(sys.stdin)['job_id'])")
sleep 10
curl -s http://localhost:8000/api/research/$ID | python3 -m json.tool
```
Also try a fake ticker such as `ZZZY`. It should finish with failed agents, readable errors and a lower score.

## Known limitations
- Yahoo Finance data comes from an unofficial library and can break without warning.
- Sentiment and relevance are judged from headline titles only.
- The fact check can miss errors; check figures against the sources.
- News for non-US tickers is sparse and sometimes mis-tagged by Yahoo.
- Economic indicators are for the United States only.
- No user accounts: history is shared by everyone using one server.
