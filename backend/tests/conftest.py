"""Tests never touch the network: data sources and the LLM are replaced with fakes."""
from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient

from app import auth, jobs, main, markets
from app.config import settings
from app.schemas import AgentResult, Source


def now():
    return datetime.now(timezone.utc).isoformat()


def market(change=10.0, ok=True):
    if not ok:
        return AgentResult(agent="market", ok=False, errors=["No price data found."])
    return AgentResult(agent="market", sources=[Source(name="Yahoo Finance (yfinance)", data_as_of=now())],
                       summary={"currency": "USD", "last_close": 100.0, "change_6m_pct": change, "high_6m": 120.0,
                                "low_6m": 80.0, "volatility_annual_pct": 20.0, "trend": "above 50-day average",
                                "history": [{"date": "2026-01-01", "close": 100.0}]})


def news(tone="neutral", ok=True):
    if not ok:
        return AgentResult(agent="news", ok=False, errors=["No recent news found."])
    return AgentResult(agent="news", sources=[Source(name="Reuters", data_as_of=now())],
                       summary={"overall_tone": tone, "tally": {"positive": 0, "neutral": 1, "negative": 0},
                                "headlines": [{"title": "Company holds event", "url": None,
                                               "published": now(), "sentiment": "neutral"}]})


def macro(ok=True):
    if not ok:
        return AgentResult(agent="macro", ok=False, errors=["FRED unavailable."])
    return AgentResult(agent="macro", sources=[Source(name="FRED: UNRATE", data_as_of=now())],
                       summary={"UNRATE": {"label": "Unemployment rate (%)", "latest": 4.0,
                                           "date": "2026-10-01", "year_ago": 4.1}})


def fundamentals(status="ok"):
    """status: "ok" (all fields), "partial" (one missing) or "failed" (Yahoo timed out)."""
    fields = {"market_cap": 3_000_000_000_000, "trailing_pe": 31.2, "sector": "Technology"}
    if status == "failed":
        return AgentResult(agent="fundamentals", ok=False, status="timeout",
                           errors=["Yahoo Finance did not answer within 8 seconds (2 attempts)."],
                           summary={"reason": "timeout", "fields": {}, "missing": ["market_cap", "trailing_pe"],
                                    "rejected": [], "attempts": 2, "elapsed_ms": 16000})
    missing = ["forward_pe"] if status == "partial" else []
    return AgentResult(agent="fundamentals", status="partial" if status == "partial" else "success",
                       sources=[Source(name="Yahoo Finance (yfinance)", data_as_of=now())],
                       summary={"reason": None, "fields": fields, "missing": missing, "rejected": [],
                                "attempts": 1, "elapsed_ms": 120})


@pytest.fixture(autouse=True)
def isolate(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "database_path", str(tmp_path / "test.db"))
    for key in ("groq_api_key", "anthropic_api_key", "fred_api_key", "finnhub_api_key"):
        monkeypatch.setattr(settings, key, "")
    jobs.clear()
    markets.clear()
    main._hits.clear()
    auth._auth_hits.clear()


@pytest.fixture
def fake_agents(monkeypatch):
    from app import graph as graph_module

    fakes = {"market": market(), "news": news(), "macro": macro(), "fundamentals": fundamentals()}
    built = {}
    monkeypatch.setattr(graph_module, "run_market", lambda t: fakes["market"])
    monkeypatch.setattr(graph_module, "run_news", lambda t: fakes["news"])
    monkeypatch.setattr(graph_module, "run_macro", lambda t: fakes["macro"])
    monkeypatch.setattr(graph_module, "run_fundamentals", lambda t: fakes["fundamentals"])
    built = graph_module.build_graph()
    monkeypatch.setattr(main, "graph", built)
    return fakes


@pytest.fixture
def client():
    with TestClient(main.app) as c:
        csrf = c.get("/api/auth/csrf").json()["csrf_token"]
        registered = c.post("/api/auth/signup", json={"name": "Test User", "email": "test@example.com",
                                                       "password": "correct horse battery staple"},
                            headers={"X-CSRF-Token": csrf})
        assert registered.status_code == 201
        c.headers.update({"X-CSRF-Token": c.get("/api/auth/csrf").json()["csrf_token"]})
        yield c


@pytest.fixture
def unauthenticated_client():
    with TestClient(main.app) as c:
        yield c
