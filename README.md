# The Research Desk

**The Research Desk** is a multi-agent equity research application that turns a stock ticker into a structured research report. It collects market, company-news and macroeconomic evidence, synthesises the evidence into a research memo, checks claims against the collected data, and reports an evidence-reliability score.

**Academic project:** ESE Project · Department of CSE (Artificial Intelligence) · KIET Group of Institutions

> **Disclaimer:** For research and educational purposes only. The application does not provide financial advice, price predictions, or buy/sell recommendations. Always verify information against the cited sources.

## Team

- Anushka Rajput
- Alok Kharwar
- Arpit
- Angelina

## Live application and source code

- **Live application:** https://the-research-desk-f68t.onrender.com/
- **GitHub repository:** https://github.com/AnaaOps/the-research-desk

## Main features

- **Multi-agent research:** Market, News, Macro and Fundamentals agents collect evidence in parallel.
- **Fault-tolerant fundamentals:** Yahoo Finance company ratios (market cap, P/E, margin and more) load with a deadline, one retry and a concurrency cap. A slow or failing Yahoo call shows an honest "could not be loaded" panel and never delays or blocks the rest of the report. Design notes: `docs/fundamentals-design.md`.
- **Home page, live indices and watchlist:** A public landing page with market indices, plus a per-user watchlist with current prices.
- **Market analysis:** Historical price movement, trend indicators, moving averages, trading volume and volatility using Yahoo Finance data.
- **Company news:** Retrieves company headlines using Finnhub when configured, with Yahoo Finance as a fallback.
- **Macroeconomic context:** Retrieves US economic indicators from FRED, with a public-data fallback.
- **AI research memo:** Combines the collected evidence into a structured report with market, news, economic context and risks.
- **Claim verification:** Checks generated memo claims against the evidence and can request one bounded rewrite. Remaining issues are marked for review.
- **Reliability score:** Scores evidence completeness, freshness, source quality and consistency. It is not a stock-performance prediction.
- **Research history:** Signed-in users can revisit their saved reports.
- **Report-grounded AI Assistant:** Users can ask follow-up questions about a completed report. Conversation history is saved per report.
- **Authentication and access control:** Account signup/login, server-side sessions, CSRF protection and user-specific report ownership.
- **Admin workspace:** Protected aggregate statistics and paginated/searchable user records for authorised administrators.
- **Memo export:** Completed research memos can be downloaded in Markdown format.

## Technology stack

| Layer | Technologies |
|---|---|
| Frontend | React 18 (UMD), HTM, HTML and CSS |
| Backend | Python, FastAPI, Uvicorn, Pydantic |
| Agent orchestration | LangGraph |
| AI providers | Groq (primary when configured), Anthropic (alternative) |
| Market data | Yahoo Finance through `yfinance` |
| News data | Finnhub with Yahoo Finance fallback |
| Economic data | FRED with public CSV fallback |
| Database | SQLite |
| Authentication | Argon2 password hashing, server-side sessions, HTTP-only cookies and CSRF checks |
| Testing | pytest |
| Deployment | Render |

The frontend is served by the FastAPI application; a separate Node.js build step is not required.

## How the workflow works

```text
User submits a ticker
        |
        v
Ticker validation
        |
        v
+---------------+----------------+---------------+
|               |                |               |
v               v                v               |
Market Agent    News Agent       Macro Agent     |
|               |                |               |
+---------------+----------------+---------------+
                        |
                        v
                Evidence synthesis
                        |
                        v
                Structured memo
                        |
                        v
                 Claim verifier
                 /            \
          one rewrite       flagged items
                 \            /
                        v
                Reliability scoring
                        |
                        v
               Save report to SQLite
                        |
                        v
          Report UI / History / AI Assistant
```

## Run locally

### Prerequisites

- Python 3.9 or newer
- Git
- A modern web browser
- API keys are optional; the application has fallback behaviour when some providers are not configured.

### 1. Clone the repository

```bash
git clone https://github.com/AnaaOps/the-research-desk.git
cd the-research-desk
```

### 2. Create and activate a virtual environment

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
```

On Windows PowerShell:

```powershell
cd backend
py -m venv .venv
.venv\Scripts\Activate.ps1
```

### 3. Install dependencies

```bash
pip install -r requirements.txt
```

### 4. Configure environment variables

```bash
cp .env.example .env
```

On Windows PowerShell:

```powershell
Copy-Item .env.example .env
```

Edit `backend/.env` and add the provider keys you have. Keep this file private and never commit it.

| Variable | Purpose | If not configured |
|---|---|---|
| `GROQ_API_KEY` | Groq-hosted memo generation and headline analysis | The application uses its fallback memo behaviour |
| `ANTHROPIC_API_KEY` | Alternative LLM provider | No Anthropic fallback |
| `FINNHUB_API_KEY` | Company-news retrieval | Yahoo Finance news fallback |
| `FRED_API_KEY` | FRED economic-data API | Public FRED data fallback |
| `DATABASE_PATH` | SQLite database file location | Uses the configured default database path |
| `ENVIRONMENT` | Runtime environment; production enables secure-cookie behaviour | Development defaults |
| `FRONTEND_ORIGIN` | Expected frontend origin for request protection/configuration | `http://localhost:8000` |
| `NGROK_AUTHTOKEN` | Optional ngrok token for `run_public.py` | Local server only |

