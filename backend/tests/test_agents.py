"""AI sentiment and the fact-checking loop, with a fake model."""
import json

import pytest

from app import llm
from app.agents import news as news_agent
from app.agents.verifier import unsupported_numbers
from app.config import settings
from app.schemas import Memo, Source

from .conftest import macro, market, news

RES = {"market": market(), "news": news(), "macro": macro()}


def memo(text):
    return {"market_overview": text, "news_summary": "n", "economic_context": "e", "final_summary": "f",
            "risks": ["r"], "disagreements": []}


@pytest.fixture
def with_model(monkeypatch):
    monkeypatch.setattr(settings, "groq_api_key", "test-key")


def test_numbers_from_the_evidence_pass():
    ok = Memo(**memo("Closed at 100.00, up 10% in 6 months; range 80 to 120; unemployment 4.0% from 4.1%."))
    assert unsupported_numbers(ok, RES) == []


def test_invented_number_is_caught():
    bad = Memo(**memo("The company earned 73.5 billion and the price closed at 100."))
    assert unsupported_numbers(bad, RES) == ["73.5"]


def fake_headlines(monkeypatch):
    items = [{"title": "Apple wins case", "url": None, "published": "2026-12-01", "sentiment": "neutral"},
             {"title": "Apple Valley marathon", "url": None, "published": "2026-12-01", "sentiment": "neutral"}]
    monkeypatch.setattr(news_agent, "_yahoo_news",
                        lambda t: ([dict(i) for i in items], [Source(name="Reuters"), Source(name="Blog")]))
    monkeypatch.setattr(news_agent, "_company_name", lambda t: "Apple")


def test_ai_sentiment_labels_and_removes_unrelated(monkeypatch, with_model):
    fake_headlines(monkeypatch)
    reply = {"items": [{"i": 0, "relevant": True, "sentiment": "positive"},
                       {"i": 1, "relevant": False, "sentiment": "neutral"}]}
    monkeypatch.setattr(llm, "complete", lambda s, u, fast=False: json.dumps(reply))
    result = news_agent.run_news("AAPL")
    assert [h["sentiment"] for h in result.summary["headlines"]] == ["positive"]
    assert [s.name for s in result.sources] == ["Reuters"]
    assert result.summary["unrelated_removed"] == 1 and result.summary["sentiment_method"] == "AI model"


def test_bad_sentiment_reply_falls_back_to_keywords(monkeypatch, with_model):
    fake_headlines(monkeypatch)
    monkeypatch.setattr(llm, "complete", lambda s, u, fast=False: "not json")
    result = news_agent.run_news("AAPL")
    assert result.ok and result.summary["sentiment_method"] == "keyword count" and result.errors


def run_job(client, monkeypatch, drafts, reviews):
    calls = {"writer": [], "reviewer": 0}

    def fake(system, user, fast=False):
        if "fact checker. Compare" in system:
            calls["reviewer"] += 1
            return json.dumps({"issues": reviews.pop(0)})
        calls["writer"].append(user)
        return json.dumps(memo(drafts.pop(0)))

    monkeypatch.setattr(llm, "complete", fake)
    job = client.post("/api/research", json={"ticker": "AAPL"}).json()
    return client.get(f"/api/research/{job['job_id']}").json(), calls


def test_good_memo_passes_first_time(client, fake_agents, monkeypatch, with_model):
    job, calls = run_job(client, monkeypatch, ["Closed at 100."], [[]])
    assert job["verification"]["status"] == "passed" and len(calls["writer"]) == 1
    assert job["agents"]["verify"] == "done"


def test_bad_memo_is_rewritten_once(client, fake_agents, monkeypatch, with_model):
    job, calls = run_job(client, monkeypatch, ["Closed at 999.", "Closed at 100."], [[], []])
    assert job["verification"]["status"] == "revised"
    assert job["memo"]["market_overview"] == "Closed at 100."
    assert "999" in calls["writer"][1]          # the writer was told what was wrong


def test_still_wrong_after_rewrite_is_flagged(client, fake_agents, monkeypatch, with_model):
    job, calls = run_job(client, monkeypatch, ["Fine.", "Fine."], [["Wrong direction."], ["Wrong direction."]])
    assert job["verification"] == {"status": "flagged", "issues": ["Wrong direction."], "fixed": []}
    assert len(calls["writer"]) == 2


def test_template_memo_is_not_checked(client, fake_agents):
    job = client.post("/api/research", json={"ticker": "AAPL"}).json()
    assert client.get(f"/api/research/{job['job_id']}").json()["verification"]["status"] == "skipped"
