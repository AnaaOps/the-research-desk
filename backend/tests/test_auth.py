import hashlib
import sqlite3

from argon2 import PasswordHasher

from app import database, jobs
from app.config import settings


PASSWORD = "correct horse battery staple"


def csrf_headers(client):
    token = client.get("/api/auth/csrf").json()["csrf_token"]
    return {"X-CSRF-Token": token}


def signup(client, email="person@example.com", password=PASSWORD, name="Research User", headers=None):
    request_headers = headers or csrf_headers(client)
    return client.post("/api/auth/signup", json={"name": name, "email": email, "password": password},
                       headers=request_headers)


def test_successful_signup_normalizes_email_and_hashes_password(unauthenticated_client):
    response = signup(unauthenticated_client, email="  Person@Example.COM ")
    assert response.status_code == 201
    assert response.json()["email"] == "person@example.com"
    assert "password_hash" not in response.json()

    user = database.user_by_email("person@example.com")
    assert user["password_hash"] != PASSWORD
    assert PasswordHasher().verify(user["password_hash"], PASSWORD)
    raw_session_token = unauthenticated_client.cookies.get(settings.session_cookie_name)
    session_hash = hashlib.sha256(raw_session_token.encode()).hexdigest()
    assert database.session_by_token_hash(session_hash)["user_id"] == user["id"]
    with sqlite3.connect(settings.database_path) as conn:
        stored_token_hash = conn.execute("SELECT token_hash FROM sessions").fetchone()[0]
    assert stored_token_hash == session_hash and stored_token_hash != raw_session_token
    cookie = response.headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=lax" in cookie
    assert "max-age=" in cookie and "expires=" in cookie


def test_duplicate_email_is_case_insensitive(unauthenticated_client):
    assert signup(unauthenticated_client).status_code == 201
    duplicate = signup(unauthenticated_client, email="PERSON@EXAMPLE.COM")
    assert duplicate.status_code == 409


def test_signup_validates_name_email_and_password(unauthenticated_client):
    headers = csrf_headers(unauthenticated_client)
    short_password = unauthenticated_client.post(
        "/api/auth/signup", json={"name": "User", "email": "user@example.com", "password": "short"},
        headers=headers,
    )
    assert short_password.status_code == 422
    invalid_email = unauthenticated_client.post(
        "/api/auth/signup", json={"name": "User", "email": "invalid", "password": PASSWORD}, headers=headers,
    )
    assert invalid_email.status_code == 422


def test_successful_login(unauthenticated_client):
    assert signup(unauthenticated_client).status_code == 201
    unauthenticated_client.cookies.clear()
    response = unauthenticated_client.post(
        "/api/auth/login", json={"email": "PERSON@example.com", "password": PASSWORD},
        headers=csrf_headers(unauthenticated_client),
    )
    assert response.status_code == 200
    assert response.json()["email"] == "person@example.com"
    assert unauthenticated_client.get("/api/auth/me").status_code == 200


def test_invalid_password_and_unknown_email_have_generic_login_errors(unauthenticated_client):
    assert signup(unauthenticated_client).status_code == 201
    unauthenticated_client.cookies.clear()
    headers = csrf_headers(unauthenticated_client)
    wrong_password = unauthenticated_client.post(
        "/api/auth/login", json={"email": "person@example.com", "password": "wrong password"}, headers=headers,
    )
    unknown_email = unauthenticated_client.post(
        "/api/auth/login", json={"email": "other@example.com", "password": "wrong password"}, headers=headers,
    )
    assert wrong_password.status_code == unknown_email.status_code == 401
    assert wrong_password.json() == unknown_email.json()


def test_current_user_endpoint(unauthenticated_client):
    response = signup(unauthenticated_client, email="me@example.com", name="Me")
    assert response.status_code == 201
    current = unauthenticated_client.get("/api/auth/me")
    assert current.status_code == 200
    assert current.json()["id"] == response.json()["id"]
    unauthenticated_client.cookies.clear()
    assert unauthenticated_client.get("/api/auth/me").status_code == 401


