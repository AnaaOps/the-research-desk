"""LangGraph workflow: (market | news | macro | fundamentals in parallel) -> synthesis -> fact check.

If the fact checker finds problems, the graph loops back to synthesis once for a rewrite.
"""
import operator
from typing import Annotated, List, Optional, TypedDict
from langgraph.graph import StateGraph, START, END
from .agents.market import run_market
from .agents.news import run_news
from .agents.macro import run_macro
from .agents.fundamentals import LABELS, run_fundamentals
from .agents.synthesis import run_synthesis
from .agents.verifier import check_memo
from .reliability import score
from .jobs import emit, get_job
from .schemas import AgentResult, Verification

MAX_REWRITES = 1


class State(TypedDict, total=False):
    job_id: str
    ticker: str
    simulate_market_timeout: bool
    market: AgentResult
    news: AgentResult
    macro: AgentResult
    fundamentals: AgentResult
    warnings: Annotated[List[str], operator.add]   # reducer: parallel nodes each append their own notices
    memo: object
    reliability: object
    synthesis_error: Optional[str]
    verification: object
    feedback: list          # problems the next draft must fix
    rewrites: int


CORE = ("market", "news", "macro")


def _mark(job_id: str, agent: str, status: str, stage: Optional[str] = None, detail: Optional[str] = None):
    job = get_job(job_id)
    if job:
        job.agents[agent] = status
        if stage:
            job.stage = stage
        emit(job, agent, status, detail)


def _results(state) -> dict:
    """The agents' findings. Fundamentals is optional: it can be absent or failed without stopping the memo."""
    res = {k: state[k] for k in CORE}
    if "fundamentals" in state:
        res["fundamentals"] = state["fundamentals"]
    return res


def _agent_node(name, fn):
    def node(state: State):
        _mark(state["job_id"], name, "running", "collecting")
        res = fn(state["ticker"])
        _mark(state["job_id"], name, "done" if res.ok else "failed")
        return {name: res}
    return node


def market_node(state: State):
    """Market variant carries only an explicit, request-scoped development simulation flag."""
    _mark(state["job_id"], "market", "running", "collecting")
    if state.get("simulate_market_timeout", False):
        res = run_market(state["ticker"], simulate_timeout=True)
    else:
        res = run_market(state["ticker"])
    _mark(state["job_id"], "market", "done" if res.ok else "failed")
    return {"market": res}


def fundamentals_node(state: State):
    _mark(state["job_id"], "fundamentals", "running", "collecting")
    try:
        res = run_fundamentals(state["ticker"])
    except Exception:      # the agent should never raise; if it does, the rest of the report still goes ahead
        res = AgentResult(agent="fundamentals", ok=False, status="error",
                          errors=["Fundamentals could not be loaded."], summary={"reason": "upstream_error"})
    out = {"fundamentals": res}
    if res.status == "partial":
        s = res.summary
        names = [LABELS[x] for x in s["missing"]] + [LABELS[r["field"]] for r in s["rejected"]]
        out["warnings"] = [f"Fundamentals are incomplete: Yahoo Finance gave no usable value for {', '.join(names)}."]
    state_name = "done" if res.status == "success" else ("partial" if res.status == "partial" else "failed")
    _mark(state["job_id"], "fundamentals", state_name, detail=res.summary.get("reason"))
    return out


def synthesis_node(state: State):
    _mark(state["job_id"], "synthesis", "running", "analysing")
    res = _results(state)
    feedback = state.get("feedback")
    memo, error = run_synthesis(state["ticker"], res, feedback)
    _mark(state["job_id"], "synthesis", "done")
    if feedback and error:      # the rewrite failed: keep the first draft rather than a template
        return {"synthesis_error": None, "rewrites": MAX_REWRITES}
    return {"memo": memo, "reliability": score(res), "synthesis_error": error}


def verify_node(state: State):
    _mark(state["job_id"], "verify", "running", "analysing")
    res = _results(state)
    rewrites, earlier = state.get("rewrites", 0), state.get("feedback") or []
    if not res["market"].ok and not res["news"].ok:      # no company data: there is nothing to check against
        _mark(state["job_id"], "verify", "done")
        return {"verification": Verification(status="skipped")}
    issues = check_memo(state["memo"], res)
    if issues is None:                                   # template memo: nothing to check
        result = Verification(status="skipped")
    elif issues and rewrites < MAX_REWRITES:
        _mark(state["job_id"], "verify", "pending")
        return {"feedback": issues, "rewrites": rewrites + 1, "verification": None}
    elif issues:
        result = Verification(status="flagged", issues=issues)
    else:
        result = Verification(status="revised" if earlier else "passed", fixed=earlier)
    _mark(state["job_id"], "verify", "done")
    return {"verification": result}


def build_graph():
    g = StateGraph(State)
    g.add_node("market", market_node)
    g.add_node("news", _agent_node("news", run_news))
    g.add_node("macro", _agent_node("macro", run_macro))
    g.add_node("fundamentals", fundamentals_node)
    g.add_node("synthesis", synthesis_node)
    g.add_node("verify", verify_node)
    for a in ("market", "news", "macro"):   # fan-out: run in parallel
        g.add_edge(START, a)
        g.add_edge(a, "synthesis")          # fan-in: waits for all three
    g.add_edge(START, "fundamentals")       # its own branch: a slow Yahoo call must not hide the other three
    g.add_edge("fundamentals", "synthesis")
    g.add_edge("synthesis", "verify")
    g.add_conditional_edges("verify", lambda s: "synthesis" if s.get("verification") is None else END,
                            ["synthesis", END])
    return g.compile()


graph = build_graph()
