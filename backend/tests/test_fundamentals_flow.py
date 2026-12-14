"""Fundamentals through the whole graph, API and WebSocket."""
import pytest
from starlette.websockets import WebSocketDisconnect

from app import jobs
from app.agents.verifier import unsupported_numbers
from app.schemas import Memo

from .conftest import fundamentals


def run(client, ticker="AAPL"):
    job = client.post("/api/research", json={"ticker": ticker}).json()
    return client.get(f"/api/research/{job['job_id']}").json()


def test_success_trace_and_payload(client, fake_agents):
    job = run(client)
    assert job["agents"]["fundamentals"] == "done" and job["warnings"] == []
    assert job["data"]["fundamentals"]["fields"]["trailing_pe"] == 31.2
    trace = [(e["node"], e["status"]) for e in job["events"]]
    assert trace[-1] == ("job", "memo_ready") and ("fundamentals", "running") in trace and ("fundamentals", "done") in trace
    assert [e["seq"] for e in job["events"]] == list(range(1, len(job["events"]) + 1))
    assert "P/E 31.2" in job["memo"]["market_overview"]


def test_partial_fundamentals_warn_and_lower_score(client, fake_agents):
    full = run(client, "AAPL")["reliability"]
    fake_agents["fundamentals"] = fundamentals("partial")
    job = run(client, "MSFT")
    assert job["agents"]["fundamentals"] == "partial" and job["stage"] == "memo_ready"
    assert job["warnings"] == ["Fundamentals are incomplete: Yahoo Finance gave no usable value for Forward P/E."]
    assert job["reliability"]["completeness"] == 88 and job["reliability"]["score"] < full["score"]
    assert any("partial evidence" in n for n in job["reliability"]["notes"])


def test_timeout_does_not_block_other_agents_or_invent_numbers(client, fake_agents):
    fake_agents["fundamentals"] = fundamentals("failed")
    job = run(client)
    assert job["stage"] == "memo_ready"
    assert [job["agents"][k] for k in ("market", "news", "macro")] == ["done"] * 3
    assert job["agents"]["fundamentals"] == "failed"
    assert job["data"]["fundamentals"]["fields"] == {}
    assert "could not be loaded" in job["memo"]["market_overview"] and "31.2" not in job["memo"]["market_overview"]
    assert any("did not answer within 8 seconds" in e for e in job["errors"])
    assert job["reliability"]["completeness"] == 75


def test_failed_fundamentals_are_not_cached_so_retry_really_retries(client, fake_agents):
    fake_agents["fundamentals"] = fundamentals("failed")
    first = run(client)
    fake_agents["fundamentals"] = fundamentals("ok")
    second = run(client)
    assert second["job_id"] != first["job_id"] and second["agents"]["fundamentals"] == "done"
    assert run(client)["job_id"] == second["job_id"]           # a good result is cached as before


def test_agent_crash_is_contained(client, fake_agents, monkeypatch):
    from app import graph as g, main
    monkeypatch.setattr(g, "run_fundamentals", lambda t: (_ for _ in ()).throw(RuntimeError("boom")))
    monkeypatch.setattr(main, "graph", g.build_graph())
    job = run(client)
    assert job["stage"] == "memo_ready" and job["agents"]["fundamentals"] == "failed"
    assert "boom" not in str(job)


def test_markdown_download_lists_fundamentals_and_gaps(client, fake_agents):
    fake_agents["fundamentals"] = fundamentals("partial")
    job = run(client)
    md = client.get(f"/api/research/{job['job_id']}/memo.md").text
    assert "## Fundamentals" in md and "P/E ratio: 31.2" in md and "Not available: Forward P/E" in md


def test_old_reports_without_fundamentals_still_load(client):
    from app import database
    from app.schemas import JobStatus
    old = JobStatus(job_id="old1", ticker="AAPL", stage="memo_ready", agents={"market": "done"}).model_dump()
    for key in ("events", "warnings"):
        old.pop(key)                                    # as stored before this feature existed
    restored = JobStatus.model_validate(old)
    assert restored.events == [] and restored.warnings == []


def test_verifier_checks_fundamentals_numbers(fake_agents):
    res = {k: v for k, v in fake_agents.items()}
    memo = Memo(market_overview="Market cap is 3 trillion and the P/E is 31.2, but the P/E for peers is 77.4.",
                news_summary="n", economic_context="e", final_summary="f", risks=["r"])
    assert unsupported_numbers(memo, res) == ["77.4"]


def test_websocket_streams_events_then_completion(client, fake_agents):
    job = client.post("/api/research", json={"ticker": "AAPL"}).json()
    with client.websocket_connect(f"/api/ws/research/{job['job_id']}") as ws:
        msgs = []
        while True:
            m = ws.receive_json()
            msgs.append(m)
            if m["type"] == "complete":
                break
        assert ws.receive()["type"] == "websocket.close"      # the server closes after the completion message
        events = [m for m in msgs if m["type"] == "event"]
    assert [e["seq"] for e in events] == list(range(1, len(events) + 1))
    assert events[-1]["node"] == "job" and msgs[-1]["job"]["stage"] == "memo_ready"


def test_websocket_unknown_job(client):
    with pytest.raises(WebSocketDisconnect) as e:
        with client.websocket_connect("/api/ws/research/nope"):
            pass
    assert e.value.code == 4404
