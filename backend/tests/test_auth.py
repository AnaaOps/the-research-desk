"""Sign up, log in, log out, and who may see what."""
import pytest
from fastapi.testclient import TestClient

from app import database, main
from app.config import settings

GOOD = {"name": "Asha Rao", "email": "asha@example.com", "password": "longenough1"}


def test_signup_logs_you_in_and_sets_safe_cookie(anon):
    r = anon.post("/api/auth/signup", json=GOOD)
    assert r.status_code == 201 and r.json() == {"id": 1, "email": "asha@example.com", "name": "Asha Rao"}
    cookie = r.headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=lax" in cookie and "secure" not in cookie
    assert anon.get("/api/auth/me").json()["email"] == "asha@example.com"
    assert "password" not in r.text


def test_cookie_is_secure_behind_https_proxy(anon):
    r = anon.post("/api/auth/signup", json=GOOD, headers={"x-forwarded-proto": "https"})
    assert "secure" in r.headers["set-cookie"].lower()


def test_password_is_stored_hashed():
    from app import auth
    database.init_db()
    user = database.create_user("a@b.co", "A", auth.hash_password("secret-pass"))
    stored = database.find_user("a@b.co")[1]
    assert user and stored.startswith("pbkdf2_sha256$") and "secret-pass" not in stored


@pytest.mark.parametrize("patch,message", [({"name": "  "}, "name"), ({"email": "nope"}, "email"),
                                           ({"email": "a@b"}, "email"), ({"password": "short"}, "8 characters"),
                                           ({"password": "        "}, "spaces")])
def test_signup_validation(anon, patch, message):
    r = anon.post("/api/auth/signup", json={**GOOD, **patch})
    assert r.status_code == 422 and message in r.json()["detail"]


def test_signup_boundaries(anon):
    assert anon.post("/api/auth/signup", json={**GOOD, "password": "12345678"}).status_code == 201     # exactly 8
    assert anon.post("/api/auth/signup", json={**GOOD, "email": "b@example.com", "password": "x" * 129}).status_code == 422
    assert anon.post("/api/auth/signup", json={**GOOD, "email": "c@example.com", "name": "n" * 61}).status_code == 422


def test_duplicate_email_is_rejected_case_insensitively(anon):
    anon.post("/api/auth/signup", json=GOOD)
    r = TestClient(main.app).post("/api/auth/signup", json={**GOOD, "email": "ASHA@Example.com"})
    assert r.status_code == 409


def test_login_logout_cycle(anon):
    anon.post("/api/auth/signup", json=GOOD)
    anon.post("/api/auth/logout")
    assert anon.get("/api/auth/me").status_code == 401
    bad = anon.post("/api/auth/login", json={"email": GOOD["email"], "password": "wrong-password"})
    unknown = anon.post("/api/auth/login", json={"email": "nobody@example.com", "password": "wrong-password"})
    assert bad.status_code == unknown.status_code == 401 and bad.json() == unknown.json()     # no email probing
    ok = anon.post("/api/auth/login", json={"email": " ASHA@example.com ", "password": GOOD["password"]})
    assert ok.status_code == 200 and anon.get("/api/auth/me").status_code == 200


def test_logout_invalidates_the_token_server_side(anon):
    anon.post("/api/auth/signup", json=GOOD)
    token = anon.cookies.get("rd_session")
    anon.post("/api/auth/logout")
    other = TestClient(main.app, cookies={"rd_session": token})
    assert other.get("/api/auth/me").status_code == 401


def test_expired_session_is_refused(anon, monkeypatch):
    monkeypatch.setattr(settings, "session_days", -1)
    anon.post("/api/auth/signup", json=GOOD)
    assert anon.get("/api/auth/me").status_code == 401


def test_login_attempts_are_rate_limited(anon, monkeypatch):
    monkeypatch.setattr(settings, "auth_rate_limit_per_minute", 3)
    codes = [anon.post("/api/auth/login", json={"email": "x@y.co", "password": "whatever1"}).status_code for _ in range(4)]
    assert codes == [401, 401, 401, 429]


@pytest.mark.parametrize("method,path", [("post", "/api/research"), ("get", "/api/research/abc"),
                                         ("get", "/api/research/abc/memo.md"), ("get", "/api/history")])
def test_research_routes_need_login(anon, method, path):
    r = getattr(anon, method)(path, **({"json": {"ticker": "AAPL"}} if method == "post" else {}))
    assert r.status_code == 401


def test_health_and_pages_stay_public(anon):
    assert anon.get("/api/health").status_code == 200


def test_history_is_private_to_each_user(client, fake_agents):
    job = client.post("/api/research", json={"ticker": "AAPL"}).json()
    assert [h["job_id"] for h in client.get("/api/history").json()] == [job["job_id"]]
    other = TestClient(main.app)
    other.post("/api/auth/signup", json=GOOD)
    assert other.get("/api/history").json() == []
    other.post("/api/research", json={"ticker": "AAPL"})        # cache hit: same report, now in their history too
    assert len(other.get("/api/history").json()) == 1


def test_websocket_requires_login(anon):
    from starlette.websockets import WebSocketDisconnect
    with pytest.raises(WebSocketDisconnect) as e:
        with anon.websocket_connect("/api/ws/research/abc"):
            pass
    assert e.value.code == 4401
