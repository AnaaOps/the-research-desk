"""LangGraph workflow: (market | news | macro in parallel) -> synthesis -> reliability."""
from typing import Optional, TypedDict
from langgraph.graph import StateGraph, START, END
from .agents.market import run_market
from .agents.news import run_news
from .agents.macro import run_macro
from .agents.synthesis import run_synthesis
from .reliability import score
from .jobs import get_job
from .schemas import AgentResult


class State(TypedDict, total=False):
    job_id: str
    ticker: str
    market: AgentResult
    news: AgentResult
    macro: AgentResult
    memo: object
    reliability: object
    synthesis_error: Optional[str]


def _mark(job_id: str, agent: str, status: str, stage: Optional[str] = None):
    job = get_job(job_id)
    if job:
        job.agents[agent] = status
        if stage:
            job.stage = stage


def _agent_node(name, fn):
    def node(state: State):
        _mark(state["job_id"], name, "running", "collecting")
        res = fn(state["ticker"])
        _mark(state["job_id"], name, "done" if res.ok else "failed")
        return {name: res}
    return node


def synthesis_node(state: State):
    _mark(state["job_id"], "synthesis", "running", "analysing")
    res = {k: state[k] for k in ("market", "news", "macro")}
    memo, error = run_synthesis(state["ticker"], res)
    rel = score(res)
    _mark(state["job_id"], "synthesis", "done")
    return {"memo": memo, "reliability": rel, "synthesis_error": error}


def build_graph():
    g = StateGraph(State)
    g.add_node("market", _agent_node("market", run_market))
    g.add_node("news", _agent_node("news", run_news))
    g.add_node("macro", _agent_node("macro", run_macro))
    g.add_node("synthesis", synthesis_node)
    for a in ("market", "news", "macro"):   # fan-out: run in parallel
        g.add_edge(START, a)
        g.add_edge(a, "synthesis")          # fan-in: waits for all three
    g.add_edge("synthesis", END)
    return g.compile()


graph = build_graph()
