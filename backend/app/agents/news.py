import re
from datetime import datetime, timedelta, timezone
from typing import List, Tuple

import yfinance as yf
from ..finnhub_client import FinnhubError, get_json
from ..config import settings
from ..schemas import AgentResult, Source

POS = {"beat", "beats", "surge", "surges", "soars", "rally", "rallies", "growth", "record", "upgrade",
       "upgrades", "upgraded", "gain", "gains", "profit", "strong", "rise", "rises", "jumps", "outperform", "bullish"}
NEG = {"miss", "misses", "fall", "falls", "drop", "drops", "slump", "slides", "sinks", "lawsuit", "downgrade",
       "downgrades", "downgraded", "loss", "losses", "weak", "cuts", "probe", "plunge", "plunges", "recall",
       "layoffs", "bearish"}


def _score(title: str) -> int:
    words = set(re.findall(r"[a-z]+", title.lower()))   # strips punctuation
    return len(words & POS) - len(words & NEG)


def _label(title: str) -> str:
    s = _score(title)
    return "positive" if s > 0 else "negative" if s < 0 else "neutral"


def overall_tone(tally: dict) -> str:
    """Neutral headlines carry no signal, so compare positive against negative (margin of 2)."""
    diff = tally["positive"] - tally["negative"]
    return "positive" if diff >= 2 else "negative" if diff <= -2 else "neutral"


def _finnhub_news(ticker: str) -> Tuple[List[dict], List[Source]]:
    today = datetime.now(timezone.utc).date()
    data = get_json("/company-news", {"symbol": ticker,
                                      "from": (today - timedelta(days=7)).isoformat(),
                                      "to": today.isoformat()})
    items, sources, seen = [], [], set()
    for n in sorted(data, key=lambda x: x.get("datetime", 0), reverse=True):
        title, url = n.get("headline"), n.get("url")
        related = [t.strip() for t in (n.get("related") or "").split(",")]
        if not title or title in seen:
            continue
        if related and related != [""] and ticker not in related:
            continue                       # skip articles about other companies
        seen.add(title)
        pub = datetime.fromtimestamp(n["datetime"], tz=timezone.utc).isoformat() if n.get("datetime") else None
        items.append({"title": title, "url": url, "published": pub, "sentiment": _label(title)})
        sources.append(Source(name=n.get("source") or "Finnhub", url=url, data_as_of=pub))
        if len(items) == 10:
            break
    return items, sources


def _company_name(ticker: str) -> str:
    stock = yf.Ticker(ticker)
    stock.history(period="5d")
    name = stock.history_metadata.get("longName") or ""
    return re.sub(r"[,\s]+(Limited|Ltd\.?|Inc\.?|Corporation|Corp\.?|PLC|plc)$", "", name)


def _search_yahoo(query: str, ticker: str, since: datetime) -> List[dict]:
    """Yahoo's search results, keeping only recent articles tagged with this ticker."""
    found = yf.Search(query, news_count=20, max_results=5).news or []
    return [n for n in found
            if n.get("title") and ticker in (n.get("relatedTickers") or [])
            and n.get("providerPublishTime", 0) >= since.timestamp()]


def _yahoo_news(ticker: str) -> Tuple[List[dict], List[Source]]:
    since = datetime.now(timezone.utc) - timedelta(days=45)
    raw = _search_yahoo(ticker, ticker, since)
    if len(raw) < 3:                       # non-US tickers are found better by company name
        for query in (_company_name(ticker), ticker.split(".")[0]):
            if query and query != ticker:
                raw += _search_yahoo(query, ticker, since)
    items, sources, seen = [], [], set()
    for n in sorted(raw, key=lambda x: x["providerPublishTime"], reverse=True):
        title, url = n["title"], n.get("link")
        if title in seen:
            continue
        seen.add(title)
        pub = datetime.fromtimestamp(n["providerPublishTime"], tz=timezone.utc).isoformat()
        items.append({"title": title, "url": url, "published": pub, "sentiment": _label(title)})
        sources.append(Source(name=n.get("publisher") or "Yahoo Finance", url=url, data_as_of=pub))
        if len(items) == 10:
            break
    return items, sources


def run_news(ticker: str) -> AgentResult:
    errors, used_fallback = [], False
    items, sources = [], []

    if settings.finnhub_api_key:
        try:
            items, sources = _finnhub_news(ticker)
            if not items:
                errors.append("Finnhub returned no recent company news; used Yahoo Finance instead.")
                used_fallback = True
        except FinnhubError as e:
            reason = str(e)
            if "HTTP 403" in reason and "." in ticker:     # exchange suffix, e.g. TCS.NS
                reason = "Finnhub's free plan does not cover this exchange"
            errors.append(f"{reason}; used Yahoo Finance instead.")
            used_fallback = True
        except Exception as e:
            errors.append(f"Finnhub error: {e}; used Yahoo Finance instead.")
            used_fallback = True

    if not items:
        try:
            items, sources = _yahoo_news(ticker)
        except Exception as e:
            errors.append(f"Yahoo news error: {e}")

    if not items:
        return AgentResult(agent="news", ok=False, errors=errors or ["No recent news found."])

    tally = {k: sum(i["sentiment"] == k for i in items) for k in ("positive", "neutral", "negative")}
    return AgentResult(agent="news", used_fallback=used_fallback, errors=errors, sources=sources,
                       summary={"headlines": items, "tally": tally,
                                "overall_tone": overall_tone(tally)})
