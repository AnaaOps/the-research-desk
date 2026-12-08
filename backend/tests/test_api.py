from app import jobs

from .conftest import market


def run(client, ticker="AAPL"):
    job = client.post("/api/research", json={"ticker": ticker}).json()
    return client.get(f"/api/research/{job['job_id']}").json()


def test_health(client):
    assert client.get("/api/health").json()["status"] == "ok"


def test_full_research_flow(client, fake_agents):
    job = run(client)
    assert job["stage"] == "memo_ready"
    assert set(job["agents"].values()) == {"done"}
    assert job["memo"]["written_by"] == "template"
    assert job["reliability"]["score"] > 80
    assert len(job["sources"]) == 3


def test_invalid_ticker(client):
    assert client.post("/api/research", json={"ticker": "bad ticker!"}).status_code == 422


def test_unknown_job(client):
    assert client.get("/api/research/nope").status_code == 404


def test_failed_agent_does_not_crash_job(client, fake_agents):
    fake_agents["market"] = market(ok=False)
    job = run(client)
    assert job["stage"] == "memo_ready"
    assert job["agents"]["market"] == "failed"
    assert job["reliability"]["score"] <= 74
    assert "unavailable" in job["memo"]["market_overview"]


def test_history_download_and_restart(client, fake_agents):
    job = run(client)
    assert client.get("/api/history").json()[0]["job_id"] == job["job_id"]
    md = client.get(f"/api/research/{job['job_id']}/memo.md")
    assert md.status_code == 200 and "Research memo: AAPL" in md.text
    jobs.clear()   # simulate a server restart: the report must come back from SQLite
    assert client.get(f"/api/research/{job['job_id']}").json()["memo"] == job["memo"]


def test_repeat_request_is_cached(client, fake_agents):
    assert run(client)["job_id"] == run(client)["job_id"]


def test_rate_limit(client, fake_agents, monkeypatch):
    from app.config import settings
    monkeypatch.setattr(settings, "rate_limit_per_minute", 2)
    codes = [client.post("/api/research", json={"ticker": t}).status_code for t in ("AAA", "BBB", "CCC")]
    assert codes == [202, 202, 429]


def test_web_page_is_served(client):
    assert "The Research Desk" in client.get("/").text
