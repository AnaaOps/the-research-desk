"""Fundamentals agent: company figures from Yahoo Finance, built to survive Yahoo timeouts.

Yahoo's `.info` call has no timeout of its own and is the slowest, flakiest call in the project. Rules:

* Every attempt runs in a worker thread and is abandoned after `fundamentals_timeout_seconds`.
* A timeout or network error is retried (`fundamentals_retries`) with a short back-off. "No data" is not retried.
* Concurrent requests for the same ticker share one Yahoo call (single flight).
* At most `fundamentals_max_concurrency` calls may be outstanding. A hung call keeps its slot until it really
  returns, so a slow Yahoo cannot pile up unlimited threads. Over the limit the agent fails fast ("busy").
* Only whitelisted fields are returned. Each value is checked; a bad value is dropped AND listed under
  `rejected` with a reason. Nothing is guessed, defaulted to zero or silently skipped.
* Error text shown to the user is fixed wording. Raw exceptions go to the server log only.

Outcome: status "success" (all fields), "partial" (some fields), or "timeout" / "error" (none), plus a reason
code: timeout, no_data, malformed, upstream_error, busy.
"""
import logging
import math
import threading
import time
from concurrent.futures import Future, ThreadPoolExecutor
from concurrent.futures import TimeoutError as FutureTimeout
from typing import Any, Callable, Dict, List, Optional, Tuple

from ..config import settings
from ..schemas import AgentResult, Source, now_iso

log = logging.getLogger("research_desk.fundamentals")

# name -> (Yahoo key, kind, label)
FIELDS: List[Tuple[str, str, str, str]] = [
    ("market_cap", "marketCap", "positive", "Market cap"),
    ("revenue", "totalRevenue", "positive", "Revenue (last 12 months)"),
    ("trailing_pe", "trailingPE", "positive", "P/E ratio"),
    ("forward_pe", "forwardPE", "positive", "Forward P/E"),
    ("price_to_book", "priceToBook", "positive", "Price to book"),
    ("eps_trailing", "trailingEps", "finite", "Earnings per share"),
    ("profit_margin_pct", "profitMargins", "percent", "Profit margin (%)"),
    ("beta", "beta", "finite", "Beta"),
    ("week52_high", "fiftyTwoWeekHigh", "positive", "52-week high"),
    ("week52_low", "fiftyTwoWeekLow", "positive", "52-week low"),
    ("sector", "sector", "text", "Sector"),
    ("industry", "industry", "text", "Industry"),
]
LABELS = {name: label for name, _, _, label in FIELDS}

Provider = Callable[[str], Any]


class NoData(Exception):
    """Yahoo answered, but had nothing usable. Not worth retrying."""


# --- validation -------------------------------------------------------------------------------------------

