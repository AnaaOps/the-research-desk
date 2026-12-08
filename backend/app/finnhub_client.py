"""Small Finnhub client: rate limiting + retries with backoff. Free tier ~60 calls/min."""
import threading
import time
import httpx
from .config import settings

BASE = "https://finnhub.io/api/v1"
_lock = threading.Lock()
_last_call = 0.0
MIN_INTERVAL = 0.5   # seconds between calls, keeps us well under 60/min


class FinnhubError(Exception):
    pass


def _wait_turn():
    global _last_call
    with _lock:
        gap = time.time() - _last_call
        if gap < MIN_INTERVAL:
            time.sleep(MIN_INTERVAL - gap)
        _last_call = time.time()


def get_json(path: str, params: dict, retries: int = 3):
    if not settings.finnhub_api_key:
        raise FinnhubError("FINNHUB_API_KEY not set")
    # Sent as a header, not in the URL, so error messages can never contain the key.
    headers = {"X-Finnhub-Token": settings.finnhub_api_key}
    last_err = "unknown error"
    for attempt in range(retries):
        _wait_turn()
        try:
            r = httpx.get(f"{BASE}{path}", params=params, headers=headers, timeout=10)
            if r.status_code in (401, 403):
                raise FinnhubError(f"Finnhub rejected the API key or endpoint (HTTP {r.status_code})")
            if r.status_code == 429 or r.status_code >= 500:
                last_err = f"Finnhub HTTP {r.status_code}"
                delay = float(r.headers.get("Retry-After", 2 ** attempt))
                time.sleep(min(delay, 10))
                continue
            if r.status_code != 200:
                raise FinnhubError(f"Finnhub returned HTTP {r.status_code}")
            return r.json()
        except FinnhubError:
            raise                         # bad key: retrying will not help
        except (httpx.TimeoutException, httpx.TransportError) as e:
            last_err = f"network error: {e}"
            time.sleep(2 ** attempt)
    raise FinnhubError(f"Finnhub failed after {retries} tries ({last_err})")
