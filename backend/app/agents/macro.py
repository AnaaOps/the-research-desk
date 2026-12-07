import httpx
from ..config import settings
from ..schemas import AgentResult, Source

SERIES = {
    "FEDFUNDS": "Federal funds rate (%)",
    "CPIAUCSL": "Consumer Price Index",
    "UNRATE": "Unemployment rate (%)",
}


def run_macro(ticker: str) -> AgentResult:
    if not settings.fred_api_key:
        return AgentResult(agent="macro", ok=False, errors=["FRED_API_KEY not set; macro data unavailable."])
    summary, sources, errors = {}, [], []
    for sid, label in SERIES.items():
        try:
            r = httpx.get(
                "https://api.stlouisfed.org/fred/series/observations",
                params={"series_id": sid, "api_key": settings.fred_api_key, "file_type": "json",
                        "sort_order": "desc", "limit": 13},
                timeout=10,
            )
            r.raise_for_status()
            obs = [o for o in r.json()["observations"] if o["value"] != "."]
            latest, year_ago = obs[0], obs[-1]
            summary[sid] = {"label": label, "latest": float(latest["value"]), "date": latest["date"],
                            "year_ago": float(year_ago["value"])}
            sources.append(Source(name=f"FRED: {sid}", url=f"https://fred.stlouisfed.org/series/{sid}",
                                  data_as_of=latest["date"]))
        except Exception as e:
            errors.append(f"{sid}: {e}")
    if "CPIAUCSL" in summary:
        c = summary["CPIAUCSL"]
        c["yoy_inflation_pct"] = round((c["latest"] - c["year_ago"]) / c["year_ago"] * 100, 2)
    return AgentResult(agent="macro", ok=bool(summary), summary=summary, sources=sources, errors=errors)
