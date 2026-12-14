"""Scores EVIDENCE quality (0-100). It does not predict stock movement."""
from datetime import datetime, timezone
from typing import Dict, Optional
from .schemas import AgentResult, Reliability

TRUSTED = ("yahoo", "fred", "reuters", "bloomberg", "wsj", "wall street journal", "financial times",
           "cnbc", "barron", "associated press")


def _age_days(s: Optional[str]) -> Optional[float]:
    if not s:
        return None
    try:
        if s.isdigit():
            dt = datetime.fromtimestamp(int(s), tz=timezone.utc)
        else:
            dt = datetime.fromisoformat(s.replace("Z", "+00:00"))
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
        return (datetime.now(timezone.utc) - dt).total_seconds() / 86400
    except Exception:
        return None


def score(res: Dict[str, AgentResult]) -> Reliability:
    notes = []
    # completeness: share of agents that returned data
    ok = [a for a in res.values() if a.ok]
    weight = sum(0.5 if a.status == "partial" else 1 for a in ok)    # a partial agent counts as half
    completeness = round(weight / len(res) * 100)
    for a in res.values():
        if not a.ok:
            notes.append(f"{a.agent} agent failed: {'; '.join(a.errors)}")
        elif a.status == "partial":
            notes.append(f"{a.agent} agent returned partial evidence.")

    # freshness: per-agent penalty by age of data (macro is monthly and published late, so tolerate more)
    fresh = []
    for a in ok:
        ages = [x for x in (_age_days(s.data_as_of) for s in a.sources) if x is not None]
        if not ages:
            fresh.append(40); notes.append(f"{a.agent}: no timestamps on data.")
            continue
        limit = 120 if a.agent == "macro" else 7
        fresh.append(max(0, round(100 - (min(ages) / limit) * 100)))
    freshness = round(sum(fresh) / len(fresh)) if fresh else 0

    # source quality: fraction of sources from trusted names
    srcs = [s for a in ok for s in a.sources]
    # judged by publisher name: a link hosted on yahoo.com does not make the publisher trusted
    trusted = sum(any(t in s.name.lower() for t in TRUSTED) for s in srcs)
    source_quality = round(trusted / len(srcs) * 100) if srcs else 0
    for a in ok:
        if a.used_fallback:
            source_quality = max(0, source_quality - 10)
            notes.append(f"{a.agent}: primary source failed, used fallback (lower confidence).")

    # consistency: start at 100, deduct for conflicts
    consistency = 100
    m, n = res.get("market"), res.get("news")
    if m and n and m.ok and n.ok:
        if ("overall_tone" in n.summary and "change_6m_pct" in m.summary and
            m.summary["change_6m_pct"] is not None and
            ((n.summary["overall_tone"] == "positive" and m.summary["change_6m_pct"] < 0) or
             (n.summary["overall_tone"] == "negative" and m.summary["change_6m_pct"] > 0))):
            consistency -= 30
            notes.append("News tone and price trend disagree.")

    total = round(0.3 * completeness + 0.3 * freshness + 0.2 * source_quality + 0.2 * consistency)
    # Cap: a report missing agents can never look highly reliable
    cap = round(20 + completeness * 0.8)   # 33 -> 46, 67 -> 74, 100 -> 100
    if total > cap:
        notes.append(f"Score capped at {cap} because some agents returned no data.")
        total = cap
    return Reliability(score=total, freshness=freshness, completeness=completeness,
                       source_quality=source_quality, consistency=consistency, notes=notes)
