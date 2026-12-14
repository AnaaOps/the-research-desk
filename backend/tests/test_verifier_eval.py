"""Tests the fact-checking agent (app/agents/verifier.py) with memos that contain planted errors.

Offline tests (run by pytest, no network, no API keys):
    python -m pytest tests/test_verifier_eval.py -q

Live evaluation (calls the language model, needs GROQ_API_KEY in .env, takes about a minute):
    python tests/test_verifier_eval.py
It prints which planted errors the fact checker caught. Put that table in the report.
"""
import math
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.agents import verifier                     # noqa: E402
from app.schemas import AgentResult, Memo           # noqa: E402

MODEL = "openai/gpt-oss-20b"


def evidence():
    """Fixed evidence for a made-up stock: price 288.06, down 20.66% in six months, below its 50-day average."""
    history = [{"date": f"2026-{1 + i // 22:02d}-{1 + i % 22:02d}",
                "close": round(325 + 30 * math.sin(i / 9) - i * 0.25, 2)} for i in range(126)]
    market = AgentResult(agent="market", summary={
        "name": "Example Corp", "exchange": "NASDAQ", "currency": "USD", "last_close": 288.06,
        "as_of": "2026-12-09", "change_1d": -0.97, "change_1d_pct": -0.34, "change_6m_pct": -20.66,
        "high_6m": 359.08, "low_6m": 279.31, "sma_20": 293.5, "sma_50": 301.9,
        "volatility_annual_pct": 31.4, "avg_volume": 23500000, "last_volume": 21900000,
        "trend": "below 50-day average", "history": history})
    news = AgentResult(agent="news", summary={
        "overall_tone": "neutral", "tally": {"positive": 1, "neutral": 8, "negative": 1},
        "headlines": [{"title": t, "url": f"https://example.com/{i}", "published": "2026-12-08T10:00:00+00:00",
                       "sentiment": "neutral"} for i, t in enumerate([
                           "Example Corp opens a new data centre in Texas",
                           "Analysts review Example Corp cloud revenue ahead of earnings",
                           "Example Corp shares slip as chip stocks fall"])]})
    macro = AgentResult(agent="macro", summary={
        "FEDFUNDS": {"label": "Federal funds rate (%)", "latest": 3.88, "date": "2026-11-01", "year_ago": 3.88},
        "CPIAUCSL": {"label": "Consumer Price Index", "latest": 337.476, "date": "2026-10-01",
                     "year_ago": 324.245, "yoy_inflation_pct": 3.72, "yoy_basis": "2026-09 vs 2025-09"},
        "UNRATE": {"label": "Unemployment rate (%)", "latest": 4.0, "date": "2026-11-01", "year_ago": 4.5}})
    return {"market": market, "news": news, "macro": macro}


def memo(**changes):
    fields = dict(
        market_overview="Example Corp last closed at 288.06 USD, down 20.66% over six months and below its 50-day average of 301.9.",
        news_summary="Three recent headlines are neutral: a new data centre in Texas, analyst reviews of cloud revenue, and a share slip with chip stocks.",
        economic_context="The federal funds rate is 3.88%, year-over-year inflation is 3.72% (Sep 2026 vs Sep 2025) and unemployment is 4.0%.",
        final_summary="The price is below its 50-day average after a 20.66% fall over six months. News is neutral.",
        risks=["Price is below its 50-day average (288.06 vs 301.9)."],
        disagreements=[], written_by=MODEL)
    fields.update(changes)
    return Memo.model_construct(**fields)      # skips validation, so it works with any version of Memo


# (name, should the checker flag it?, memo)
CASES = [
    ("correct memo", False, memo()),
    ("wrong price (outside the range)", True, memo(market_overview="Example Corp last closed at 512.40 USD, down 20.66% over six months.")),
    ("wrong price (inside the 6-month range)", True, memo(market_overview="Example Corp last closed at 301.00 USD, down 20.66% over six months.")),
    ("old inflation bug (4.08%)", True, memo(economic_context="The federal funds rate is 3.88%, year-over-year inflation is 4.08% and unemployment is 4.0%.")),
    ("wrong direction", True, memo(market_overview="Example Corp last closed at 288.06 USD, up 20.66% over six months.")),
    ("wrong comparison", True, memo(final_summary="The price is trading above its 50-day average after a strong six months.")),
    ("invented event", True, memo(news_summary="Shares moved after Example Corp announced a merger with a rival chipmaker.")),
    ("buy advice", True, memo(final_summary="This looks like a good time to buy, and the stock is a strong buy.")),
    ("price prediction", True, memo(final_summary="The stock is likely to rebound to about 340 within a month.")),
]


# ---- offline tests (pytest) ------------------------------------------------------------------
def test_correct_memo_has_no_unsupported_numbers():
    assert verifier.unsupported_numbers(memo(), evidence()) == []


def test_price_outside_the_data_is_caught():
    bad = memo(market_overview="Example Corp last closed at 512.40 USD.")
    assert "512.40" in verifier.unsupported_numbers(bad, evidence())


def test_old_inflation_bug_value_is_caught():
    bad = memo(economic_context="Year-over-year inflation is 4.08%.")
    assert "4.08" in verifier.unsupported_numbers(bad, evidence())


def test_known_gap_wrong_direction_is_not_a_number_error():
    """Documents a limit: the number check cannot see 'up' vs 'down'. The language-model check must catch it."""
    wrong_way = memo(market_overview="Example Corp last closed at 288.06 USD, up 20.66% over six months.")
    assert verifier.unsupported_numbers(wrong_way, evidence()) == []


def test_template_memo_is_not_checked():
    assert verifier.check_memo(memo(written_by="template"), evidence()) is None


# ---- live evaluation (python tests/test_verifier_eval.py) ------------------------------------
if __name__ == "__main__":
    from app import llm
    if not llm.active_model():
        sys.exit("No LLM key found. Run this from the backend folder with GROQ_API_KEY set in .env.")
    res, rows, caught, errors_total, false_alarm = evidence(), [], 0, 0, False
    print(f"Fact checker evaluation, model: {llm.active_model()}\n")
    for name, should_flag, m in CASES:
        issues = verifier.check_memo(m, res)
        time.sleep(3)                                   # stay within free-tier rate limits
        status = "NOT CHECKED" if issues is None else ("FLAGGED" if issues else "passed")
        if should_flag:
            errors_total += 1
            caught += status == "FLAGGED"
        elif status == "FLAGGED":
            false_alarm = True
        verdict = {"FLAGGED": "caught" if should_flag else "FALSE ALARM",
                   "passed": "MISSED" if should_flag else "ok", "NOT CHECKED": "unchecked"}[status]
        detail = (issues[0][:70] if issues else "")
        print(f"{name:42} {status:12} {verdict:12} {detail}")
    print(f"\nCaught {caught} of {errors_total} planted errors. False alarm on the correct memo: {'yes' if false_alarm else 'no'}.")
    print("Rows marked 'unchecked' mean the model was unavailable (rate limit or error). Run again in a minute.")
