"""Fault-tolerant market data collection from Yahoo Finance."""
import math
import time

import pandas as pd
import yfinance as yf

from ..config import settings
from ..schemas import AgentResult, Source

_FIELDS = ("name", "exchange", "currency", "last_close", "as_of", "change_1d", "change_1d_pct",
           "change_6m_pct", "high_6m", "low_6m", "sma_20", "sma_50", "volatility_annual_pct",
           "avg_volume", "last_volume", "trend", "history")


def _timeout(exc: Exception) -> bool:
    return (isinstance(exc, TimeoutError) or "timeout" in type(exc).__name__.lower()
            or "timeout" in str(exc).lower() or "timed out" in str(exc).lower())


def _valid_price(value) -> bool:
    try:
        value = float(value)
        return math.isfinite(value) and value > 0
    except (TypeError, ValueError):
        return False


def _error(status: str, message: str) -> AgentResult:
    return AgentResult(agent="market", ok=False, status=status, errors=[message])


def run_market(ticker: str, simulate_timeout: bool = False) -> AgentResult:
    """Fetch a bounded number of times; all per-call data stays local to this invocation."""
    try:
        timeout = float(settings.yahoo_finance_timeout_seconds)
        retries = int(settings.yahoo_finance_retries)
        delay = float(settings.yahoo_finance_retry_delay_seconds)
        if not math.isfinite(timeout) or timeout <= 0 or retries < 0 or retries > 10 \
                or not math.isfinite(delay) or delay < 0:
            return _error("error", "Market data configuration is invalid.")
    except (TypeError, ValueError, OverflowError):
        return _error("error", "Market data configuration is invalid.")

    hist = None
    last_was_timeout = False
    for attempt in range(retries + 1):
        try:
            if simulate_timeout:
                raise TimeoutError("Development-only Yahoo Finance timeout simulation.")
            # Recreate the provider object per attempt; yfinance's history call accepts a request timeout.
            stock = yf.Ticker(ticker)
            # yfinance otherwise logs provider exceptions and may return an empty frame,
            # which makes a timeout indistinguishable from a legitimate no-data response.
            hist = stock.history(period="6mo", timeout=timeout, raise_errors=True)
            last_was_timeout = False
            break
        except Exception as exc:
            last_was_timeout = _timeout(exc)
            if attempt >= retries:
                return _error("timeout" if last_was_timeout else "error",
                              "Yahoo Finance did not respond before the timeout." if last_was_timeout
                              else "Yahoo Finance could not provide market data.")
            if delay:
                time.sleep(delay * (2 ** attempt))
    if hist is None or not isinstance(hist, pd.DataFrame):
        return _error("error", "Yahoo Finance returned an unusable market response.")
    if hist.empty or "Close" not in hist:
        return _error("error", "No usable price history was returned by Yahoo Finance.")

    missing = set()
    # Validate rows before deriving any metrics. For OHLC rows, inconsistent bounds are rejected.
    accepted = []
    for idx, row in hist.iterrows():
        try:
            dt = pd.Timestamp(idx)
            if pd.isna(dt):
                continue
            close = float(row["Close"])
            if not math.isfinite(close) or close <= 0:
                continue
            ohlc = {k: row[k] for k in ("Open", "High", "Low") if k in hist.columns and pd.notna(row[k])}
            if any(not _valid_price(v) for v in ohlc.values()):
                continue
            if len(ohlc) == 3 and (float(ohlc["High"]) < max(float(ohlc["Open"]), close, float(ohlc["Low"]))
                                   or float(ohlc["Low"]) > min(float(ohlc["Open"]), close, float(ohlc["High"]))):
                continue
            volume = row.get("Volume")
            try:
                volume = int(volume) if pd.notna(volume) and math.isfinite(float(volume)) and float(volume) >= 0 else None
            except (TypeError, ValueError, OverflowError):
                volume = None
            accepted.append((dt, close, volume))
        except (TypeError, ValueError, OverflowError):
            continue
    if not accepted:
        return _error("error", "Yahoo Finance returned no valid price records.")

    # Sort by date and keep valid closes even when other rows or optional fields were malformed.
    accepted.sort(key=lambda item: item[0])
    dates = [x[0] for x in accepted]
    closes = [x[1] for x in accepted]
    volumes = [x[2] for x in accepted]
    if len(accepted) != len(hist):
        missing.add("invalid_history_records")
    if any(v is None for v in volumes):
        missing.add("volume")
    first, last = closes[0], closes[-1]
    previous = closes[-2] if len(closes) > 1 else None
    change_6m = (last - first) / first * 100 if first and len(accepted) > 1 else None
    daily = pd.Series(closes).pct_change().dropna()
    volatility = float(daily.std() * math.sqrt(252) * 100) if len(daily) > 1 else None
    summary = {
        "name": ticker, "exchange": "", "currency": "", "last_close": round(last, 2),
        "as_of": dates[-1].date().isoformat(), "change_1d": round(last - previous, 2) if previous is not None else None,
        "change_1d_pct": round((last - previous) / previous * 100, 2) if previous else None,
        "change_6m_pct": round(change_6m, 2) if change_6m is not None else None,
        "high_6m": round(max(closes), 2), "low_6m": round(min(closes), 2),
        "sma_20": round(sum(closes[-20:]) / len(closes[-20:]), 2),
        "sma_50": round(sum(closes[-50:]) / len(closes[-50:]), 2),
        "volatility_annual_pct": round(volatility, 1) if volatility is not None else None,
        "avg_volume": int(sum(v for v in volumes if v is not None) / sum(v is not None for v in volumes))
                       if any(v is not None for v in volumes) else None,
        "last_volume": volumes[-1],
        "trend": ("above 50-day average" if last > sum(closes[-50:]) / len(closes[-50:])
                  else "below 50-day average"),
        "history": [{"date": dt.date().isoformat(), "close": round(value, 2)} for dt, value, _ in accepted],
    }
    try:
        meta = stock.history_metadata or {}
        summary["name"] = meta.get("longName") or ticker
        summary["exchange"] = meta.get("fullExchangeName") or ""
        summary["currency"] = meta.get("currency") or ""
    except Exception:
        meta = {}
    for field in ("name", "exchange", "currency"):
        if not summary.get(field):
            missing.add(field)
    if len(accepted) < 2:
        missing.update(("change_1d", "change_1d_pct", "change_6m_pct", "volatility_annual_pct"))
    if (dates[-1] - dates[0]).days < 150:
        missing.add("history")
    missing.update(key for key in _FIELDS if summary.get(key) is None)
    unavailable = sorted(missing)
    if unavailable:
        summary["unavailable_fields"] = unavailable
    partial = bool(unavailable)
    asof = dates[-1].isoformat()
    return AgentResult(agent="market", ok=True, status="partial" if partial else "success", summary=summary,
                       errors=["Some market fields or history records were unavailable or invalid."] if partial else [],
                       sources=[Source(name="Yahoo Finance (yfinance)",
                                       url=f"https://finance.yahoo.com/quote/{ticker}", data_as_of=asof)])