def test_logout_invalidates_session(unauthenticated_client):
    assert signup(unauthenticated_client).status_code == 201
    token = unauthenticated_client.cookies.get(settings.session_cookie_name)
    response = unauthenticated_client.post("/api/auth/logout", headers=csrf_headers(unauthenticated_client))
    assert response.status_code == 204
    assert unauthenticated_client.get("/api/auth/me").status_code == 401
    assert database.session_by_token_hash(hashlib.sha256(token.encode()).hexdigest()) is None
    # Even replaying the old cookie cannot restore the revoked session.
    unauthenticated_client.cookies.set(settings.session_cookie_name, token)
    assert unauthenticated_client.get("/api/auth/me").status_code == 401


def test_expired_session_is_rejected_and_removed(unauthenticated_client):
    assert signup(unauthenticated_client).status_code == 201
    token = unauthenticated_client.cookies.get(settings.session_cookie_name)
    token_hash = hashlib.sha256(token.encode()).hexdigest()
    with sqlite3.connect(settings.database_path) as conn:
        conn.execute("UPDATE sessions SET expires_at = ? WHERE token_hash = ?", ("2000-01-01T00:00:00+00:00", token_hash))
    assert unauthenticated_client.get("/api/auth/me").status_code == 401
    with sqlite3.connect(settings.database_path) as conn:
        assert conn.execute("SELECT 1 FROM sessions WHERE token_hash = ?", (token_hash,)).fetchone() is None


def test_csrf_is_required_for_signup_login_logout_and_research(client, unauthenticated_client):
    missing_signup_token = unauthenticated_client.post(
        "/api/auth/signup", json={"name": "User", "email": "user@example.com", "password": PASSWORD},
    )
    assert missing_signup_token.status_code == 403
    assert unauthenticated_client.post(
        "/api/auth/login", json={"email": "person@example.com", "password": PASSWORD},
    ).status_code == 403
    assert client.post("/api/research", json={"ticker": "AAPL"}, headers={"X-CSRF-Token": "invalid"}).status_code == 403
    assert client.post("/api/auth/logout", headers={"X-CSRF-Token": "invalid"}).status_code == 403


def test_signup_and_login_rate_limits(unauthenticated_client, monkeypatch):
    monkeypatch.setattr(settings, "auth_rate_limit_per_minute", 2)
    statuses = []
    for index in range(3):
        statuses.append(signup(unauthenticated_client, email=f"person{index}@example.com").status_code)
    assert statuses == [201, 201, 429]

    unauthenticated_client.cookies.clear()
    # Signup and login use separate rate-limit buckets.
    from app import auth
    auth._auth_hits.clear()
    assert unauthenticated_client.post(
        "/api/auth/login", json={"email": "absent@example.com", "password": PASSWORD},
        headers=csrf_headers(unauthenticated_client),
    ).status_code == 401
    assert unauthenticated_client.post(
        "/api/auth/login", json={"email": "absent@example.com", "password": PASSWORD},
        headers=csrf_headers(unauthenticated_client),
    ).status_code == 401
    limited = unauthenticated_client.post(
        "/api/auth/login", json={"email": "absent@example.com", "password": PASSWORD},
        headers=csrf_headers(unauthenticated_client),
    )
    assert limited.status_code == 429


def test_auth_cookie_is_secure_in_production(unauthenticated_client, monkeypatch):
    monkeypatch.setattr(settings, "environment", "production")
    response = signup(unauthenticated_client)
    assert response.status_code == 201
    assert "secure" in response.headers["set-cookie"].lower()


