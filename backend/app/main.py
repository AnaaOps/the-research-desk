import logging
import time
from collections import defaultdict, deque
from contextlib import asynccontextmanager
from typing import List

from fastapi import BackgroundTasks, FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import PlainTextResponse
from fastapi.staticfiles import StaticFiles

from . import database, llm
from .config import BACKEND_DIR, settings
from .export import to_markdown
from .graph import graph
from .jobs import cache_get, cache_put, create_job, get_job
from .schemas import HistoryItem, JobStatus, ResearchRequest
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
                   allow_methods=["*"], allow_headers=["*"])


def _check_rate(ip: str):
    now, q = time.time(), _hits[ip]
    while q and now - q[0] > 60:
        q.popleft()
    if len(q) >= settings.rate_limit_per_minute:
        raise HTTPException(429, "Too many requests. Please wait a minute and try again.")
    q.append(now)


def _run(job_id: str, ticker: str):
    job = get_job(job_id)
    try:
        out = graph.invoke({"job_id": job_id, "ticker": ticker})
        results = {k: out[k] for k in ("market", "news", "macro")}
        job.memo, job.reliability = out["memo"], out["reliability"]
        job.verification = out["verification"]
        job.data = {k: r.summary for k, r in results.items()}
        job.sources = [s for r in results.values() for s in r.sources]
        job.errors = [e for r in results.values() for e in r.errors]
        if out.get("synthesis_error"):
            job.errors.append(out["synthesis_error"])
        job.stage = "memo_ready"
        database.save_report(job)
        if any(r.ok for r in results.values()):   # do not cache a total failure
            cache_put(ticker, job)
    except Exception:
        log.exception("Research job %s failed", job_id)
        job.stage = "failed"
        job.errors = ["The research job failed. See the server log for details."]


@app.get("/api/health")
def health():
    return {"status": "ok", "llm": llm.active_model(),
            "finnhub": bool(settings.finnhub_api_key), "fred_key": bool(settings.fred_api_key)}


@app.post("/api/research", response_model=JobStatus, status_code=202)
def start_research(req: ResearchRequest, bg: BackgroundTasks, request: Request):
    ticker = clean_ticker(req.ticker)
    cached = cache_get(ticker, settings.cache_ttl_seconds)
    if cached:
        return cached
    _check_rate(request.client.host if request.client else "unknown")
    job = create_job(ticker)
    bg.add_task(_run, job.job_id, ticker)
    return job


@app.get("/api/research/{job_id}", response_model=JobStatus)
def get_research(job_id: str):
    job = get_job(job_id)
    if not job:
        raise HTTPException(404, "Job not found")
    return job


@app.get("/api/research/{job_id}/memo.md", response_class=PlainTextResponse)
def download_memo(job_id: str):
    job = get_job(job_id)
    if not job or not job.memo:
        raise HTTPException(404, "No finished memo for this job")
    return PlainTextResponse(to_markdown(job), media_type="text/markdown", headers={
        "Content-Disposition": f'attachment; filename="{job.ticker}-research-memo.md"'})


@app.get("/api/history", response_model=List[HistoryItem])
def get_history():
    return database.history()


# The web page is served by the same server, so one command runs the whole project.
if FRONTEND_DIR.is_dir():
    app.mount("/", StaticFiles(directory=str(FRONTEND_DIR), html=True), name="frontend")
