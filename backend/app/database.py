"""SQLite storage for finished research reports. Tables: reports, agent_results, sources."""
import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import List, Optional

from .config import settings
from .schemas import HistoryItem, JobStatus

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id            TEXT PRIMARY KEY,
    name          TEXT NOT NULL,
    email         TEXT NOT NULL UNIQUE COLLATE NOCASE,
    password_hash TEXT NOT NULL,
    created_at    TEXT NOT NULL,
    role          TEXT NOT NULL DEFAULT 'user' CHECK (role IN ('user', 'admin'))
);
CREATE TABLE IF NOT EXISTS sessions (
    id         TEXT PRIMARY KEY,
    user_id    TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    token_hash TEXT NOT NULL UNIQUE,
    created_at TEXT NOT NULL,
    expires_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS csrf_tokens (
    token_hash TEXT PRIMARY KEY,
    session_id TEXT REFERENCES sessions(id) ON DELETE CASCADE,
    created_at TEXT NOT NULL,
    expires_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS reports (
    job_id            TEXT PRIMARY KEY,
    ticker            TEXT NOT NULL,
    created_at        TEXT NOT NULL,
    reliability_score INTEGER,
    written_by        TEXT,
    payload           TEXT NOT NULL,
    user_id           TEXT REFERENCES users(id) ON DELETE SET NULL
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
CREATE TABLE IF NOT EXISTS watchlist (
    user_id  TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    ticker   TEXT NOT NULL,
    added_at TEXT NOT NULL,
    PRIMARY KEY (user_id, ticker)
);
CREATE TABLE IF NOT EXISTS assistant_messages (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id    TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    job_id     TEXT NOT NULL REFERENCES reports(job_id) ON DELETE CASCADE,
    role       TEXT NOT NULL CHECK (role IN ('user', 'assistant')),
    content    TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_assistant_messages_report
ON assistant_messages(user_id, job_id, id);
CREATE INDEX IF NOT EXISTS idx_reports_created ON reports(created_at DESC);
CREATE INDEX IF NOT EXISTS idx_sessions_user ON sessions(user_id);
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
        user_columns = {row[1] for row in c.execute("PRAGMA table_info(users)")}
        if "role" not in user_columns:
            c.execute("ALTER TABLE users ADD COLUMN role TEXT NOT NULL DEFAULT 'user'")
        # Additive migration: old report rows remain untouched and ownerless.
        columns = {row[1] for row in c.execute("PRAGMA table_info(reports)")}
        if "user_id" not in columns:
            c.execute("ALTER TABLE reports ADD COLUMN user_id TEXT REFERENCES users(id) ON DELETE SET NULL")
        c.execute("CREATE INDEX IF NOT EXISTS idx_reports_user_created ON reports(user_id, created_at DESC)")


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def create_user(user_id: str, name: str, email: str, password_hash: str, created_at: str) -> None:
    with _connect() as c:
        c.execute("INSERT INTO users (id, name, email, password_hash, created_at) VALUES (?, ?, ?, ?, ?)",
                  (user_id, name, email, password_hash, created_at))


def user_by_email(email: str) -> Optional[dict]:
    with _connect() as c:
        row = c.execute("SELECT id, name, email, password_hash, created_at, role FROM users WHERE email = ?",
                        (email,)).fetchone()
    return dict(zip(("id", "name", "email", "password_hash", "created_at", "role"), row)) if row else None


def user_id_by_email(email: str) -> Optional[str]:
    with _connect() as c:
        row = c.execute("SELECT id FROM users WHERE email = ? COLLATE NOCASE", (email,)).fetchone()
    return row[0] if row else None


def user_role(user_id: str) -> Optional[str]:
    with _connect() as c:
        row = c.execute("SELECT role FROM users WHERE id = ?", (user_id,)).fetchone()
    return row[0] if row else None


def promote_user_to_admin(user_id: str) -> bool:
    """Promote one existing user; intentionally exposed only to the local CLI."""
    with _connect() as c:
        result = c.execute("UPDATE users SET role = 'admin' WHERE id = ?", (user_id,))
    return result.rowcount == 1


def admin_stats() -> dict:
    with _connect() as c:
        total_users = c.execute("SELECT COUNT(*) FROM users").fetchone()[0]
        total_reports = c.execute("SELECT COUNT(*) FROM reports").fetchone()[0]
    return {"total_users": total_users, "total_reports": total_reports}


def admin_users(page: int, page_size: int, search: Optional[str]) -> tuple[list[dict], int]:
    where = ""
    params: list[object] = []
    if search:
        where = "WHERE name LIKE ? COLLATE NOCASE OR email LIKE ? COLLATE NOCASE"
        term = f"%{search}%"
        params.extend((term, term))
    with _connect() as c:
        total = c.execute(f"SELECT COUNT(*) FROM users {where}", params).fetchone()[0]
        rows = c.execute(
            "SELECT u.id, u.name, u.email, u.role, u.created_at, "
            "(SELECT COUNT(*) FROM reports r WHERE r.user_id = u.id) AS report_count "
            f"FROM users u {where} ORDER BY u.created_at DESC, u.id LIMIT ? OFFSET ?",
            [*params, page_size, (page - 1) * page_size],
        ).fetchall()
    users = [dict(zip(("id", "name", "email", "role", "created_at", "report_count"), row)) for row in rows]
    return users, total


def create_session(session_id: str, user_id: str, token_hash: str,
                   created_at: str, expires_at: str) -> None:
    with _connect() as c:
        c.execute("DELETE FROM sessions WHERE expires_at <= ?", (_now(),))
        c.execute("INSERT INTO sessions (id, user_id, token_hash, created_at, expires_at) VALUES (?, ?, ?, ?, ?)",
                  (session_id, user_id, token_hash, created_at, expires_at))


def session_by_token_hash(token_hash: str) -> Optional[dict]:
    with _connect() as c:
        row = c.execute(
            "SELECT s.id, s.user_id, s.expires_at, u.name, u.email, u.created_at, u.role "
            "FROM sessions s JOIN users u ON u.id = s.user_id WHERE s.token_hash = ?", (token_hash,)
        ).fetchone()
        if not row:
            return None
        try:
            expires_at = datetime.fromisoformat(row[2])
            if expires_at.tzinfo is None:
                expires_at = expires_at.replace(tzinfo=timezone.utc)
        except ValueError:
            expires_at = datetime.min.replace(tzinfo=timezone.utc)
        if expires_at <= datetime.now(timezone.utc):
            c.execute("DELETE FROM sessions WHERE id = ?", (row[0],))
            return None
    return {"session_id": row[0], "user_id": row[1], "expires_at": row[2],
            "name": row[3], "email": row[4], "created_at": row[5], "role": row[6]}


def delete_session_by_token_hash(token_hash: str) -> None:
    with _connect() as c:
        c.execute("DELETE FROM sessions WHERE token_hash = ?", (token_hash,))


def create_csrf_token(token_hash: str, session_id: Optional[str], created_at: str, expires_at: str) -> None:
    with _connect() as c:
        c.execute("DELETE FROM csrf_tokens WHERE expires_at <= ?", (_now(),))
        c.execute("INSERT INTO csrf_tokens (token_hash, session_id, created_at, expires_at) VALUES (?, ?, ?, ?)",
                  (token_hash, session_id, created_at, expires_at))


def valid_csrf_token(token_hash: str, session_id: Optional[str]) -> bool:
    with _connect() as c:
        row = c.execute("SELECT session_id, expires_at FROM csrf_tokens WHERE token_hash = ?", (token_hash,)).fetchone()
        if not row:
            return False
        try:
            expires_at = datetime.fromisoformat(row[1])
            if expires_at.tzinfo is None:
                expires_at = expires_at.replace(tzinfo=timezone.utc)
        except ValueError:
            expires_at = datetime.min.replace(tzinfo=timezone.utc)
        if expires_at <= datetime.now(timezone.utc):
            c.execute("DELETE FROM csrf_tokens WHERE token_hash = ?", (token_hash,))
            return False
        return row[0] == session_id


def save_report(job: JobStatus, user_id: str) -> None:
    with _connect() as c:
        c.execute(
            "INSERT INTO reports (job_id, ticker, created_at, reliability_score, written_by, payload, user_id) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            (job.job_id, job.ticker, job.created_at,
             job.reliability.score if job.reliability else None,
             job.memo.written_by if job.memo else None,
             job.model_dump_json(), user_id),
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


def load_report_for_user(job_id: str, user_id: str) -> Optional[JobStatus]:
    with _connect() as c:
        row = c.execute("SELECT payload FROM reports WHERE job_id = ? AND user_id = ?",
                        (job_id, user_id)).fetchone()
    return JobStatus.model_validate_json(row[0]) if row else None


def history(user_id: str, limit: int = 15) -> List[HistoryItem]:
    with _connect() as c:
        rows = c.execute(
            "SELECT job_id, ticker, created_at, reliability_score, written_by "
            "FROM reports WHERE user_id = ? ORDER BY created_at DESC LIMIT ?", (user_id, limit)).fetchall()
    return [HistoryItem(job_id=r[0], ticker=r[1], created_at=r[2], score=r[3], written_by=r[4]) for r in rows]
def watchlist(user_id: str) -> List[str]:
    with _connect() as c:
        rows = c.execute("SELECT ticker FROM watchlist WHERE user_id = ? ORDER BY added_at", (user_id,)).fetchall()
    return [r[0] for r in rows]


def watch_add(user_id: str, ticker: str) -> None:
    with _connect() as c:
        c.execute("INSERT OR IGNORE INTO watchlist VALUES (?, ?, ?)", (user_id, ticker, _now()))


def watch_remove(user_id: str, ticker: str) -> None:
    with _connect() as c:
        c.execute("DELETE FROM watchlist WHERE user_id = ? AND ticker = ?", (user_id, ticker))


def add_assistant_message(
    user_id: str,
    job_id: str,
    role: str,
    content: str,
) -> None:
    """Persist one assistant conversation message."""
    with _connect() as c:
        c.execute(
            """
            INSERT INTO assistant_messages
                (user_id, job_id, role, content, created_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            (user_id, job_id, role, content, _now()),
        )

def add_assistant_exchange(
    user_id: str,
    job_id: str,
    question: str,
    answer: str,
) -> None:
    """Save both messages in one transaction."""
    now = _now()

    with _connect() as c:
        c.executemany(
            """
            INSERT INTO assistant_messages
                (user_id, job_id, role, content, created_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            [
                (user_id, job_id, "user", question, now),
                (user_id, job_id, "assistant", answer, now),
            ],
        )


def assistant_history(
    user_id: str,
    job_id: str,
    limit: int = 40,
) -> list[dict]:
    """Return recent conversation messages in chronological order."""

    limit = max(1, min(int(limit), 100))

    with _connect() as c:
        rows = c.execute(
            """
            SELECT role, content, created_at
            FROM assistant_messages
            WHERE user_id = ? AND job_id = ?
            ORDER BY id DESC
            LIMIT ?
            """,
            (user_id, job_id, limit),
        ).fetchall()

    rows.reverse()

    return [
        {"role": row[0], "content": row[1], "created_at": row[2]}
        for row in rows
    ]