Market data is retrieved through `yfinance` and does not normally require an API key. Provider free-tier limits and availability can change.

### 5. Start the application

From the `backend/` directory:

```bash
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

Open:

- Application: http://127.0.0.1:8000
- API documentation: http://127.0.0.1:8000/docs
- Health check: http://127.0.0.1:8000/api/health

## Authentication and administrator access

- Users can create an account and sign in through the application.
- Passwords are hashed using Argon2; raw passwords are not stored.
- Authenticated sessions are maintained server-side and represented by an HTTP-only cookie.
- State-changing authentication requests use a CSRF token.
- Research reports and report-assistant conversations are scoped to the owning user.
- New accounts receive the standard `user` role. There is no public administrator registration endpoint.

To promote an existing account to administrator, run the administrative CLI from `backend/`:

```bash
python -m app.admin_cli user@example.com
```

Use the actual existing account email in place of `user@example.com`. The command uses the configured SQLite database and does not create an account. Only use it when you are authorised to administer the application.

## API overview

The interactive API documentation at `/docs` is the best place to inspect request and response schemas.

| Endpoint | Purpose |
|---|---|
| `GET /api/health` | Application and provider-configuration health information |
| `GET /api/auth/csrf` | Obtain a CSRF token |
| `POST /api/auth/signup` | Create an account |
| `POST /api/auth/login` | Sign in |
| `POST /api/auth/logout` | Sign out and revoke the session |
| `GET /api/auth/me` | Get the current signed-in user |
| `POST /api/research` | Start a research job; returns HTTP 202 and a job ID |
| `GET /api/research/{job_id}` | Poll job progress and retrieve the completed report |
| `GET /api/research/{job_id}/memo.md` | Download a completed memo as Markdown |
| `GET /api/history` | List the signed-in user's recent reports |
| `GET /api/market/overview` | Public market indices with current prices |
| `GET/POST /api/watchlist`, `DELETE /api/watchlist/{ticker}` | The signed-in user's watchlist |
| `WS /api/ws/research/{job_id}` | Live step-by-step trace of a job (polling remains the default) |
| `POST /api/research/{job_id}/assistant` | Ask a question about a report the user owns |
| `GET /api/research/{job_id}/assistant` | Retrieve saved assistant conversation messages |
| `GET /api/admin/stats` | Protected aggregate admin statistics |
| `GET /api/admin/users` | Protected user directory with pagination/search |

Research is asynchronous. The frontend polls the job endpoint while the agents work. The progress response reports the overall stage and individual agent states.

## Run tests

From `backend/`:

```bash
pip install -r requirements-dev.txt
python -m pytest
```

Run tests again after making changes and record the actual output from the final code version in any project submission.

## Repository structure

```text
the-research-desk/
├── backend/
│   ├── app/
│   │   ├── agents/              # Market, News, Macro, Synthesis and Verifier agents
│   │   ├── main.py              # FastAPI application and research endpoints
│   │   ├── graph.py             # LangGraph workflow
│   │   ├── assistant.py         # Report-grounded assistant logic
│   │   ├── assistant_routes.py  # Assistant API
│   │   ├── auth.py              # Signup, login, sessions and CSRF
│   │   ├── admin.py             # Protected admin endpoints
│   │   ├── database.py          # SQLite persistence
│   │   ├── reliability.py       # Evidence-quality scoring
│   │   ├── llm.py               # LLM provider integration
│   │   └── ...                  # Configuration, schemas, validation and helpers
│   ├── tests/                   # Automated tests
│   ├── .env.example             # Environment variable template
│   ├── requirements.txt
│   └── requirements-dev.txt
├── frontend/                    # React application served by FastAPI
└── docs/                        # Project report, screenshots, diagrams and report scripts
```

## Data sources and limitations

- **Market:** Yahoo Finance through `yfinance`. This is an unofficial data access route and may change or become unavailable.
- **News:** Finnhub when configured; Yahoo Finance is used as a fallback. Headline relevance and tone are not perfect.
- **Macro:** FRED indicators. The macroeconomic context currently focuses on US indicators, including the federal funds rate, CPI and unemployment.
- **AI-generated content:** Memos and assistant answers can contain mistakes. Verify important statements against the cited sources.
- **Reliability score:** Measures the quality and coverage of collected evidence, not the future direction or safety of an investment.
- **Hosting:** The live service is hosted on Render. Free instances may sleep after inactivity, so the first request can take longer to respond.

## Rebuilding the project report

The repository includes report-generation scripts and a template under `docs/`. Follow the instructions in the relevant script and install the documentation dependencies before rebuilding. A Chrome installation is required for automated screenshot capture.

## License

No open-source license is specified in this repository. Contact the project team before reusing or redistributing the code.