def test_database_migration_preserves_legacy_reports(tmp_path, monkeypatch):
    path = tmp_path / "legacy.sqlite"
    monkeypatch.setattr(settings, "database_path", str(path))
    with sqlite3.connect(path) as conn:
        conn.executescript("""
            CREATE TABLE reports (job_id TEXT PRIMARY KEY, ticker TEXT NOT NULL, created_at TEXT NOT NULL,
              reliability_score INTEGER, written_by TEXT, payload TEXT NOT NULL);
            CREATE TABLE agent_results (id INTEGER PRIMARY KEY AUTOINCREMENT,
              job_id TEXT NOT NULL REFERENCES reports(job_id) ON DELETE CASCADE,
              agent TEXT NOT NULL, status TEXT NOT NULL, summary TEXT);
            CREATE TABLE sources (id INTEGER PRIMARY KEY AUTOINCREMENT,
              job_id TEXT NOT NULL REFERENCES reports(job_id) ON DELETE CASCADE,
              name TEXT NOT NULL, url TEXT, fetched_at TEXT, data_as_of TEXT);
            INSERT INTO reports VALUES ('legacy-job', 'AAPL', '2024-01-01T00:00:00+00:00', 88, 'template', '{}');
            INSERT INTO agent_results (job_id, agent, status, summary) VALUES ('legacy-job', 'market', 'done', '{}');
            INSERT INTO sources (job_id, name) VALUES ('legacy-job', 'legacy source');
        """)

    database.init_db()
    database.init_db()  # safe to run repeatedly
    with sqlite3.connect(path) as conn:
        row = conn.execute("SELECT job_id, ticker, payload, user_id FROM reports").fetchone()
        assert row == ("legacy-job", "AAPL", "{}", None)
        assert conn.execute("SELECT COUNT(*) FROM agent_results").fetchone()[0] == 1
        assert conn.execute("SELECT COUNT(*) FROM sources").fetchone()[0] == 1


def test_legacy_reports_are_not_visible_to_new_users(client, unauthenticated_client):
    with sqlite3.connect(settings.database_path) as conn:
        conn.execute("INSERT INTO reports (job_id, ticker, created_at, reliability_score, written_by, payload) "
                     "VALUES ('legacy-job', 'AAPL', '2024-01-01T00:00:00+00:00', 88, 'template', '{}')")
    assert unauthenticated_client.get("/api/history").status_code == 401
    assert unauthenticated_client.get("/api/research/legacy-job").status_code == 401

    assert signup(unauthenticated_client, email="new@example.com").status_code == 201
    assert unauthenticated_client.get("/api/history").json() == []
    assert unauthenticated_client.get("/api/research/legacy-job").status_code == 404
    assert unauthenticated_client.get("/api/research/legacy-job/memo.md").status_code == 404


def test_anonymous_users_cannot_access_protected_research_endpoints(unauthenticated_client):
    assert unauthenticated_client.get("/api/history").status_code == 401
    assert unauthenticated_client.get("/api/research/known-job").status_code == 401
    assert unauthenticated_client.get("/api/research/known-job/memo.md").status_code == 401
    assert unauthenticated_client.post("/api/research", json={"ticker": "AAPL"}).status_code == 401


def test_user_cannot_access_another_users_reports(client, unauthenticated_client, fake_agents):
    def research(client, ticker):
        started = client.post("/api/research", json={"ticker": ticker},
                              headers=csrf_headers(client))
        assert started.status_code == 202
        report_id = started.json()["job_id"]
        assert client.get(f"/api/research/{report_id}").json()["stage"] == "memo_ready"
        return report_id

    user_a_report = research(client, "AAPL")
    assert signup(unauthenticated_client, email="other@example.com").status_code == 201
    user_b_report = research(unauthenticated_client, "MSFT")

    # Drop in-memory jobs so these checks exercise the persisted, user-scoped SQL lookup.
    jobs.clear()
    assert {item["job_id"] for item in client.get("/api/history").json()} == {user_a_report}
    assert {item["job_id"] for item in unauthenticated_client.get("/api/history").json()} == {user_b_report}
    assert client.get(f"/api/research/{user_a_report}").status_code == 200
    assert unauthenticated_client.get(f"/api/research/{user_b_report}").status_code == 200

    assert client.get(f"/api/research/{user_b_report}").status_code == 404
    assert client.get(f"/api/research/{user_b_report}/memo.md").status_code == 404
    assert unauthenticated_client.get(f"/api/research/{user_a_report}").status_code == 404
    assert unauthenticated_client.get(f"/api/research/{user_a_report}/memo.md").status_code == 404

