from app import jobs
from concurrent.futures import ThreadPoolExecutor
from threading import Lock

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
    assert len(job["sources"]) == 4
    assert {"job_id", "ticker", "stage", "created_at", "agents", "memo", "reliability",
            "verification", "data", "sources", "errors"}.issubset(job)
    assert job["market_status"] == "success"


def test_invalid_ticker(client):
    assert client.post("/api/research", json={"ticker": "bad ticker!"}).status_code == 422


def test_unknown_job(client):
    assert client.get("/api/research/nope").status_code == 404


def test_failed_agent_does_not_crash_job(client, fake_agents):
    fake_agents["market"] = market(ok=False)
    job = run(client)
    assert job["stage"] == "memo_ready"
    assert job["agents"]["market"] == "failed"
    assert job["reliability"]["score"] <= 80
    assert "unavailable" in job["memo"]["market_overview"]


def test_market_timeout_keeps_report_and_other_agents(client, fake_agents, monkeypatch):
    from app import graph as graph_module
    from app.schemas import AgentResult

    fake_agents["market"] = AgentResult(agent="market", ok=False, status="timeout",
                                         errors=["Yahoo Finance did not respond before the timeout."])
    # Rebuild so each node captures the mocked timeout result.
    monkeypatch.setattr(graph_module, "run_market", lambda ticker: fake_agents["market"])
    graph = graph_module.build_graph()
    from app import main
    monkeypatch.setattr(main, "graph", graph)
    job = run(client, "MSFT")
    assert job["stage"] == "memo_ready"
    assert job["market_status"] == "timeout"
    assert job["agents"]["market"] == "failed"
    assert job["agents"]["news"] == job["agents"]["macro"] == "done"
    assert "unavailable" in job["memo"]["market_overview"]


def test_question1_simulated_yahoo_timeout_completes_without_market_prices(client, fake_agents, monkeypatch):
    """Test 2: a local provider fake times out; no network, credentials, or persistent config changes."""
    from app import config, graph as graph_module, main
    from app.agents import market as market_agent

    attempts = []

    class TimedOutTicker:
        def history(self, **kwargs):
            attempts.append(kwargs)
            raise TimeoutError("mock provider timeout")

    monkeypatch.setattr(market_agent.yf, "Ticker", lambda ticker: TimedOutTicker())
    monkeypatch.setattr(config.settings, "yahoo_finance_timeout_seconds", 0.01)
    monkeypatch.setattr(config.settings, "yahoo_finance_retries", 1)
    monkeypatch.setattr(config.settings, "yahoo_finance_retry_delay_seconds", 0)
    # Only Market is real here; News and Macro retain the existing deterministic fakes.
    monkeypatch.setattr(graph_module, "run_market", market_agent.run_market)
    monkeypatch.setattr(main, "graph", graph_module.build_graph())

    job = run(client, "Q1TIMEOUT")

    assert len(attempts) == 2
    assert all(item["timeout"] == 0.01 and item["raise_errors"] for item in attempts)
    assert job["market_status"] == "timeout"
    assert job["agents"]["market"] == "failed"
    assert job["agents"]["news"] == job["agents"]["macro"] == "done"
    assert job["agents"]["synthesis"] == job["agents"]["verify"] == "done"
    assert job["verification"]["status"] == "skipped"
    assert job["stage"] == "memo_ready"
    assert job["data"]["market"] == {}
    assert job["memo"]["market_overview"].startswith("Market data unavailable.")
    assert "last_close" not in job["data"]["market"]
    assert "history" not in job["data"]["market"]


def test_dev_timeout_simulation_is_gated_fresh_and_does_not_poison_cache(client, fake_agents, monkeypatch):
    from app import config, graph as graph_module, main
    from app.agents import market as market_agent

    assert client.get("/api/health").json()["dev_timeout_simulation_enabled"] is False
    rejected = client.post("/api/research", json={"ticker": "AAPL", "simulate_market_timeout": True})
    assert rejected.status_code == 403

    # Seed an ordinary cached AAPL report, then demonstrate that simulation gets a fresh job.
    normal = run(client, "AAPL")
    assert normal["market_status"] == "success"

    monkeypatch.setattr(config.settings, "environment", "development")
    monkeypatch.setattr(config.settings, "dev_simulate_yahoo_timeout", True)
    monkeypatch.setattr(config.settings, "yahoo_finance_retries", 2)
    monkeypatch.setattr(config.settings, "yahoo_finance_retry_delay_seconds", 0.25)
    backoffs = []
    monkeypatch.setattr(market_agent.time, "sleep", lambda delay: backoffs.append(delay))
    monkeypatch.setattr(market_agent.yf, "Ticker",
                        lambda _ticker: (_ for _ in ()).throw(AssertionError("simulation must not call Yahoo")))
    monkeypatch.setattr(graph_module, "run_market", market_agent.run_market)
    monkeypatch.setattr(main, "graph", graph_module.build_graph())

    assert client.get("/api/health").json()["dev_timeout_simulation_enabled"] is True
    started = client.post("/api/research", json={"ticker": "AAPL", "simulate_market_timeout": True})
    assert started.status_code == 202
    simulated = client.get(f"/api/research/{started.json()['job_id']}").json()

    assert simulated["job_id"] != normal["job_id"]
    assert backoffs == [0.25, 0.5]  # two retries after the first attempt
    assert simulated["market_status"] == "timeout"
    assert simulated["agents"]["market"] == "failed"
    assert simulated["agents"]["news"] == simulated["agents"]["macro"] == "done"
    assert simulated["agents"]["synthesis"] == simulated["agents"]["verify"] == "done"
    assert simulated["stage"] == "memo_ready"
    assert simulated["data"]["market"] == {}
    assert simulated["memo"]["market_overview"].startswith("Market data unavailable.")

    # A normal request still resolves to the pre-existing real report, not the demo result.
    cached = client.post("/api/research", json={"ticker": "AAPL"}).json()
    assert cached["job_id"] == normal["job_id"]


