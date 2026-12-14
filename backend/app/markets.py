"""Quick quotes for the dashboard: market indices and the user's watchlist.

Each quote is fetched with a deadline and cached for a minute. A quote that cannot be fetched comes back with
price None and the reason, never a made-up number.
"""
import logging
import time
from concurrent.futures import ThreadPoolExecutor, wait
from typing import Callable, Dict, List, Optional

log = logging.getLogger("research_desk.markets")

INDICES = [("^GSPC", "S&P 500"), ("^IXIC", "Nasdaq"), ("^DJI", "Dow Jones"), ("^NSEI", "Nifty 50"), ("^BSESN", "Sensex")]
TTL = 60
DEADLINE = 6.0
_cache: Dict[str, tuple] = {}
_pool = ThreadPoolExecutor(max_workers=8, thread_name_prefix="quotes")


def _yahoo_quote(symbol: str) -> dict:
    import yfinance as yf
    info = yf.Ticker(symbol).fast_info
    return {"price": info["last_price"], "previous": info["previous_close"], "currency": info.get("currency")}


def _clean(raw: dict) -> dict:
    price, prev = raw.get("price"), raw.get("previous")
    ok = lambda v: isinstance(v, (int, float)) and not isinstance(v, bool) and v == v and abs(v) != float("inf") and v > 0
    if not ok(price):
        return {"price": None, "error": "No price available."}
    out = {"price": round(float(price), 2), "currency": raw.get("currency") or ""}
    if ok(prev):
        out["change"] = round(price - prev, 2)
        out["change_pct"] = round((price - prev) / prev * 100, 2)
    return out


def quotes(symbols: List[str], fetch: Optional[Callable[[str], dict]] = None) -> Dict[str, dict]:
    fetch, now, result, todo = fetch or _yahoo_quote, time.time(), {}, {}
    for s in symbols:
        hit = _cache.get(s)
        if hit and now - hit[0] < TTL:
            result[s] = hit[1]
        else:
            todo[s] = _pool.submit(fetch, s)
    wait(todo.values(), timeout=DEADLINE)
    for s, fut in todo.items():
        if fut.done() and not fut.exception():
            result[s] = _clean(fut.result())
            if result[s]["price"] is not None:
                _cache[s] = (now, result[s])
        else:
            if fut.done():
                log.warning("quote %s failed: %s", s, type(fut.exception()).__name__)
            result[s] = {"price": None, "error": "Quote unavailable right now."}
    return result


def overview(fetch=None) -> List[dict]:
    q = quotes([s for s, _ in INDICES], fetch)
    return [{"symbol": s, "name": n, **q[s]} for s, n in INDICES]


def clear() -> None:
    _cache.clear()
