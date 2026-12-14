# Fault-tolerant fundamentals agent

Live site: https://the-research-desk-f68t.onrender.com/ · Source: https://github.com/AnaaOps/the-research-desk

## 1. What existed before (data flow)

```
POST /api/research -> create_job -> BackgroundTask _run -> LangGraph
   START -> market | news | macro  (parallel) -> synthesis -> verify -(issues, once)-> synthesis
Browser polls GET /api/research/{id}; finished reports are saved to SQLite and cached for 5 minutes.
```

Shared state: `State` (graph.py), `JobStatus` (schemas.py). Consumers: `frontend/app.js` (Progress, Report),
`export.py` (Markdown), `reliability.py`, `synthesis.py`, `verifier.py`.

## 2. What was added

```
START -> market | news | macro | fundamentals  (parallel) -> synthesis -> verify
```

| Area | Change |
|---|---|
| `agents/fundamentals.py` (new) | Yahoo `.info` call with per-attempt deadline, retry, single flight, concurrency cap, field validation |
| `graph.py` | `fundamentals` node and edges; `warnings` field with an `operator.add` reducer so parallel nodes can each add a notice |
| `schemas.py` | `AgentResult.agent` accepts `fundamentals`; new `AgentResult.status` (`ok`/`partial`/`failed`, default `ok`); `Event`; `JobStatus.events` and `.warnings` (both default empty, so old saved reports still load) |
| `jobs.py` | `emit()` appends a numbered event under a lock (parallel nodes write from different threads) |
| `main.py` | `/api/ws/research/{job_id}` WebSocket; failed-fundamentals runs are not cached |
| `reliability.py` | Partial counts half toward completeness; failed counts zero |
| `synthesis.py` / `verifier.py` | The model sees fundamentals values plus `not_available`; the number checker now covers them |
| `frontend/app.js` | Fundamentals card (ok / partial / failed), "Partial data" banner, run trace |
| `config.py` | `FUNDAMENTALS_TIMEOUT_SECONDS` (8), `_RETRIES` (1), `_BACKOFF_SECONDS` (0.5), `_MAX_CONCURRENCY` (4) |

## 3. Behaviour by case

| Case | Result |
|---|---|
| Normal | `ok`, all 12 fields, one attempt |
| Some fields absent or invalid | `partial`: present fields shown; the rest listed under `missing` / `rejected` with a reason; a warning is raised; completeness counts half |
| Nothing usable (`{}`, `None`, only null keys) | `failed`, reason `no_data`, not retried |
| Not a JSON object | `failed`, reason `malformed`, not retried |
| Yahoo slower than the deadline | the attempt is abandoned; one retry starts a fresh call after a back-off; then `failed`, reason `timeout` |
| Network error or rate limit | same as timeout, reason `upstream_error`; message never contains the raw exception, URL or crumb |
| Same ticker requested at once | one Yahoo call is shared |
| Many slow lookups | at most 4 outstanding calls; a hung call keeps its slot until it returns; extra requests fail at once with reason `busy` |
| Any failure | market, news, macro, memo and fact check still complete. The memo says fundamentals were unavailable and quotes none |

Validation rules: only whitelisted keys are read; booleans, numeric strings, NaN and infinity are rejected; ratios and
sizes must be above zero; EPS may be negative; text is at most 80 characters; a 52-week low above the high drops both.
A rejected value is reported, never replaced with zero.

## 4. Event trace (live run, Yahoo timeout forced with a 1 ms deadline)

```
1 fundamentals running        6 market done          11 verify running
2 macro running               7 news done            12 verify done
3 market running              8 macro done          13 job memo_ready
4 news running                9 synthesis running
5 fundamentals failed timeout 10 synthesis done
```

The same events stream over the WebSocket as `{"type":"event","seq":5,"node":"fundamentals","status":"failed","detail":"timeout",...}`
followed by `{"type":"complete","job":{...}}`.

## 5. Sample payloads (`job.data.fundamentals`)

Success: `{"reason":null,"fields":{"market_cap":4920000000000,"trailing_pe":37.71,"sector":"Technology",...},"missing":[],"rejected":[],"attempts":1,"elapsed_ms":640}`

Partial (SPY, real run): `{"reason":null,"fields":{"trailing_pe":21.4,"price_to_book":1.64,"week52_high":781.62,"week52_low":629.28},"missing":["market_cap","revenue","forward_pe",...],"rejected":[],"attempts":1,...}`

Failure: `{"reason":"timeout","fields":{},"missing":[all 12],"rejected":[],"attempts":2,"elapsed_ms":108}` with
`errors: ["Yahoo Finance did not answer within 0.001 seconds (2 attempts)."]`

## 6. Interface states

| State | What the user sees |
|---|---|
| In progress | "Fundamentals: working" in the progress line, updated over the WebSocket (polling if the socket is blocked) |
| Success | Table of 12 figures, no badge |
| Partial | Amber "Partial" badge, amber "Partial data" banner, missing rows say "Not available", rejected values explained |
| Failed | Amber panel: reason in plain words, attempt count, a statement that nothing else depends on it, a "Try again" button |
| Done | Progress line gone, "How this report was built" lists every step with timing |

## 7. Trade-offs

* A Python thread cannot be killed, so a timed-out call is abandoned, not cancelled. The concurrency cap bounds the cost.
* A retry starts a fresh call rather than waiting on the stuck one, because a stuck socket rarely recovers.
* Fundamentals is its own graph branch so a slow Yahoo call cannot hold up the other agents' progress display, but synthesis still waits for it (at most about 17 seconds with defaults).
* A failed result is not cached, so "Try again" really retries; the cost is one extra Yahoo call per retry.
* `.info` values come from an unofficial endpoint and may be stale; the source line shows when they were fetched.

## 8. Tests and checks

```bash
cd backend && source .venv/bin/activate
pytest -q                                   # 102 passed, no network
pytest tests/test_fundamentals.py -q        # unit: validation, timeout, retry, concurrency
pytest tests/test_fundamentals_flow.py -q   # graph, API, Markdown, WebSocket
pytest tests/test_auth.py -q                # accounts and access control
```

Checking existing tickers by hand: log in, search AAPL (all 12 fields), SPY (partial) and TCS.NS; the price chart, news,
economy, memo and fact check must look the same as before. To force the failure state:
`FUNDAMENTALS_TIMEOUT_SECONDS=0.001 uvicorn app.main:app --port 8001`.
