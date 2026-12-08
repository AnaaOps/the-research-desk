import json

import pytest
from fastapi import HTTPException

from app import llm
from app.agents import macro as macro_agent
from app.agents.news import _label, overall_tone
from app.agents.synthesis import run_synthesis
from app.config import settings
from app.llm import extract_json
from app.reliability import score
from app.validation import clean_ticker

from .conftest import macro, market, news


@pytest.mark.parametrize("raw", ["aapl", "BRK-B", "RELIANCE.NS", "M&M.NS", "BAJAJ-AUTO.NS"])
def test_good_tickers(raw):
    assert clean_ticker(raw) == raw.upper()


@pytest.mark.parametrize("raw", ["", "123", "AA PL", "<script>", "A" * 20])
def test_bad_tickers(raw):
    with pytest.raises(HTTPException):
        clean_ticker(raw)


def test_headline_sentiment():
    assert _label("Apple beats estimates!") == "positive"
    assert _label("Regulator opens probe, shares plunge.") == "negative"
    assert _label("Apple holds an event") == "neutral"
    assert overall_tone({"positive": 3, "neutral": 6, "negative": 1}) == "positive"
    assert overall_tone({"positive": 1, "neutral": 9, "negative": 0}) == "neutral"


def test_conflict_lowers_consistency():
    res = {"market": market(change=-12), "news": news("positive"), "macro": macro()}
    assert score(res).consistency == 70
    assert run_synthesis("AAPL", res)[0].disagreements


def test_two_failed_agents_cap_the_score():
    res = {"market": market(), "news": news(ok=False), "macro": macro(ok=False)}
    assert score(res).score <= 46


@pytest.mark.parametrize("reply", ['{"a": 1}', '```json\n{"a": 1}\n```', 'Here it is: {"a": 1} Done.'])
def test_extract_json(reply):
    assert extract_json(reply) == {"a": 1}


def test_llm_memo_is_used(monkeypatch):
    monkeypatch.setattr(settings, "groq_api_key", "test-key")
    reply = {"market_overview": "m", "news_summary": "n", "economic_context": "e", "final_summary": "f",
             "risks": ["r"], "disagreements": [], "disclaimer": "buy now"}
    monkeypatch.setattr(llm, "complete", lambda s, u, fast=False: json.dumps(reply))
    memo, error = run_synthesis("AAPL", {"market": market(), "news": news(), "macro": macro()})
    assert error is None and memo.written_by == settings.groq_model
    assert "Not financial advice" in memo.disclaimer


def test_llm_failure_falls_back(monkeypatch):
    monkeypatch.setattr(settings, "groq_api_key", "test-key")
    monkeypatch.setattr(llm, "complete", lambda s, u, fast=False: "not json")
    memo, error = run_synthesis("AAPL", {"market": market(), "news": news(), "macro": macro()})
    assert memo.written_by == "template" and "template memo used" in error


def test_year_ago_matches_calendar_month():
    obs = [("2026-10-01", 3.0), ("2026-09-01", 2.9), ("2025-11-01", 2.2), ("2025-10-01", 2.0)]
    assert macro_agent._year_ago(obs) == 2.0


def test_macro_without_key_uses_public_csv(monkeypatch):
    monkeypatch.setattr(macro_agent, "_from_csv", lambda sid: [("2026-10-01", 4.0), ("2025-10-01", 2.0)])
    result = macro_agent.run_macro("AAPL")
    assert result.ok and not result.errors
    assert result.summary["CPIAUCSL"]["yoy_inflation_pct"] == 100.0


def test_yahoo_news_keeps_only_this_company(monkeypatch):
    from datetime import datetime, timezone

    from app.agents import news as news_agent

    t = int(datetime.now(timezone.utc).timestamp())
    found = [{"title": "Apple gains", "relatedTickers": ["AAPL"], "providerPublishTime": t, "publisher": "Reuters"},
             {"title": "Other firm", "relatedTickers": ["MSFT"], "providerPublishTime": t},
             {"title": "Very old", "relatedTickers": ["AAPL"], "providerPublishTime": 0}]
    monkeypatch.setattr(news_agent.yf, "Search", lambda *a, **k: type("S", (), {"news": found})())
    monkeypatch.setattr(news_agent, "_company_name", lambda t: "")
    result = news_agent.run_news("AAPL")
    assert [h["title"] for h in result.summary["headlines"]] == ["Apple gains"]


def test_hosting_link_does_not_make_a_publisher_trusted():
    res = {"market": market(), "news": news(), "macro": macro()}
    res["news"].sources[0].name = "Random Blog"
    res["news"].sources[0].url = "https://finance.yahoo.com/news/x"
    assert score(res).source_quality == 67


def test_finnhub_key_never_appears_in_errors(monkeypatch):
    import httpx

    from app import finnhub_client

    monkeypatch.setattr(settings, "finnhub_api_key", "secret-key")
    monkeypatch.setattr(finnhub_client, "MIN_INTERVAL", 0)

    def fake_get(url, params, headers, timeout):
        assert "secret-key" not in str(params)
        return httpx.Response(404, request=httpx.Request("GET", url))

    monkeypatch.setattr(finnhub_client.httpx, "get", fake_get)
    with pytest.raises(finnhub_client.FinnhubError) as err:
        finnhub_client.get_json("/company-news", {"symbol": "AAPL"})
    assert "secret-key" not in str(err.value)
