"""Market agent: 6 months of daily prices from Yahoo Finance."""
import math

import yfinance as yf

from ..schemas import AgentResult, Source


def _suggest(ticker: str) -> str:
    """If a bare ticker has no data, check whether the Indian listing (.NS, .BO) exists."""
    if "." in ticker or "-" in ticker:
        return ""
    for suffix in (".NS", ".BO"):
        try:
            if not yf.Ticker(ticker + suffix).history(period="5d").empty:
                return f" Did you mean {ticker}{suffix}?"
        except Exception:
            continue
    return ""


def run_market(ticker: str) -> AgentResult:
    try:
        stock = yf.Ticker(ticker)
        hist = stock.history(period="6mo")
        if not hist.empty:
            hist = hist.dropna(subset=["Close"])   # today's row can be incomplete
        if hist.empty:
            return AgentResult(agent="market", ok=False, errors=[f"No price data found for {ticker}.{_suggest(ticker)}"])
        close, vol = hist["Close"], hist["Volume"].fillna(0)
        last, first = float(close.iloc[-1]), float(close.iloc[0])
        sma_50 = float(close.tail(50).mean())
        daily = close.pct_change().dropna()
        volatility = float(daily.std() * math.sqrt(252) * 100) if len(daily) > 1 else 0.0
        try:
            meta = stock.history_metadata or {}
        except Exception:
            meta = {}
        previous = float(close.iloc[-2]) if len(close) > 1 else last
        summary = {
            "name": meta.get("longName") or ticker,
            "exchange": meta.get("fullExchangeName") or "",
            "currency": meta.get("currency") or "",
            "last_close": round(last, 2),
            "as_of": hist.index[-1].date().isoformat(),
            "change_1d": round(last - previous, 2),
            "change_1d_pct": round((last - previous) / previous * 100, 2),
            "change_6m_pct": round((last - first) / first * 100, 2),
            "high_6m": round(float(close.max()), 2),
            "low_6m": round(float(close.min()), 2),
            "sma_20": round(float(close.tail(20).mean()), 2),
            "sma_50": round(sma_50, 2),
            "volatility_annual_pct": round(volatility, 1),
            "avg_volume": int(vol.mean()),
            "last_volume": int(vol.iloc[-1]),
            "trend": "above 50-day average" if last > sma_50 else "below 50-day average",
            "history": [{"date": d.date().isoformat(), "close": round(float(v), 2)} for d, v in close.items()],
        }
        return AgentResult(
            agent="market", summary=summary,
            sources=[Source(name="Yahoo Finance (yfinance)", url=f"https://finance.yahoo.com/quote/{ticker}",
                            data_as_of=hist.index[-1].isoformat())],
        )
    except Exception as e:  # API failures must surface, not crash
        return AgentResult(agent="market", ok=False, errors=[f"Market data error: {e}"])