def test_dev_timeout_simulation_cannot_be_enabled_outside_development(client, monkeypatch):
    from app import config

    monkeypatch.setattr(config.settings, "environment", "production")
    monkeypatch.setattr(config.settings, "dev_simulate_yahoo_timeout", True)
    assert client.get("/api/health").json()["dev_timeout_simulation_enabled"] is False
    assert client.post("/api/research", json={"ticker": "AAPL", "simulate_market_timeout": True}).status_code == 403


def test_partial_market_report_keeps_available_price(client, fake_agents, monkeypatch):
    from app import graph as graph_module, main
    from app.schemas import AgentResult

    fake_agents["market"] = AgentResult(agent="market", ok=True, status="partial",
                                         summary={"last_close": 123.45, "unavailable_fields": ["currency"]})
    monkeypatch.setattr(graph_module, "run_market", lambda ticker: fake_agents["market"])
    monkeypatch.setattr(main, "graph", graph_module.build_graph())
    job = run(client, "NVDA")
    assert job["stage"] == "memo_ready" and job["market_status"] == "partial"
    assert job["data"]["market"]["last_close"] == 123.45
    assert "123.45" in job["memo"]["market_overview"]


def test_concurrent_research_jobs_isolate_ticker_timeout_and_success(client, fake_agents, monkeypatch):
    from app import config, graph as graph_module, main
    from app.agents import market as market_agent
    from .test_market_fault_tolerance import FakeTicker, history

    monkeypatch.setattr(config.settings, "yahoo_finance_retries", 0)
    monkeypatch.setattr(config.settings, "yahoo_finance_retry_delay_seconds", 0)
    monkeypatch.setattr(graph_module, "run_market", market_agent.run_market)
    monkeypatch.setattr(main, "graph", graph_module.build_graph())

    def ticker_factory(ticker):
        if ticker == "TMO":
            return FakeTicker(ticker, {ticker: TimeoutError("mock timeout")})
        return FakeTicker(ticker, {ticker: history()})

    monkeypatch.setattr(market_agent.yf, "Ticker", ticker_factory)
    user_id = client.get("/api/auth/me").json()["id"]
    failed = jobs.create_job("TMO", user_id)
    passed = jobs.create_job("OKAY", user_id)
    with ThreadPoolExecutor(max_workers=2) as pool:
        list(pool.map(lambda pair: main._run(pair[0], pair[1], user_id),
                      [(failed.job_id, failed.ticker), (passed.job_id, passed.ticker)]))

    timeout_report = jobs.get_job(failed.job_id)
    success_report = jobs.get_job(passed.job_id)
    assert timeout_report.stage == success_report.stage == "memo_ready"
    assert timeout_report.market_status == "timeout"
    assert success_report.market_status == "success"
    assert timeout_report.data["market"] == {}
    assert success_report.data["market"]["last_close"] == 230
    assert timeout_report.ticker == "TMO" and success_report.ticker == "OKAY"


def test_same_ticker_separate_jobs_keep_their_market_results(client, fake_agents, monkeypatch):
    from app import config, graph as graph_module, main
    from app.agents import market as market_agent
    from .test_market_fault_tolerance import FakeTicker, history

    monkeypatch.setattr(config.settings, "cache_ttl_seconds", 0)
    monkeypatch.setattr(config.settings, "yahoo_finance_retries", 0)
    monkeypatch.setattr(config.settings, "yahoo_finance_retry_delay_seconds", 0)
    monkeypatch.setattr(graph_module, "run_market", market_agent.run_market)
    monkeypatch.setattr(main, "graph", graph_module.build_graph())
    bases = iter((230, 430))
    factory_lock = Lock()

    def ticker_factory(ticker):
        with factory_lock:
            base = next(bases)
        frame = history()
        delta = base - 230
        for column in ("Open", "High", "Low", "Close"):
            frame[column] = frame[column] + delta
        return FakeTicker(ticker, {ticker: frame})

    monkeypatch.setattr(market_agent.yf, "Ticker", ticker_factory)
    first = client.post("/api/research", json={"ticker": "AAPL"}).json()
    second = client.post("/api/research", json={"ticker": "AAPL"}).json()
    first_report = client.get(f"/api/research/{first['job_id']}").json()
    second_report = client.get(f"/api/research/{second['job_id']}").json()
    assert first["job_id"] != second["job_id"]
    assert first_report["data"]["market"]["last_close"] == 230
    assert second_report["data"]["market"]["last_close"] == 430
    assert first_report["ticker"] == second_report["ticker"] == "AAPL"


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
