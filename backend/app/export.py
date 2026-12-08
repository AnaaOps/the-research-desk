"""Turns a finished report into a downloadable Markdown file."""
from .schemas import JobStatus


def to_markdown(job: JobStatus) -> str:
    m, r = job.memo, job.reliability
    lines = [f"# Research memo: {job.ticker}", "", f"Generated: {job.created_at}  ",
             f"Memo written by: {m.written_by}  ", f"Evidence reliability: **{r.score}/100**", ""]
    for title, text in (("Market overview", m.market_overview), ("News summary", m.news_summary),
                        ("Economic context", m.economic_context), ("Summary", m.final_summary)):
        lines += [f"## {title}", text, ""]
    v = job.verification
    if v and v.status != "skipped":
        lines += ["## Fact check", {"passed": "No problems found.", "revised": "Rewritten once after the check.",
                                    "flagged": "Unresolved points are listed below."}[v.status]]
        lines += [f"- {x}" for x in v.issues] + [""]
    lines += ["## Risks"] + [f"- {x}" for x in m.risks] + [""]
    if m.disagreements:
        lines += ["## Disagreements between sources"] + [f"- {x}" for x in m.disagreements] + [""]
    lines += ["## Reliability breakdown",
              f"Completeness {r.completeness}, freshness {r.freshness}, "
              f"source quality {r.source_quality}, consistency {r.consistency}"]
    lines += [f"- {n}" for n in r.notes] + [""]
    lines += ["## Sources"] + [f"- {s.name} ({(s.data_as_of or 'no date')[:10]}) {s.url or ''}" for s in job.sources]
    lines += ["", f"_{m.disclaimer}_", ""]
    return "\n".join(lines)