def _number(value: Any) -> Optional[float]:
    """A real finite number, or None. Booleans and numeric strings are not accepted."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return float(value) if math.isfinite(value) else None


def validate(info: Any) -> Tuple[Dict[str, Any], List[str], List[Dict[str, str]]]:
    """Returns (fields, missing, rejected). `info` is whatever Yahoo returned."""
    if not isinstance(info, dict):
        raise ValueError("response is not an object")
    fields: Dict[str, Any] = {}
    missing: List[str] = []
    rejected: List[Dict[str, str]] = []
    for name, key, kind, _label in FIELDS:
        raw = info.get(key)
        if raw is None or raw == "":
            missing.append(name)
            continue
        if kind == "text":
            if isinstance(raw, str) and raw.strip() and len(raw) <= 80:
                fields[name] = raw.strip()
            else:
                rejected.append({"field": name, "reason": "not a short text value"})
            continue
        num = _number(raw)
        if num is None:
            rejected.append({"field": name, "reason": "not a finite number"})
        elif kind == "positive" and num <= 0:
            rejected.append({"field": name, "reason": "must be above zero"})
        elif kind == "percent":
            fields[name] = round(num * 100, 2)
        elif name == "market_cap":
            fields[name] = int(num)
        else:
            fields[name] = round(num, 4)
    low, high = fields.get("week52_low"), fields.get("week52_high")
    if low is not None and high is not None and low > high:     # contradictory range: trust neither
        for name in ("week52_low", "week52_high"):
            del fields[name]
            rejected.append({"field": name, "reason": "52-week low is above the high"})
    return fields, missing, rejected


# --- calling Yahoo with a deadline ------------------------------------------------------------------------

_lock = threading.Lock()
_inflight: Dict[str, Future] = {}
_pool: Optional[ThreadPoolExecutor] = None
_slots: Optional[threading.BoundedSemaphore] = None


class Busy(Exception):
    pass


def reset() -> None:
    """Forget shared state. For tests."""
    global _pool, _slots
    with _lock:
        _inflight.clear()
        _pool, _slots = None, None


def _yahoo_info(ticker: str) -> Any:
    import yfinance as yf
    return yf.Ticker(ticker).info


def _start(ticker: str, provider: Provider, fresh: bool = False) -> Tuple[Future, bool]:
    """The running call for this ticker, starting one if needed. Second value: True if we joined one.

    fresh=True (a retry after a timeout) abandons the stuck call and starts a new one. The stuck call keeps
    its slot until it really returns, so retries cannot multiply threads past the concurrency limit."""
    global _pool, _slots
    with _lock:
        if _pool is None:
            n = max(1, settings.fundamentals_max_concurrency)
            _pool, _slots = ThreadPoolExecutor(max_workers=n, thread_name_prefix="fundamentals"), threading.BoundedSemaphore(n)
        if ticker in _inflight:
            if not fresh:
                return _inflight[ticker], True
            del _inflight[ticker]
        if not _slots.acquire(blocking=False):
            raise Busy()
        slots = _slots

        mine: List[Future] = []

        def work():
            try:
                return provider(ticker)
            finally:
                with _lock:
                    if _inflight.get(ticker) is (mine[0] if mine else None):    # not a newer call's entry
                        del _inflight[ticker]
                slots.release()

        fut = _pool.submit(work)
        mine.append(fut)
        _inflight[ticker] = fut
        return fut, False


# --- the agent ---------------------------------------------------------------------------------------------

def _failed(reason: str, message: str, attempts: int, started: float) -> AgentResult:
    return AgentResult(agent="fundamentals", ok=False, status="timeout" if reason == "timeout" else "error", errors=[message], summary={
        "reason": reason, "fields": {}, "missing": [f[0] for f in FIELDS], "rejected": [],
        "attempts": attempts, "elapsed_ms": round((time.monotonic() - started) * 1000)})


def run_fundamentals(ticker: str, provider: Optional[Provider] = None, sleep: Callable[[float], None] = time.sleep) -> AgentResult:
    provider = provider or _yahoo_info
    timeout = settings.fundamentals_timeout_seconds
    attempts_allowed = 1 + max(0, settings.fundamentals_retries)
    started = time.monotonic()
    last_reason = "upstream_error"
    for attempt in range(1, attempts_allowed + 1):
        try:
            fut, _joined = _start(ticker, provider, fresh=attempt > 1)
        except Busy:
            return _failed("busy", "Too many fundamentals lookups are already waiting on Yahoo Finance. "
                                   "Try again in a moment.", attempt - 1, started)
        try:
            info = fut.result(timeout=timeout)
            if not info:
                raise NoData()
            fields, missing, rejected = validate(info)
            if not fields:
                raise NoData()
            return _build(ticker, fields, missing, rejected, attempt, started)
        except FutureTimeout:
            last_reason = "timeout"
            log.warning("fundamentals %s: attempt %d timed out after %ss", ticker, attempt, timeout)
        except NoData:
            return _failed("no_data", "Yahoo Finance returned no fundamentals for this ticker.", attempt, started)
        except ValueError:
            return _failed("malformed", "Yahoo Finance returned a response we could not read.", attempt, started)
        except Exception as exc:      # network errors, Yahoo rate limits, library bugs
            last_reason = "upstream_error"
            log.warning("fundamentals %s: attempt %d failed: %s", ticker, attempt, type(exc).__name__)
        if attempt < attempts_allowed:
            sleep(settings.fundamentals_backoff_seconds * attempt)
    n = attempts_allowed
    plural = "s" if n != 1 else ""
    if last_reason == "timeout":
        message = f"Yahoo Finance did not answer within {timeout:g} seconds ({n} attempt{plural})."
    else:
        message = f"Yahoo Finance could not be reached for fundamentals ({n} attempt{plural})."
    return _failed(last_reason, message, n, started)


def _build(ticker: str, fields: dict, missing: list, rejected: list, attempts: int, started: float) -> AgentResult:
    absent = len(missing) + len(rejected)
    status = "partial" if absent else "success"
    return AgentResult(
        agent="fundamentals", ok=True, status=status,
        summary={"reason": None, "fields": fields, "missing": missing, "rejected": rejected,
                 "attempts": attempts, "elapsed_ms": round((time.monotonic() - started) * 1000)},
        sources=[Source(name="Yahoo Finance (yfinance)", url=f"https://finance.yahoo.com/quote/{ticker}/key-statistics",
                        data_as_of=now_iso())],
    )
