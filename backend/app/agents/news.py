from datetime import datetime, timedelta, timezone
import yfinance as yf
from ..finnhub_client import FinnhubError, get_json
from ..config import settings
from ..schemas import AgentResult, Source

POS = {"beats", "surge", "growth", "record", "upgrade", "gain", "profit", "strong", "rises", "jumps"}
NEG = {"miss", "falls", "drop", "lawsuit", "downgrade", "loss", "weak", "cuts", "probe", "plunge", "recall"}


def _score(title: str) -> int:
    words = set(title.lower().replace(",", " ").split())
    return len(words & POS) - len(words & NEG)


def _label(title: str) -> str:
    s = _score(title)
    return "positive" if s > 0 else "negative" if s < 0 else "neutral"


def _finnhub_news(ticker: str) -> tuple[list[dict], list[Source]]:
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


def _yahoo_news(ticker: str) -> tuple[list[dict], list[Source]]:
    raw = yf.Ticker(ticker).news or []
    items, sources = [], []
    for n in raw[:10]:
        c = n.get("content", n)            # yfinance format differs across versions
        title = c.get("title")
        if not title:
            continue
        url = (c.get("canonicalUrl") or {}).get("url") or c.get("link")
        pub = c.get("pubDate") or c.get("providerPublishTime")
        items.append({"title": title, "url": url, "published": str(pub), "sentiment": _label(title)})
        sources.append(Source(name=(c.get("provider") or {}).get("displayName", "Yahoo Finance"),
                              url=url, data_as_of=str(pub)))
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
            errors.append(f"{e}; used Yahoo Finance instead.")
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
                                "overall_tone": max(tally, key=tally.get)})
