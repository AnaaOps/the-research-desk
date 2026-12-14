from types import SimpleNamespace

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app import assistant, assistant_routes, auth, database, jobs

USER = SimpleNamespace(id="user-1")


def report(stage="memo_ready"):
    return SimpleNamespace(ticker="TST", stage=stage, data={"market": {"last_close": 288.06}},
                           memo=None, reliability=None, errors=[])


@pytest.fixture
def api(monkeypatch: pytest.MonkeyPatch):
    app = FastAPI()
    app.include_router(assistant_routes.router)
    app.dependency_overrides[auth.get_current_user] = lambda: USER
    app.dependency_overrides[auth.require_authenticated_csrf] = lambda: USER
    state = SimpleNamespace(saved=[], asked=[], report=report())
    monkeypatch.setattr(jobs, "get_job_for_user",
                        lambda job_id, uid: state.report if (job_id, uid) == ("job-1", "user-1") else None)
    monkeypatch.setattr(database, "assistant_history", lambda uid, jid, limit=40: [{"role": "user", "content": "hi"}])
    monkeypatch.setattr(
    database,
    "add_assistant_exchange",
    lambda uid, jid, question, answer: state.saved.extend([
        ("user", question),
        ("assistant", answer),
    ]),
)
    monkeypatch.setattr(assistant, "allow_request", lambda key, limit=10: True)

    def fake_ask(question, context, history=None):
        state.asked.append((question, context, history))
        return {"answer": "The close was 288.06.", "available": True, "warning": None}
    monkeypatch.setattr(assistant, "ask", fake_ask)
    state.client = TestClient(app)
    state.app = app
    state.monkeypatch = monkeypatch
    return state


def post(api, job_id="job-1", question="What was the close?"):
    return api.client.post(f"/api/research/{job_id}/assistant", json={"question": question})


def test_answer_uses_the_report_and_is_saved_in_order(api: SimpleNamespace):
    r = post(api)
    assert r.status_code == 200 and r.json()["answer"] == "The close was 288.06."
    question, context, history = api.asked[0]
    assert question == "What was the close?" and "288.06" in context and history[0]["content"] == "hi"
    assert api.saved == [("user", "What was the close?"), ("assistant", "The close was 288.06.")]


def test_someone_elses_or_unknown_report_is_404(api: SimpleNamespace):
    assert post(api, job_id="not-mine").status_code == 404
    assert api.asked == []


def test_unfinished_report_is_409(api: SimpleNamespace):
    api.report = report(stage="collecting")
    assert post(api).status_code == 409 and api.asked == []


def test_blank_or_missing_question_is_rejected(api: SimpleNamespace):
    assert post(api, question="   ").status_code == 422
    assert api.client.post("/api/research/job-1/assistant", json={}).status_code == 422
    assert api.asked == []


def test_rate_limit_returns_429_and_skips_the_model(api: SimpleNamespace):
    api.monkeypatch.setattr(assistant, "allow_request", lambda key, limit=10: False)
    assert post(api).status_code == 429 and api.asked == []


def test_failed_answers_are_not_saved(api: SimpleNamespace):
    api.monkeypatch.setattr(assistant, "ask", lambda q, c, h=None: {
        "answer": "Sorry, try later.", "available": False, "warning": None})
    r = post(api)
    assert r.status_code == 200 and r.json()["available"] is False and api.saved == []


def test_history_endpoint_returns_the_saved_chat(api: SimpleNamespace):
    r = api.client.get("/api/research/job-1/assistant")
    assert r.status_code == 200 and r.json()[0]["content"] == "hi"
    assert api.client.get("/api/research/not-mine/assistant").status_code == 404


def test_login_is_required():
    app = FastAPI()
    app.include_router(assistant_routes.router)
    client = TestClient(app)
    assert client.post("/api/research/job-1/assistant", json={"question": "hi"}).status_code in (401, 403)
    assert client.get("/api/research/job-1/assistant").status_code in (401, 403)

def test_assistant_endpoints_disable_caching(api):
    post_response = post(api)

    get_response = api.client.get("/api/research/job-1/assistant")

    for response in (post_response, get_response):
        assert response.headers["cache-control"] == "private, no-store, max-age=0"
        assert response.headers["pragma"] == "no-cache"

def test_history_endpoint_checks_report_ownership(api):
    response = api.client.get("/api/research/not-mine/assistant")

    assert response.status_code == 404
    