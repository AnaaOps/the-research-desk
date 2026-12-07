import yfinance as yf
from ..schemas import AgentResult, Source

POS = {"beats", "surge", "growth", "record", "upgrade", "gain", "profit", "strong", "rises", "jumps"}
NEG = {"miss", "falls", "drop", "lawsuit", "downgrade", "loss", "weak", "cuts", "probe", "plunge", "recall"}


def _score(title: str) -> int:
    words = set(title.lower().replace(",", " ").split())
    return len(words & POS) - len(words & NEG)


def run_news(ticker: str) -> AgentResult:
    try:
        raw = yf.Ticker(ticker).news or []
        items, sources = [], []
        for n in raw[:10]:
            c = n.get("content", n)  # yfinance format differs across versions
            title = c.get("title")
            if not title:
                continue
            url = (c.get("canonicalUrl") or {}).get("url") or c.get("link")
            pub = c.get("pubDate") or c.get("providerPublishTime")
            s = _score(title)
            items.append({"title": title, "url": url, "published": str(pub),
                          "sentiment": "positive" if s > 0 else "negative" if s < 0 else "neutral"})
            sources.append(Source(name=(c.get("provider") or {}).get("displayName", "Yahoo Finance"),
                                  url=url, data_as_of=str(pub)))
        if not items:
            return AgentResult(agent="news", ok=False, errors=["No recent news found."])
        tally = {k: sum(i["sentiment"] == k for i in items) for k in ("positive", "neutral", "negative")}
        overall = max(tally, key=tally.get)
        return AgentResult(agent="news", summary={"headlines": items, "tally": tally, "overall_tone": overall},
                           sources=sources)
    except Exception as e:
        return AgentResult(agent="news", ok=False, errors=[f"News error: {e}"])
