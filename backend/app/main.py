import asyncio
import logging
import time
from collections import defaultdict, deque
from contextlib import asynccontextmanager
from typing import List

from fastapi import BackgroundTasks, Depends, FastAPI, HTTPException, Request, Response, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import PlainTextResponse
from fastapi.staticfiles import StaticFiles

from . import assistant_routes, auth, database, llm, markets
from .config import BACKEND_DIR, settings
from .export import to_markdown
from .graph import graph
from .jobs import cache_get, cache_put, create_job, emit, get_job
from .schemas import Credentials, HistoryItem, JobStatus, ResearchRequest, SignupRequest, User
from .validation import clean_ticker

log = logging.getLogger("research_desk")
FRONTEND_DIR = BACKEND_DIR.parent / "frontend"
_hits = defaultdict(deque)   # client ip -> request times


@asynccontextmanager
async def lifespan(_app: FastAPI):
    database.init_db()
    yield


app = FastAPI(title="The Research Desk API", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=[settings.frontend_origin],
                   allow_methods=["*"], allow_headers=["*"])


app.include_router(assistant_routes.router)


def _check_rate(ip: str, limit: int = 0):
    now, q = time.time(), _hits[ip]
    while q and now - q[0] > 60:
        q.popleft()
    if len(q) >= (limit or settings.rate_limit_per_minute):
        raise HTTPException(429, "Too many requests. Please wait a minute and try again.")
    q.append(now)


def _run(job_id: str, ticker: str):
    job = get_job(job_id)
    try:
        out = graph.invoke({"job_id": job_id, "ticker": ticker})
        results = {k: out[k] for k in ("market", "news", "macro", "fundamentals") if k in out}
        job.memo, job.reliability = out["memo"], out["reliability"]
        job.verification = out["verification"]
        job.data = {k: r.summary for k, r in results.items()}
        job.sources = [s for r in results.values() for s in r.sources]
        job.errors = [e for r in results.values() for e in r.errors]
        job.warnings = out.get("warnings", [])
        if out.get("synthesis_error"):
            job.errors.append(out["synthesis_error"])
        emit(job, "job", "memo_ready")        # before the stage flips, so a WebSocket never misses it
        job.stage = "memo_ready"
        database.save_report(job)
        # Do not cache a total failure, or a run where Yahoo fundamentals failed: a retry should retry.
        if any(results[k].ok for k in ("market", "news", "macro")) and results["fundamentals"].status != "failed":
            cache_put(ticker, job)
    except Exception:
        log.exception("Research job %s failed", job_id)
        job.errors = ["The research job failed. See the server log for details."]
        emit(job, "job", "failed")
        job.stage = "failed"


@app.get("/api/health")
def health():
    return {"status": "ok", "llm": llm.active_model(),
            "finnhub": bool(settings.finnhub_api_key), "fred_key": bool(settings.fred_api_key)}


def _ip(request: Request) -> str:
    return request.client.host if request.client else "unknown"


def _set_cookie(response: Response, request: Request, token: str):
    secure = request.url.scheme == "https" or request.headers.get("x-forwarded-proto") == "https"
    response.set_cookie(auth.COOKIE, token, max_age=settings.session_days * 86400, httponly=True,
                        samesite="lax", secure=secure, path="/")


@app.post("/api/auth/signup", response_model=User, status_code=201)
def signup(req: SignupRequest, request: Request, response: Response):
    _check_rate("auth:" + _ip(request), settings.auth_rate_limit_per_minute)
    email, name = auth.check_signup(req.email, req.password, req.name)
    user = database.create_user(email, name, auth.hash_password(req.password))
    if not user:
        raise HTTPException(409, "An account with this email already exists. Try logging in.")
    _set_cookie(response, request, auth.new_session(user.id))
    return user


@app.post("/api/auth/login", response_model=User)
def login(req: Credentials, request: Request, response: Response):
    _check_rate("auth:" + _ip(request), settings.auth_rate_limit_per_minute)
    found = database.find_user((req.email or "").strip().lower())
    if not found:
        auth.burn_time(req.password)
    if not found or not auth.verify_password(req.password, found[1]):
        raise HTTPException(401, "Incorrect email or password.")
    _set_cookie(response, request, auth.new_session(found[0].id))
    return found[0]


