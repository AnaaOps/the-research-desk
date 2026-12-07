import re
from fastapi import HTTPException

_TICKER = re.compile(r"^[A-Z]{1,5}([.\-][A-Z]{1,2})?$")  # AAPL, BRK-B, RELIANCE.NS style


def clean_ticker(raw: str) -> str:
    t = (raw or "").strip().upper()
    if not _TICKER.match(t):
        raise HTTPException(status_code=422, detail="Invalid ticker format. Example: AAPL")
    return t
