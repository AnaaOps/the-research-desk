"""In-memory job store + simple TTL cache. Swap for Redis/DB later."""
import time
import uuid
from .schemas import JobStatus

_jobs: dict[str, JobStatus] = {}
_cache: dict[str, tuple[float, JobStatus]] = {}


def create_job(ticker: str) -> JobStatus:
    job = JobStatus(
        job_id=uuid.uuid4().hex[:12],
        ticker=ticker,
        stage="queued",
        agents={"market": "pending", "news": "pending", "macro": "pending", "synthesis": "pending"},
    )
    _jobs[job.job_id] = job
    return job


def get_job(job_id: str) -> JobStatus | None:
    return _jobs.get(job_id)


def cache_get(ticker: str, ttl: int) -> JobStatus | None:
    hit = _cache.get(ticker)
    if hit and time.time() - hit[0] < ttl:
        return hit[1]
    return None


def cache_put(ticker: str, job: JobStatus) -> None:
    _cache[ticker] = (time.time(), job.model_copy(deep=True))
