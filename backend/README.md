# The Research Desk — Backend

The backend is a FastAPI application that coordinates the multi-agent research workflow, exposes the application APIs, manages user sessions and stores reports in SQLite.

## Requirements

- Python 3.9 or newer
- pip
- Optional API keys for Groq, Anthropic, Finnhub and FRED

## Setup

From the repository root:

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

On Windows PowerShell, activate with:

```powershell
.venv\Scripts\Activate.ps1
```

Edit `.env` with any provider keys you have. Never commit `.env`.

## Run

```bash
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

- Application: http://127.0.0.1:8000
- Swagger API docs: http://127.0.0.1:8000/docs
- Health: http://127.0.0.1:8000/api/health

## Environment variables

| Variable | Purpose |
|---|---|
| `GROQ_API_KEY` | Primary Groq model access |
| `ANTHROPIC_API_KEY` | Alternative LLM provider |
| `FINNHUB_API_KEY` | Company-news provider |
| `FRED_API_KEY` | FRED economic-data API |
| `GROQ_MODEL` | Main Groq model; defaults to `openai/gpt-oss-120b` |
| `GROQ_FAST_MODEL` | Faster model used for headline sentiment |
| `ANTHROPIC_MODEL` | Anthropic model selection |
| `FRONTEND_ORIGIN` | Expected frontend origin |
| `ENVIRONMENT` | Runtime environment; production enables secure-cookie behaviour |
| `DATABASE_PATH` | SQLite database location |
| `CACHE_TTL_SECONDS` | Research cache lifetime; default 300 seconds |
| `YAHOO_FINANCE_TIMEOUT_SECONDS` | Per history request timeout; default 10 seconds |
| `YAHOO_FINANCE_RETRIES` | Additional bounded Yahoo attempts; default 2 (3 attempts total) |
| `YAHOO_FINANCE_RETRY_DELAY_SECONDS` | Initial retry delay, doubled after each retry; default 0.5 seconds |
| `RATE_LIMIT_PER_MINUTE` | Research request rate limit |
| `AUTH_RATE_LIMIT_PER_MINUTE` | Authentication rate limit |
| `SESSION_TTL_SECONDS` | Session lifetime; default seven days |
| `SESSION_COOKIE_NAME` | Session cookie name |
| `NGROK_AUTHTOKEN` | Optional ngrok token for `run_public.py` |

Without provider keys, the application uses the documented fallback paths where available. Yahoo Finance market data uses `yfinance` and normally requires no key.

## Research workflow

1. Validate the submitted ticker.
2. Run Market, News and Macro agents concurrently.
3. Pass the evidence to the synthesis step to build a structured memo.
4. Run the verifier against the collected evidence.
5. If required, allow one bounded rewrite; unresolved issues remain flagged.
6. Calculate the reliability score and persist the report.
7. Return progress and final results to the frontend.

## API routes

| Method | Route | Description |
|---|---|---|
| GET | `/api/health` | Health and provider configuration |
| GET | `/api/auth/csrf` | CSRF token |
| POST | `/api/auth/signup` | Account creation |
| POST | `/api/auth/login` | Login |
| POST | `/api/auth/logout` | Logout and session revocation |
| GET | `/api/auth/me` | Current user |
| POST | `/api/research` | Start research (HTTP 202) |
| GET | `/api/research/{job_id}` | Poll job status/results |
| GET | `/api/research/{job_id}/memo.md` | Markdown memo export |
| GET | `/api/history` | Current user's recent reports |
| POST | `/api/research/{job_id}/assistant` | Ask about an owned report |
| GET | `/api/research/{job_id}/assistant` | Read saved assistant messages |
| GET | `/api/admin/stats` | Admin-only aggregate statistics |
| GET | `/api/admin/users` | Admin-only user listing |

See `/docs` for the full schemas.

## Authentication and access control

- Passwords are hashed with Argon2.
- Sessions are stored server-side and delivered through an HTTP-only cookie.
- State-changing requests are protected with CSRF validation.
- Research reports and assistant messages are checked against the signed-in user's ownership.
- Admin endpoints require an authenticated account with the `admin` role.
- New users receive the `user` role; there is no public role-change endpoint.

To promote an existing account, run this from the `backend/` directory:

```bash
python -m app.admin_cli user@example.com
```

Replace the example address with the existing account email. This uses the configured database and does not create an account.

## Reliability score

The 0–100 score describes evidence quality, not investment performance. It considers:

- Completeness of the Market, News and Macro agent results.
- Freshness of retrieved data.
- Source quality and fallback-source use.
- Consistency between market trend and news tone.

## Tests

```bash
pip install -r requirements-dev.txt
python -m pytest
```

Run the suite against the final commit and record the actual result.

## Known limitations

- Yahoo Finance access is unofficial and may change.
- News relevance and sentiment classification can be imperfect.
- Economic indicators currently focus on the United States.
- External providers can rate-limit requests or become unavailable.
- AI-generated memos and assistant answers require human verification.
- The reliability score does not predict future stock movement.
