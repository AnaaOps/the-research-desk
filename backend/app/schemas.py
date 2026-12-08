from datetime import datetime, timezone
from typing import Dict, List, Literal, Optional

from pydantic import BaseModel, Field


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


DISCLAIMER = "For research purposes only. Not financial advice or a buy/sell recommendation."


class Source(BaseModel):
    name: str
    url: Optional[str] = None
    fetched_at: str = Field(default_factory=now_iso)
    data_as_of: Optional[str] = None   # when the data itself is from


class AgentResult(BaseModel):
    agent: Literal["market", "news", "macro"]
    ok: bool = True
    summary: dict = Field(default_factory=dict)          # structured findings
    sources: List[Source] = Field(default_factory=list)
    errors: List[str] = Field(default_factory=list)      # shown to the user, never hidden
    used_fallback: bool = False                          # True if the primary source failed


class Reliability(BaseModel):
    score: int                  # 0-100, describes EVIDENCE quality, not prediction
    freshness: int
    completeness: int
    source_quality: int
    consistency: int
    notes: List[str] = Field(default_factory=list)


class Memo(BaseModel):
    market_overview: str
    news_summary: str
    economic_context: str
    final_summary: str
    risks: List[str]
    disagreements: List[str] = Field(default_factory=list)
    disclaimer: str = DISCLAIMER
    written_by: str = "template"   # "template" or the LLM model name


class Verification(BaseModel):
    status: Literal["passed", "revised", "flagged", "skipped"]
    issues: List[str] = Field(default_factory=list)   # still unresolved
    fixed: List[str] = Field(default_factory=list)    # found in the first draft and rewritten


class ResearchRequest(BaseModel):
    ticker: str = Field(max_length=20)


class JobStatus(BaseModel):
    job_id: str
    ticker: str
    stage: Literal["queued", "collecting", "analysing", "memo_ready", "failed"]
    created_at: str = Field(default_factory=now_iso)
    agents: Dict[str, str] = Field(default_factory=dict)   # agent -> pending/running/done/failed
    memo: Optional[Memo] = None
    reliability: Optional[Reliability] = None
    verification: Optional[Verification] = None
    data: Dict[str, dict] = Field(default_factory=dict)    # agent -> structured findings for the UI
    sources: List[Source] = Field(default_factory=list)
    errors: List[str] = Field(default_factory=list)


class HistoryItem(BaseModel):
    job_id: str
    ticker: str
    created_at: str
    score: Optional[int] = None
    written_by: Optional[str] = None
