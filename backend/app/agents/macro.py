"""Macro agent: US economic indicators from FRED.

With FRED_API_KEY it uses the official API. Without a key (or if the API fails) it reads
FRED's public CSV download of the same series.
"""
import csv
import io
from datetime import date, timedelta
from typing import List, Tuple

import httpx

from ..config import settings
from ..schemas import AgentResult, Source

SERIES = {
    "FEDFUNDS": "Federal funds rate (%)",
    "CPIAUCSL": "Consumer Price Index",
    "UNRATE": "Unemployment rate (%)",
}

Observations = List[Tuple[str, float]]   # newest first


def _from_api(sid: str) -> Observations:
    r = httpx.get(
        "https://api.stlouisfed.org/fred/series/observations",
        params={"series_id": sid, "api_key": settings.fred_api_key, "file_type": "json",
                "sort_order": "desc", "limit": 24},
        timeout=10,
    )
    if r.status_code != 200:   # raise without the URL, which contains the API key
        raise RuntimeError(f"FRED API returned HTTP {r.status_code}")
    return [(o["date"], float(o["value"])) for o in r.json()["observations"] if o["value"] != "."]


def _from_csv(sid: str) -> Observations:
    r = httpx.get("https://fred.stlouisfed.org/graph/fredgraph.csv",
                  params={"id": sid, "cosd": (date.today() - timedelta(days=800)).isoformat()},
                  timeout=15, follow_redirects=True)
    r.raise_for_status()
    rows = list(csv.reader(io.StringIO(r.text)))[1:]
    return [(d, float(v)) for d, v in reversed(rows) if v not in ("", ".")]


def _year_ago(obs: Observations) -> float:
    """Match by calendar month: a missing release must not shift the comparison."""
    latest = obs[0][0]
    target = f"{int(latest[:4]) - 1}{latest[4:7]}"
    for d, v in obs:
        if d[:7] <= target:
            return v
    return obs[-1][1]


def _yoy_pair(obs: Observations):
    """Newest observation that also has the same calendar month one year earlier.
    Returns (date, value, base_date, base_value), or None. A missing month is never replaced
    by a neighbouring one, so the gap is always exactly 12 months."""
    have = {d[:7]: v for d, v in obs}
    for d, v in obs:                                   # newest first
        base = f"{int(d[:4]) - 1}{d[4:7]}"
        if base in have:
            return d, v, base, have[base]
    return None


def run_macro(ticker: str) -> AgentResult:
    summary, sources, errors, used_fallback = {}, [], [], False
    all_obs = {}
    for sid, label in SERIES.items():
        try:
            obs = []
            if settings.fred_api_key:
                try:
                    obs = _from_api(sid)
                except Exception as e:
                    errors.append(f"{sid}: {e}; used FRED public CSV instead.")
                    used_fallback = True
            if not obs:
                obs = _from_csv(sid)
            all_obs[sid] = obs
            latest_date, latest = obs[0]
            summary[sid] = {"label": label, "latest": latest, "date": latest_date, "year_ago": _year_ago(obs)}
            sources.append(Source(name=f"FRED: {sid}", url=f"https://fred.stlouisfed.org/series/{sid}",
                                  data_as_of=latest_date))
        except Exception as e:
            errors.append(f"{sid}: {e}")
    if "CPIAUCSL" in summary:
        c = summary["CPIAUCSL"]
        pair = _yoy_pair(all_obs["CPIAUCSL"])
        if pair:
            d, v, base, base_v = pair
            c["yoy_inflation_pct"] = round((v - base_v) / base_v * 100, 2)
            c["yoy_basis"] = f"{d[:7]} vs {base}"      # e.g. "2026-09 vs 2025-09"
        else:
            c["yoy_inflation_pct"] = round((c["latest"] - c["year_ago"]) / c["year_ago"] * 100, 2)
    return AgentResult(agent="macro", ok=bool(summary), summary=summary, sources=sources,
                       errors=errors, used_fallback=used_fallback)
