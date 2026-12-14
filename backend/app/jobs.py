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
_owners: Dict[str, str] = {}                # active job_id -> user_id
_cache: Dict[Tuple[str, str], Tuple[float, str]] = {}  # (user_id, ticker) -> (time, job_id)


def create_job(ticker: str, user_id: str) -> JobStatus:
    job = JobStatus(
        job_id=uuid.uuid4().hex,
        ticker=ticker,
        stage="queued",
        agents={"market": "pending", "news": "pending", "macro": "pending", "fundamentals": "pending", "synthesis": "pending", "verify": "pending"},
    )
    _jobs[job.job_id] = job
    _owners[job.job_id] = user_id
    while len(_jobs) > MAX_JOBS_IN_MEMORY:
        oldest = next(iter(_jobs))
        _jobs.pop(oldest)
        _owners.pop(oldest, None)
    return job


def emit(job: JobStatus, node: str, status: str, detail: Optional[str] = None) -> None:
    """Append to the job's trace. Parallel nodes call this from different threads."""
    with _lock:
        job.events.append(Event(seq=len(job.events) + 1, node=node, status=status, detail=detail))


def get_job(job_id: str) -> Optional[JobStatus]:
    return _jobs.get(job_id) or database.load_report(job_id)


def get_job_for_user(job_id: str, user_id: str) -> Optional[JobStatus]:
    owner_id = _owners.get(job_id)
    if owner_id is not None:
        return _jobs.get(job_id) if owner_id == user_id else None
    return database.load_report_for_user(job_id, user_id)


def cache_get(ticker: str, ttl: int, user_id: str) -> Optional[JobStatus]:
    key = (user_id, ticker)
    hit = _cache.get(key)
    if hit and time.time() - hit[0] < ttl:
        return get_job_for_user(hit[1], user_id)
    return None


def cache_put(ticker: str, job: JobStatus, user_id: str) -> None:
    _cache[(user_id, ticker)] = (time.time(), job.job_id)


def clear() -> None:
    _jobs.clear()
    _owners.clear()
    _cache.clear()
