from fastapi import BackgroundTasks, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from .config import settings
from .graph import graph
from .jobs import cache_get, cache_put, create_job, get_job
from .schemas import JobStatus, ResearchRequest
from .validation import clean_ticker

app = FastAPI(title="The Research Desk API")
app.add_middleware(CORSMiddleware, allow_origins=[settings.frontend_origin],
                   allow_methods=["*"], allow_headers=["*"])


def _run(job_id: str, ticker: str):
    job = get_job(job_id)
    try:
        out = graph.invoke({"job_id": job_id, "ticker": ticker})
        job.memo, job.reliability = out["memo"], out["reliability"]
        job.sources = [s for k in ("market", "news", "macro") for s in out[k].sources]
        job.errors = [e for k in ("market", "news", "macro") for e in out[k].errors]
        job.stage = "memo_ready"
        cache_put(ticker, job)
    except Exception as e:
        job.stage, job.errors = "failed", [str(e)]


@app.get("/api/health")
def health():
    return {"status": "ok"}


@app.post("/api/research", response_model=JobStatus, status_code=202)
def start_research(req: ResearchRequest, bg: BackgroundTasks):
    ticker = clean_ticker(req.ticker)
    cached = cache_get(ticker, settings.cache_ttl_seconds)
    if cached:
        return cached
    job = create_job(ticker)
    bg.add_task(_run, job.job_id, ticker)
    return job


@app.get("/api/research/{job_id}", response_model=JobStatus)
def get_research(job_id: str):
    job = get_job(job_id)
    if not job:
        raise HTTPException(404, "Job not found")
    return job
