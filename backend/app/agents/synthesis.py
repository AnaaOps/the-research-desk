import json
from ..config import settings
from ..schemas import AgentResult, Memo

SYSTEM = (
    "You are a research assistant. Write a short stock research memo using ONLY the evidence JSON provided. "
    "Never invent numbers. If an agent failed or data is missing, say so. If agents disagree "
    "(e.g. positive news but falling price), list it under disagreements. No buy/sell advice, no predictions. "
    "Return ONLY JSON with keys: market_overview, news_summary, economic_context, final_summary, "
    "risks (list of strings), disagreements (list of strings)."
)


def _fallback(ticker: str, res: dict[str, AgentResult]) -> Memo:
    """Deterministic memo, used when no LLM key is set or the call fails."""
    m, n, e = res["market"], res["news"], res["macro"]
    mk = (f"{ticker} last closed at {m.summary['last_close']} ({m.summary['change_6m_pct']}% over 6 months), "
          f"{m.summary['trend']}.") if m.ok else "Market data unavailable."
    nw = (f"Recent headline tone is {n.summary['overall_tone']} {n.summary['tally']}.") if n.ok else "News unavailable."
    if e.ok:
        parts = []
        for sid, v in e.summary.items():
            if sid == "CPIAUCSL":
                if "yoy_inflation_pct" in v:
                    parts.append(f"inflation (CPI, year over year) {v['yoy_inflation_pct']}%")
            else:
                parts.append(f"{v['label']} {v['latest']}")
        ec = "Macro indicators: " + ", ".join(parts)
    else:
        ec = "Macro data unavailable."
    dis = []
    if m.ok and n.ok and n.summary["overall_tone"] == "positive" and m.summary["change_6m_pct"] < 0:
        dis.append("News tone is positive while the 6-month price change is negative.")
    return Memo(market_overview=mk, news_summary=nw, economic_context=ec,
                final_summary="Evidence summarised above; see sources and reliability score.",
                risks=["Data may be delayed or incomplete."], disagreements=dis)


def run_synthesis(ticker: str, res: dict[str, AgentResult]) -> Memo:
    if not settings.anthropic_api_key:
        return _fallback(ticker, res)
    try:
        import anthropic
        client = anthropic.Anthropic(api_key=settings.anthropic_api_key)
        evidence = {k: v.model_dump(exclude={"sources"}) for k, v in res.items()}
        msg = client.messages.create(
            model=settings.llm_model, max_tokens=1200, system=SYSTEM,
            messages=[{"role": "user", "content": f"Ticker: {ticker}\nEvidence:\n{json.dumps(evidence)}"}],
        )
        text = msg.content[0].text.strip().removeprefix("```json").removesuffix("```").strip()
        return Memo(**json.loads(text))
    except Exception:
        return _fallback(ticker, res)
