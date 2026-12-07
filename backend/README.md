# The Research Desk - Backend

FastAPI + LangGraph. Three parallel agents (market, news, macro) -> synthesis -> reliability score.

## Run
```bash
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env                                  # add keys
uvicorn app.main:app --reload
```
Docs: http://localhost:8000/docs

## API
- `POST /api/research` `{"ticker":"AAPL"}` -> returns job (202)
- `GET /api/research/{job_id}` -> poll every ~1.5s; `stage` goes queued -> collecting -> analysing -> memo_ready
  `agents` shows per-agent status for the frontend progress bar.

## Keys
- FRED (free): https://fred.stlouisfed.org/docs/api/api_key.html
- Anthropic: optional. Without it the memo uses a deterministic fallback.
