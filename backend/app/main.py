import logging
import time
from collections import defaultdict, deque
from contextlib import asynccontextmanager
from typing import List

from fastapi import BackgroundTasks, Depends, FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import PlainTextResponse
from fastapi.staticfiles import StaticFiles

from . import admin as admin_routes, assistant_routes, auth, database, jobs, llm
from .config import BACKEND_DIR, settings
from .export import to_markdown
from .graph import graph
from .jobs import cache_get, cache_put, create_job, get_job
from .schemas import HistoryItem, JobStatus, ResearchRequest, UserResponse
from .validation import clean_ticker

log = logging.getLogger("research_desk")
FRONTEND_DIR = BACKEND_DIR.parent / "frontend"
_hits = defaultdict(deque)   # client ip -> request times


@asynccontextmanager
async def lifespan(_app: FastAPI):
    database.init_db()
    yield


app = FastAPI(title="The Research Desk API", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=[settings.frontend_origin],
                   allow_methods=["*"], allow_headers=["*"], allow_credentials=True)
app.include_router(auth.router)
app.include_router(admin_routes.router)
app.include_router(assistant_routes.router)


def _check_rate(ip: str):
    now, q = time.time(), _hits[ip]
    while q and now - q[0] > 60:
        q.popleft()
    if len(q) >= settings.rate_limit_per_minute:
        raise HTTPException(429, "Too many requests. Please wait a minute and try again.")
    q.append(now)


def _run(job_id: str, ticker: str, user_id: str, simulate_market_timeout: bool = False):
    job = get_job(job_id)
    try:
        out = graph.invoke({"job_id": job_id, "ticker": ticker,
                            "simulate_market_timeout": simulate_market_timeout})
        results = {k: out[k] for k in ("market", "news", "macro")}
        job.memo, job.reliability = out["memo"], out["reliability"]
        job.verification = out["verification"]
        job.data = {k: r.summary for k, r in results.items()}
        job.market_status = results["market"].status
        job.sources = [s for r in results.values() for s in r.sources]
        job.errors = [e for r in results.values() for e in r.errors]
        if out.get("synthesis_error"):
            job.errors.append(out["synthesis_error"])
        job.stage = "memo_ready"
        database.save_report(job, user_id)
        if not simulate_market_timeout and any(r.ok for r in results.values()):   # do not cache demo results
            cache_put(ticker, job, user_id)
    except Exception:
        log.exception("Research job %s failed", job_id)
        job.stage = "failed"
        job.errors = ["The research job failed. See the server log for details."]


@app.get("/api/health")
def health():
    return {"status": "ok", "llm": llm.active_model(),
            "finnhub": bool(settings.finnhub_api_key), "fred_key": bool(settings.fred_api_key),
            "dev_timeout_simulation_enabled": settings.environment.lower() == "development"
            and settings.dev_simulate_yahoo_timeout}


@app.post("/api/research", response_model=JobStatus, status_code=202)
def start_research(req: ResearchRequest, bg: BackgroundTasks, request: Request,
                   user: UserResponse = Depends(auth.require_authenticated_csrf)):
    ticker = clean_ticker(req.ticker)
    simulation_enabled = settings.environment.lower() == "development" and settings.dev_simulate_yahoo_timeout
    if req.simulate_market_timeout and not simulation_enabled:
        raise HTTPException(403, "The development market timeout simulation is disabled.")
    if not req.simulate_market_timeout:
        cached = cache_get(ticker, settings.cache_ttl_seconds, user.id)
        if cached:
            return cached
    _check_rate(request.client.host if request.client else "unknown")
    job = create_job(ticker, user.id)
    bg.add_task(_run, job.job_id, ticker, user.id, req.simulate_market_timeout)
    return job


@app.get("/api/research/{job_id}", response_model=JobStatus)
def get_research(job_id: str, user: UserResponse = Depends(auth.get_current_user)):
    job = jobs.get_job_for_user(job_id, user.id)
    if not job:
        raise HTTPException(404, "Job not found")
    return job


@app.get("/api/research/{job_id}/memo.md", response_class=PlainTextResponse)
def download_memo(job_id: str, user: UserResponse = Depends(auth.get_current_user)):
    job = jobs.get_job_for_user(job_id, user.id)
    if not job or not job.memo:
        raise HTTPException(404, "No finished memo for this job")
    return PlainTextResponse(to_markdown(job), media_type="text/markdown", headers={
        "Content-Disposition": f'attachment; filename="{job.ticker}-research-memo.md"'})


@app.get("/api/history", response_model=List[HistoryItem])
def get_history(user: UserResponse = Depends(auth.get_current_user)):
    return database.history(user.id)


# The web page is served by the same server, so one command runs the whole project.
if FRONTEND_DIR.is_dir():
    app.mount("/", StaticFiles(directory=str(FRONTEND_DIR), html=True), name="frontend")
