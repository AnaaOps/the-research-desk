"""SQLite storage for finished research reports. Tables: reports, agent_results, sources."""
import json
import sqlite3
from contextlib import contextmanager
from typing import List, Optional

from .config import settings
from .schemas import HistoryItem, JobStatus

SCHEMA = """
CREATE TABLE IF NOT EXISTS reports (
    job_id            TEXT PRIMARY KEY,
    ticker            TEXT NOT NULL,
    created_at        TEXT NOT NULL,
    reliability_score INTEGER,
    written_by        TEXT,
    payload           TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS agent_results (
    id      INTEGER PRIMARY KEY AUTOINCREMENT,
    job_id  TEXT NOT NULL REFERENCES reports(job_id) ON DELETE CASCADE,
    agent   TEXT NOT NULL,
    status  TEXT NOT NULL,
    summary TEXT
);
CREATE TABLE IF NOT EXISTS sources (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    job_id     TEXT NOT NULL REFERENCES reports(job_id) ON DELETE CASCADE,
    name       TEXT NOT NULL,
    url        TEXT,
    fetched_at TEXT,
    data_as_of TEXT
);
CREATE INDEX IF NOT EXISTS idx_reports_created ON reports(created_at DESC);
"""


@contextmanager
def _connect():
    conn = sqlite3.connect(settings.database_path, timeout=10)
    try:
        conn.execute("PRAGMA foreign_keys = ON")
        with conn:            # commits on success, rolls back on error
            yield conn
    finally:
        conn.close()


def init_db() -> None:
    with _connect() as c:
        c.executescript(SCHEMA)


def save_report(job: JobStatus) -> None:
    with _connect() as c:
        c.execute("DELETE FROM reports WHERE job_id = ?", (job.job_id,))
        c.execute(
            "INSERT INTO reports VALUES (?, ?, ?, ?, ?, ?)",
            (job.job_id, job.ticker, job.created_at,
             job.reliability.score if job.reliability else None,
             job.memo.written_by if job.memo else None,
             job.model_dump_json()),
        )
        c.executemany(
            "INSERT INTO agent_results (job_id, agent, status, summary) VALUES (?, ?, ?, ?)",
            [(job.job_id, a, s, json.dumps(job.data.get(a, {}))) for a, s in job.agents.items()],
        )
        c.executemany(
            "INSERT INTO sources (job_id, name, url, fetched_at, data_as_of) VALUES (?, ?, ?, ?, ?)",
            [(job.job_id, s.name, s.url, s.fetched_at, s.data_as_of) for s in job.sources],
        )


def load_report(job_id: str) -> Optional[JobStatus]:
    with _connect() as c:
        row = c.execute("SELECT payload FROM reports WHERE job_id = ?", (job_id,)).fetchone()
    return JobStatus.model_validate_json(row[0]) if row else None


def history(limit: int = 15) -> List[HistoryItem]:
    with _connect() as c:
        rows = c.execute(
            "SELECT job_id, ticker, created_at, reliability_score, written_by "
            "FROM reports ORDER BY created_at DESC LIMIT ?", (limit,)).fetchall()
    return [HistoryItem(job_id=r[0], ticker=r[1], created_at=r[2], score=r[3], written_by=r[4]) for r in rows]
