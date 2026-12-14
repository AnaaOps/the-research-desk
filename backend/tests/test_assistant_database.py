
import sqlite3

import pytest

from app import database
from app.config import settings


def test_assistant_exchange_rolls_back_if_second_insert_fails(tmp_path, monkeypatch):
    db_path = tmp_path / "assistant_test.db"
    monkeypatch.setattr(settings, "database_path", str(db_path))

    # Create a minimal database for this test.
    with sqlite3.connect(db_path) as conn:
        conn.executescript("""
            PRAGMA foreign_keys = ON;

            CREATE TABLE users (
                id TEXT PRIMARY KEY
            );

            CREATE TABLE reports (
                job_id TEXT PRIMARY KEY
            );

            CREATE TABLE assistant_messages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id TEXT NOT NULL REFERENCES users(id),
                job_id TEXT NOT NULL REFERENCES reports(job_id),
                role TEXT NOT NULL CHECK(role IN ('user', 'assistant')),
                content TEXT NOT NULL,
                created_at TEXT NOT NULL
            );

            INSERT INTO users (id) VALUES ('user-1');
            INSERT INTO reports (job_id) VALUES ('job-1');

            CREATE TRIGGER fail_assistant_insert
            BEFORE INSERT ON assistant_messages
            WHEN NEW.role = 'assistant'
            BEGIN
                SELECT RAISE(ABORT, 'Simulated assistant insert failure');
            END;
        """)

    # The second insert will fail.
    with pytest.raises(sqlite3.IntegrityError):
        database.add_assistant_exchange(
            "user-1",
            "job-1",
            "What was the price?",
            "The price was 288.06."
        )

    # Verify that the first insert was rolled back too.
    with sqlite3.connect(db_path) as conn:
        count = conn.execute(
            "SELECT COUNT(*) FROM assistant_messages"
        ).fetchone()[0]

    assert count == 0
def test_assistant_exchange_saves_both_messages(tmp_path, monkeypatch):
    db_path = tmp_path / "assistant_success.db"
    monkeypatch.setattr(settings, "database_path", str(db_path))

    with sqlite3.connect(db_path) as conn:
        conn.executescript("""
            PRAGMA foreign_keys = ON;

            CREATE TABLE users (id TEXT PRIMARY KEY);
            CREATE TABLE reports (job_id TEXT PRIMARY KEY);

            CREATE TABLE assistant_messages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id TEXT NOT NULL REFERENCES users(id),
                job_id TEXT NOT NULL REFERENCES reports(job_id),
                role TEXT NOT NULL CHECK(role IN ('user', 'assistant')),
                content TEXT NOT NULL,
                created_at TEXT NOT NULL
            );

            INSERT INTO users VALUES ('user-1');
            INSERT INTO reports VALUES ('job-1');
        """)

    database.add_assistant_exchange(
        "user-1",
        "job-1",
        "What was the price?",
        "The price was 288.06."
    )

    with sqlite3.connect(db_path) as conn:
        rows = conn.execute("""
            SELECT role, content
            FROM assistant_messages
            ORDER BY id ASC
        """).fetchall()

    assert rows == [
        ("user", "What was the price?"),
        ("assistant", "The price was 288.06.")
    ]
def test_assistant_history_isolated_by_user_and_report(tmp_path, monkeypatch):
    db_path = tmp_path / "assistant_isolation.db"
    monkeypatch.setattr(settings, "database_path", str(db_path))

    with sqlite3.connect(db_path) as conn:
        conn.executescript("""
            CREATE TABLE assistant_messages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id TEXT NOT NULL,
                job_id TEXT NOT NULL,
                role TEXT NOT NULL,
                content TEXT NOT NULL,
                created_at TEXT NOT NULL
            );

            INSERT INTO assistant_messages
                (user_id, job_id, role, content, created_at)
            VALUES
                ('user-1', 'job-1', 'user', 'User 1 question', '2026-01-01'),
                ('user-2', 'job-1', 'user', 'User 2 question', '2026-01-02'),
                ('user-1', 'job-2', 'user', 'Another report question', '2026-01-03');
        """)

    history = database.assistant_history("user-1", "job-1")

    assert len(history) == 1
    assert history[0]["content"] == "User 1 question"

def test_assistant_history_enforces_maximum_limit(tmp_path, monkeypatch):
    db_path = tmp_path / "assistant_limit.db"
    monkeypatch.setattr(settings, "database_path", str(db_path))

    with sqlite3.connect(db_path) as conn:
        conn.executescript("""
            CREATE TABLE assistant_messages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id TEXT NOT NULL,
                job_id TEXT NOT NULL,
                role TEXT NOT NULL,
                content TEXT NOT NULL,
                created_at TEXT NOT NULL
            );
        """)

        conn.executemany(
            """
            INSERT INTO assistant_messages
                (user_id, job_id, role, content, created_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            [
                ("user-1", "job-1", "user", f"Question {i}", "2026-01-01")
                for i in range(150)
            ],
        )

    history = database.assistant_history("user-1", "job-1", limit=1000)

    assert len(history) == 100
    assert history[0]["content"] == "Question 50"
    assert history[-1]["content"] == "Question 149"