@app.post("/api/auth/logout", status_code=204)
def logout(request: Request, response: Response):
    auth.end_session(request.cookies.get(auth.COOKIE))
    response.delete_cookie(auth.COOKIE, path="/")


@app.get("/api/auth/me", response_model=User)
def me(user: User = Depends(auth.current_user)):
    return user


MAX_WATCHLIST = 25


@app.get("/api/market/overview")
def market_overview():
    return markets.overview()


@app.get("/api/watchlist")
def get_watchlist(user: User = Depends(auth.current_user)):
    tickers = database.watchlist(user.id)
    q = markets.quotes(tickers) if tickers else {}
    return [{"ticker": t, **q[t]} for t in tickers]


@app.post("/api/watchlist", status_code=201)
def add_watch(req: ResearchRequest, user: User = Depends(auth.current_user)):
    ticker = clean_ticker(req.ticker)
    current = database.watchlist(user.id)
    if ticker not in current and len(current) >= MAX_WATCHLIST:
        raise HTTPException(409, f"Your watchlist is full ({MAX_WATCHLIST} tickers). Remove one first.")
    database.watch_add(user.id, ticker)
    return {"ticker": ticker}


@app.delete("/api/watchlist/{ticker}", status_code=204)
def remove_watch(ticker: str, user: User = Depends(auth.current_user)):
    database.watch_remove(user.id, clean_ticker(ticker))


@app.post("/api/research", response_model=JobStatus, status_code=202)
def start_research(req: ResearchRequest, bg: BackgroundTasks, request: Request,
                   user: User = Depends(auth.current_user)):
    ticker = clean_ticker(req.ticker)
    cached = cache_get(ticker, settings.cache_ttl_seconds)
    if cached:
        database.link_report(user.id, cached.job_id)
        return cached
    _check_rate(f"user:{user.id}")
    job = create_job(ticker)
    database.link_report(user.id, job.job_id)
    bg.add_task(_run, job.job_id, ticker)
    return job


@app.websocket("/api/ws/research/{job_id}")
async def watch_research(ws: WebSocket, job_id: str):
    """Streams the job's trace: {"type":"event",...} per step, then {"type":"complete","job":{...}}."""
    if not auth.socket_user(ws):
        await ws.close(code=4401)
        return
    job = get_job(job_id)
    if not job:
        await ws.close(code=4404)
        return
    await ws.accept()
    sent = 0
    try:
        while True:
            for event in list(job.events)[sent:]:
                await ws.send_json({"type": "event", **event.model_dump()})
                sent += 1
            if job.stage in ("memo_ready", "failed"):
                await ws.send_json({"type": "complete", "job": job.model_dump()})
                break
            await asyncio.sleep(0.2)
        await ws.close()
    except WebSocketDisconnect:
        pass


@app.get("/api/research/{job_id}", response_model=JobStatus)
def get_research(job_id: str, user: User = Depends(auth.current_user)):
    job = get_job(job_id)
    if not job:
        raise HTTPException(404, "Job not found")
    return job


@app.get("/api/research/{job_id}/memo.md", response_class=PlainTextResponse)
def download_memo(job_id: str, user: User = Depends(auth.current_user)):
    job = get_job(job_id)
    if not job or not job.memo:
        raise HTTPException(404, "No finished memo for this job")
    return PlainTextResponse(to_markdown(job), media_type="text/markdown", headers={
        "Content-Disposition": f'attachment; filename="{job.ticker}-research-memo.md"'})


@app.get("/api/history", response_model=List[HistoryItem])
def get_history(user: User = Depends(auth.current_user)):
    return database.history(user.id)


# The web page is served by the same server, so one command runs the whole project.
if FRONTEND_DIR.is_dir():
    app.mount("/", StaticFiles(directory=str(FRONTEND_DIR), html=True), name="frontend")
