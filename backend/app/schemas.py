from datetime import datetime, timezone
import re
from typing import Dict, List, Literal, Optional

from pydantic import BaseModel, Field, field_validator, model_validator


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


DISCLAIMER = "For research purposes only. Not financial advice or a buy/sell recommendation."


class Source(BaseModel):
    name: str
    url: Optional[str] = None
    fetched_at: str = Field(default_factory=now_iso)
    data_as_of: Optional[str] = None   # when the data itself is from


class AgentResult(BaseModel):
    agent: Literal["market", "news", "macro", "fundamentals"]
    status: Literal["success", "partial", "timeout", "error"] = "success"
    ok: bool = True
    summary: dict = Field(default_factory=dict)          # structured findings
    sources: List[Source] = Field(default_factory=list)
    errors: List[str] = Field(default_factory=list)      # shown to the user, never hidden
    used_fallback: bool = False                          # True if the primary source failed

    @model_validator(mode="after")
    def align_failed_status(self):
        if not self.ok and self.status == "success":
            self.status = "error"
        return self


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


class Event(BaseModel):
    """One step in a job's trace, in the order it happened."""
    seq: int
    at: str = Field(default_factory=now_iso)
    node: str                      # market, news, macro, fundamentals, synthesis, verify, job
    status: str                    # running, done, partial, failed, pending, memo_ready
    detail: Optional[str] = None


class ResearchRequest(BaseModel):
    ticker: str = Field(max_length=20)
    simulate_market_timeout: bool = False


_EMAIL = re.compile(r"^[^@\s]{1,64}@[^@\s.]+(?:\.[^@\s.]+)+$")


class SignupRequest(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    email: str = Field(max_length=254)
    password: str = Field(min_length=12, max_length=128)

    @field_validator("name")
    @classmethod
    def normalize_name(cls, value: str) -> str:
        value = value.strip()
        if not value or any(ord(char) < 32 for char in value):
            raise ValueError("Name must contain printable characters.")
        return value

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: str) -> str:
        value = value.strip().casefold()
        if len(value) > 254 or not _EMAIL.fullmatch(value):
            raise ValueError("Enter a valid email address.")
        return value


class LoginRequest(BaseModel):
    email: str = Field(max_length=254)
    password: str = Field(min_length=1, max_length=128)

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: str) -> str:
        value = value.strip().casefold()
        if len(value) > 254 or not _EMAIL.fullmatch(value):
            raise ValueError("Enter a valid email address.")
        return value


class UserResponse(BaseModel):
    id: str
    name: str
    email: str
    created_at: str
    role: Literal["user", "admin"] = "user"


class CsrfResponse(BaseModel):
    csrf_token: str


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
    warnings: List[str] = Field(default_factory=list)      # usable but degraded data (partial fundamentals)
    events: List[Event] = Field(default_factory=list)
    market_status: Optional[Literal["success", "partial", "timeout", "error"]] = None


class HistoryItem(BaseModel):
    job_id: str
    ticker: str
    created_at: str
    score: Optional[int] = None
    written_by: Optional[str] = None


class AdminStatsResponse(BaseModel):
    total_users: int
    total_reports: int


class AdminUserItem(BaseModel):
    id: str
    name: str
    email: str
    role: Literal["user", "admin"]
    created_at: str
    report_count: int


class AdminUsersResponse(BaseModel):
    users: List[AdminUserItem]
    page: int
    page_size: int
    total: int
    total_pages: int
