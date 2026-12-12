import json

from app import admin_cli, database
from app.config import settings
from app.schemas import JobStatus, Memo


def promote_client(client):
    user = client.get("/api/auth/me").json()
    assert database.promote_user_to_admin(user["id"])
    return user


def add_report(job_id, owner_id, summary="private memo marker"):
    memo = Memo(market_overview="Market evidence", news_summary="News evidence",
                economic_context="Economic evidence", final_summary=summary, risks=[])
    job = JobStatus(job_id=job_id, ticker="AAPL", stage="memo_ready", memo=memo)
    database.save_report(job, owner_id)


def test_admin_endpoints_require_session_and_admin_role(client, unauthenticated_client):
    assert unauthenticated_client.get("/api/admin/stats").status_code == 401
    assert unauthenticated_client.get("/api/admin/users").status_code == 401
    assert client.get("/api/admin/stats").status_code == 403
    assert client.get("/api/admin/users").status_code == 403

    promote_client(client)
    assert client.get("/api/admin/stats").status_code == 200
    assert client.get("/api/admin/users").status_code == 200


def test_public_signup_ignores_requested_role_and_no_self_promotion_route(client, unauthenticated_client):
    assert client.get("/api/auth/me").json()["role"] == "user"
    csrf = unauthenticated_client.get("/api/auth/csrf").json()["csrf_token"]
    response = unauthenticated_client.post(
        "/api/auth/signup",
        json={"name": "Attempted Admin", "email": "attempt@example.com",
              "password": "correct horse battery staple", "role": "admin"},
        headers={"X-CSRF-Token": csrf},
    )
    assert response.status_code == 201
    assert response.json()["role"] == "user"
    assert database.user_role(response.json()["id"]) == "user"

    self_promotion = client.patch("/api/auth/me", json={"role": "admin"})
    assert self_promotion.status_code == 405
    assert database.user_role(client.get("/api/auth/me").json()["id"]) == "user"


def test_admin_stats_user_search_pagination_and_secret_exclusion(client):
    admin = promote_client(client)
    for index in range(12):
        name = "Needle Account" if index == 4 else f"Directory User {index:02d}"
        email = "needle@example.com" if index == 4 else f"directory{index:02d}@example.com"
        database.create_user(f"user-{index:02d}", name, email, f"test-only-password-hash-{index}",
                             f"2026-01-{index + 1:02d}T00:00:00+00:00")

    add_report("admin-report", admin["id"], "private memo marker")
    add_report("user-report-1", "user-04")
    add_report("user-report-2", "user-04")

    stats = client.get("/api/admin/stats")
    assert stats.status_code == 200
    assert stats.json() == {"total_users": 13, "total_reports": 3}

    first = client.get("/api/admin/users?page=1&page_size=10")
    second = client.get("/api/admin/users?page=2&page_size=10")
    assert first.status_code == second.status_code == 200
    assert first.json()["total"] == 13 and first.json()["total_pages"] == 2
    assert len(first.json()["users"]) == 10 and len(second.json()["users"]) == 3
    first_ids = {item["id"] for item in first.json()["users"]}
    second_ids = {item["id"] for item in second.json()["users"]}
    assert first_ids.isdisjoint(second_ids)

    found = client.get("/api/admin/users", params={"search": "NEEDLE", "page_size": 10})
    assert found.status_code == 200
    assert found.json()["total"] == 1
    assert found.json()["users"][0]["email"] == "needle@example.com"
    assert found.json()["users"][0]["report_count"] == 2
    assert found.json()["users"][0]["role"] == "user"
    admin_row = client.get("/api/admin/users", params={"search": "test@example.com"}).json()["users"][0]
    assert admin_row["role"] == "admin" and admin_row["report_count"] == 1

    injection = client.get("/api/admin/users", params={"search": "%' OR 1=1 --"})
    assert injection.status_code == 200
    assert injection.json()["total"] == 0
    assert client.get("/api/admin/users?page=0").status_code == 422
    assert client.get("/api/admin/users?page_size=101").status_code == 422
    assert client.get("/api/admin/users", params={"search": "x" * 101}).status_code == 422

    response_text = json.dumps({"stats": stats.json(), "users": first.json(), "search": found.json()})
    assert "password_hash" not in response_text
    assert "test-only-password-hash" not in response_text
    assert "private memo marker" not in response_text
    assert "csrf_token" not in response_text
    assert "token_hash" not in response_text
    assert client.cookies.get(settings.session_cookie_name) not in response_text
    assert client.headers["X-CSRF-Token"] not in response_text


def test_admin_bootstrap_requires_an_existing_account(client, capsys):
    user = client.get("/api/auth/me").json()
    assert database.user_role(user["id"]) == "user"
    assert admin_cli.main(["missing@example.com"]) == 1
    assert database.user_role(user["id"]) == "user"
    assert database.admin_stats()["total_users"] == 1

    assert admin_cli.main(["TEST@example.com"]) == 0
    assert database.user_role(user["id"]) == "admin"
    assert "Promoted existing account test@example.com to admin." in capsys.readouterr().out


def test_existing_users_receive_user_role_in_repeatable_migration(tmp_path, monkeypatch):
    import sqlite3

    path = tmp_path / "users-before-roles.sqlite"
    monkeypatch.setattr(settings, "database_path", str(path))
    with sqlite3.connect(path) as conn:
        conn.execute("CREATE TABLE users (id TEXT PRIMARY KEY, name TEXT NOT NULL, email TEXT NOT NULL UNIQUE, "
                     "password_hash TEXT NOT NULL, created_at TEXT NOT NULL)")
        conn.execute("INSERT INTO users VALUES (?, ?, ?, ?, ?)",
                     ("existing", "Existing User", "existing@example.com", "hash", "2026-01-01T00:00:00+00:00"))

    database.init_db()
    database.init_db()
    assert database.user_role("existing") == "user"
    assert database.admin_stats()["total_users"] == 1
