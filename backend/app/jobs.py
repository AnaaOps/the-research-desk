"""Running jobs live in memory; finished reports are also saved in SQLite."""
import threading
import time
import uuid
from typing import Dict, Optional, Tuple

from . import database
from .schemas import Event, JobStatus

MAX_JOBS_IN_MEMORY = 200

_lock = threading.Lock()
_jobs: Dict[str, JobStatus] = {}
_cache: Dict[str, Tuple[float, str]] = {}   # ticker -> (time, job_id)


def create_job(ticker: str) -> JobStatus:
    job = JobStatus(
        job_id=uuid.uuid4().hex[:12],
        ticker=ticker,
        stage="queued",
        agents={"market": "pending", "news": "pending", "macro": "pending", "fundamentals": "pending", "synthesis": "pending", "verify": "pending"},
    )
    _jobs[job.job_id] = job
    while len(_jobs) > MAX_JOBS_IN_MEMORY:
        _jobs.pop(next(iter(_jobs)))
    return job


def emit(job: JobStatus, node: str, status: str, detail: Optional[str] = None) -> None:
    """Append to the job's trace. Parallel nodes call this from different threads."""
    with _lock:
        job.events.append(Event(seq=len(job.events) + 1, node=node, status=status, detail=detail))


def get_job(job_id: str) -> Optional[JobStatus]:
    return _jobs.get(job_id) or database.load_report(job_id)


def cache_get(ticker: str, ttl: int) -> Optional[JobStatus]:
    hit = _cache.get(ticker)
    if hit and time.time() - hit[0] < ttl:
        return get_job(hit[1])
    return None


def cache_put(ticker: str, job: JobStatus) -> None:
    _cache[ticker] = (time.time(), job.job_id)


def clear() -> None:
    _jobs.clear()
    _cache.clear()
