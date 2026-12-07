from datetime import datetime, timezone
from typing import Literal
from pydantic import BaseModel, Field


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


class Source(BaseModel):
    name: str
    url: str | None = None
    fetched_at: str = Field(default_factory=now_iso)
    data_as_of: str | None = None  # when the data itself is from


class AgentResult(BaseModel):
    agent: Literal["market", "news", "macro"]
    ok: bool = True
    summary: dict = {}          # structured findings
    sources: list[Source] = []
    errors: list[str] = []      # shown to user, never hidden
    used_fallback: bool = False  # True if the primary source failed


class Reliability(BaseModel):
    score: int                  # 0-100, describes EVIDENCE quality, not prediction
    freshness: int
    completeness: int
    source_quality: int
    consistency: int
    notes: list[str] = []


class Memo(BaseModel):
    market_overview: str
    news_summary: str
    economic_context: str
    final_summary: str
    risks: list[str]
    disagreements: list[str] = []
    disclaimer: str = (
        "For research purposes only. Not financial advice or a buy/sell recommendation."
    )


class ResearchRequest(BaseModel):
    ticker: str


class JobStatus(BaseModel):
    job_id: str
    ticker: str
    stage: Literal["queued", "collecting", "analysing", "memo_ready", "failed"]
    agents: dict[str, str] = {}     # agent -> pending/running/done/failed
    memo: Memo | None = None
    reliability: Reliability | None = None
    sources: list[Source] = []
    errors: list[str] = []
