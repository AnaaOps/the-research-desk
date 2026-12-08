import re

from fastapi import HTTPException

# AAPL, BRK-B, RELIANCE.NS, M&M.NS, BAJAJ-AUTO.NS
_TICKER = re.compile(r"^[A-Z][A-Z0-9&]{0,11}(-[A-Z]{1,5})?(\.[A-Z]{1,3})?$")


def clean_ticker(raw: str) -> str:
    t = (raw or "").strip().upper()
    if not _TICKER.match(t):
        raise HTTPException(status_code=422, detail="Invalid ticker format. Examples: AAPL, BRK-B, TCS.NS")
    return t
