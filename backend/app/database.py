"""SQLite storage for finished research reports. Tables: reports, agent_results, sources."""
import json
import sqlite3
from contextlib import contextmanager
from typing import List, Optional

from .config import settings
from .schemas import HistoryItem, JobStatus, User, now_iso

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
CREATE TABLE IF NOT EXISTS users (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    email         TEXT NOT NULL UNIQUE,
    name          TEXT NOT NULL,
    password_hash TEXT NOT NULL,
    created_at    TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS sessions (
    token_hash TEXT PRIMARY KEY,
    user_id    INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    expires_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS user_reports (
    user_id    INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    job_id     TEXT NOT NULL,
    created_at TEXT NOT NULL,
    PRIMARY KEY (user_id, job_id)
);
CREATE TABLE IF NOT EXISTS watchlist (
    user_id  INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    ticker   TEXT NOT NULL,
    added_at TEXT NOT NULL,
    PRIMARY KEY (user_id, ticker)
);
CREATE TABLE IF NOT EXISTS assistant_messages (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id    INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    job_id     TEXT NOT NULL,
    role       TEXT NOT NULL CHECK (role IN ('user', 'assistant')),
    content    TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_assistant_messages_report ON assistant_messages(user_id, job_id, id);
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


def history(user_id: int, limit: int = 15) -> List[HistoryItem]:
    """The user's own finished reports, newest request first."""
    with _connect() as c:
        rows = c.execute(
            "SELECT r.job_id, r.ticker, u.created_at, r.reliability_score, r.written_by "
            "FROM user_reports u JOIN reports r ON r.job_id = u.job_id "
            "WHERE u.user_id = ? ORDER BY u.created_at DESC LIMIT ?", (user_id, limit)).fetchall()
    return [HistoryItem(job_id=r[0], ticker=r[1], created_at=r[2], score=r[3], written_by=r[4]) for r in rows]


def link_report(user_id: int, job_id: str) -> None:
    with _connect() as c:
        c.execute("INSERT OR REPLACE INTO user_reports VALUES (?, ?, ?)", (user_id, job_id, now_iso()))


# --- accounts -----------------------------------------------------------------------------------------

def create_user(email: str, name: str, password_hash: str) -> Optional[User]:
    """None if the email is already registered."""
    try:
        with _connect() as c:
            cur = c.execute("INSERT INTO users (email, name, password_hash, created_at) VALUES (?, ?, ?, ?)",
                            (email, name, password_hash, now_iso()))
            return User(id=cur.lastrowid, email=email, name=name)
    except sqlite3.IntegrityError:
        return None


def find_user(email: str):
    """(User, password_hash) or None."""
    with _connect() as c:
        row = c.execute("SELECT id, email, name, password_hash FROM users WHERE email = ?", (email,)).fetchone()
    return (User(id=row[0], email=row[1], name=row[2]), row[3]) if row else None


def create_session(token_hash: str, user_id: int, expires_at: str) -> None:
    with _connect() as c:
        c.execute("DELETE FROM sessions WHERE expires_at < ?", (now_iso(),))     # tidy up old ones
        c.execute("INSERT INTO sessions VALUES (?, ?, ?)", (token_hash, user_id, expires_at))


def session_user(token_hash: str, now: str) -> Optional[User]:
    with _connect() as c:
        row = c.execute("SELECT u.id, u.email, u.name FROM sessions s JOIN users u ON u.id = s.user_id "
                        "WHERE s.token_hash = ? AND s.expires_at > ?", (token_hash, now)).fetchone()
    return User(id=row[0], email=row[1], name=row[2]) if row else None


def delete_session(token_hash: str) -> None:
    with _connect() as c:
        c.execute("DELETE FROM sessions WHERE token_hash = ?", (token_hash,))


# --- watchlist ----------------------------------------------------------------------------------------

def watchlist(user_id: int) -> List[str]:
    with _connect() as c:
        rows = c.execute("SELECT ticker FROM watchlist WHERE user_id = ? ORDER BY added_at", (user_id,)).fetchall()
    return [r[0] for r in rows]


def watch_add(user_id: int, ticker: str) -> None:
    with _connect() as c:
        c.execute("INSERT OR IGNORE INTO watchlist VALUES (?, ?, ?)", (user_id, ticker, now_iso()))


def watch_remove(user_id: int, ticker: str) -> None:
    with _connect() as c:
        c.execute("DELETE FROM watchlist WHERE user_id = ? AND ticker = ?", (user_id, ticker))


# --- report assistant ---------------------------------------------------------------------------------

def user_has_report(user_id: int, job_id: str) -> bool:
    with _connect() as c:
        return c.execute("SELECT 1 FROM user_reports WHERE user_id = ? AND job_id = ?", (user_id, job_id)).fetchone() is not None


def add_assistant_exchange(user_id: int, job_id: str, question: str, answer: str) -> None:
    now = now_iso()
    with _connect() as c:
        c.executemany("INSERT INTO assistant_messages (user_id, job_id, role, content, created_at) VALUES (?, ?, ?, ?, ?)",
                      [(user_id, job_id, "user", question, now), (user_id, job_id, "assistant", answer, now)])


def assistant_history(user_id: int, job_id: str, limit: int = 40) -> list:
    """Recent messages for one user and report, oldest first."""
    limit = max(1, min(int(limit), 100))
    with _connect() as c:
        rows = c.execute("SELECT role, content, created_at FROM assistant_messages WHERE user_id = ? AND job_id = ? "
                         "ORDER BY id DESC LIMIT ?", (user_id, job_id, limit)).fetchall()
    rows.reverse()
    return [{"role": r[0], "content": r[1], "created_at": r[2]} for r in rows]
