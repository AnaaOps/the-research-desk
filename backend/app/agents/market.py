import yfinance as yf
from ..schemas import AgentResult, Source


def run_market(ticker: str) -> AgentResult:
    try:
        hist = yf.Ticker(ticker).history(period="6mo")
        if hist.empty:
            return AgentResult(agent="market", ok=False, errors=[f"No price data found for {ticker}."])
        close, vol = hist["Close"], hist["Volume"]
        last, first = float(close.iloc[-1]), float(close.iloc[0])
        summary = {
            "last_close": round(last, 2),
            "change_6m_pct": round((last - first) / first * 100, 2),
            "high_6m": round(float(close.max()), 2),
            "low_6m": round(float(close.min()), 2),
            "sma_20": round(float(close.tail(20).mean()), 2),
            "sma_50": round(float(close.tail(50).mean()), 2),
            "avg_volume": int(vol.mean()),
            "last_volume": int(vol.iloc[-1]),
            "trend": "above 50-day average" if last > float(close.tail(50).mean()) else "below 50-day average",
        }
        as_of = hist.index[-1].isoformat()
        return AgentResult(
            agent="market", summary=summary,
            sources=[Source(name="Yahoo Finance (yfinance)", url=f"https://finance.yahoo.com/quote/{ticker}", data_as_of=as_of)],
        )
    except Exception as e:  # API failures must surface, not crash
        return AgentResult(agent="market", ok=False, errors=[f"Market data error: {e}"])
