"""Fundamentals agent: normal, partial, malformed, timeout and concurrent cases. No network."""
import threading
import time

import pytest

from app.agents import fundamentals as fa
from app.agents.fundamentals import run_fundamentals, validate
from app.config import settings

FULL = {"marketCap": 3.0e12, "totalRevenue": 4.0e11, "trailingPE": 31.2, "forwardPE": 28.0, "priceToBook": 45.1,
        "trailingEps": 6.4, "profitMargins": 0.246, "beta": 1.2, "fiftyTwoWeekHigh": 260.0, "fiftyTwoWeekLow": 160.0,
        "sector": "Technology", "industry": "Consumer Electronics"}
no_sleep = lambda s: None


@pytest.fixture(autouse=True)
def fast(monkeypatch):
    monkeypatch.setattr(settings, "fundamentals_timeout_seconds", 0.1)
    monkeypatch.setattr(settings, "fundamentals_retries", 1)
    monkeypatch.setattr(settings, "fundamentals_max_concurrency", 3)
    fa.reset()
    yield
    fa.reset()


# --- validate ------------------------------------------------------------------------------------------

def test_full_payload_is_ok():
    fields, missing, rejected = validate(FULL)
    assert missing == [] and rejected == []
    assert fields["market_cap"] == 3_000_000_000_000 and fields["profit_margin_pct"] == 24.6


def test_missing_fields_are_listed_not_filled():
    fields, missing, _ = validate({"marketCap": 5e9, "sector": "Energy"})
    assert set(fields) == {"market_cap", "sector"}
    assert "trailing_pe" in missing and "trailing_pe" not in fields      # no 0, no None placeholder


@pytest.mark.parametrize("bad", [float("nan"), float("inf"), "Infinity", "31.2", True, [1], {"a": 1}, -5, 0])
def test_malformed_pe_is_rejected_with_reason(bad):
    fields, _, rejected = validate({**FULL, "trailingPE": bad})
    assert "trailing_pe" not in fields
    assert [r["field"] for r in rejected] == ["trailing_pe"]


def test_negative_eps_is_valid_but_negative_pe_is_not():
    fields, _, rejected = validate({**FULL, "trailingEps": -2.5, "trailingPE": -10})
    assert fields["eps_trailing"] == -2.5 and rejected[0]["field"] == "trailing_pe"


def test_contradictory_52_week_range_drops_both():
    fields, _, rejected = validate({**FULL, "fiftyTwoWeekLow": 300.0, "fiftyTwoWeekHigh": 100.0})
    assert "week52_low" not in fields and "week52_high" not in fields and len(rejected) == 2


def test_text_boundaries():
    assert "sector" in validate({**FULL, "sector": "x" * 80})[0]
    assert "sector" not in validate({**FULL, "sector": "x" * 81})[0]
    assert "sector" not in validate({**FULL, "sector": 12})[0]


def test_unknown_yahoo_keys_never_pass_through():
    fields, _, _ = validate({**FULL, "address1": "1 Infinite Loop", "phone": "123"})
    assert "address1" not in fields and "phone" not in fields


def test_non_dict_is_malformed():
    with pytest.raises(ValueError):
        validate(["not", "a", "dict"])


# --- run_fundamentals ------------------------------------------------------------------------------------

def test_success():
    r = run_fundamentals("AAPL", provider=lambda t: FULL, sleep=no_sleep)
    assert (r.ok, r.status) == (True, "success") and r.summary["attempts"] == 1 and r.errors == []
    assert r.sources[0].name.startswith("Yahoo Finance")


def test_partial_is_ok_but_marked():
    r = run_fundamentals("AAPL", provider=lambda t: {"marketCap": 5e9, "trailingPE": "n/a"}, sleep=no_sleep)
    assert (r.ok, r.status) == (True, "partial")
    assert r.summary["fields"] == {"market_cap": 5_000_000_000}
    assert [x["field"] for x in r.summary["rejected"]] == ["trailing_pe"]


@pytest.mark.parametrize("payload,reason", [({}, "no_data"), (None, "no_data"), ({"trailingPegRatio": None}, "no_data"),
                                            ("<html>", "malformed"), ({"marketCap": "x"}, "no_data")])
def test_nothing_usable_fails_without_retry(payload, reason):
    calls = []
    r = run_fundamentals("ZZZY", provider=lambda t: calls.append(1) or payload, sleep=no_sleep)
    assert (r.ok, r.status, r.summary["reason"]) == (False, "timeout" if reason == "timeout" else "error", reason)
    assert len(calls) == 1 and r.summary["fields"] == {}


def test_timeout_then_retry_succeeds():
    gate, calls = threading.Event(), []

    def provider(t):
        calls.append(1)
        if len(calls) == 1:
            gate.wait(5)          # first call hangs past the deadline
            return FULL
        return FULL

    sleeps = []
    r = run_fundamentals("AAPL", provider=provider, sleep=sleeps.append)
    gate.set()
    assert r.status == "success" and sleeps == [settings.fundamentals_backoff_seconds]


def test_timeout_on_every_attempt_fails_with_clear_message():
    gate = threading.Event()
    r = run_fundamentals("AAPL", provider=lambda t: gate.wait(5), sleep=no_sleep)
    gate.set()
    assert (r.ok, r.status, r.summary["reason"], r.summary["attempts"]) == (False, "timeout", "timeout", 2)
    assert r.errors == ["Yahoo Finance did not answer within 0.1 seconds (2 attempts)."]


def test_upstream_error_is_retried_and_message_hides_details():
    def provider(t):
        raise ConnectionError("https://query2.finance.yahoo.com/v10?crumb=SECRET123 refused")

    r = run_fundamentals("AAPL", provider=provider, sleep=no_sleep)
    assert r.summary["reason"] == "upstream_error" and r.summary["attempts"] == 2
    assert "SECRET123" not in str(r.model_dump()) and "yahoo.com/v10" not in str(r.model_dump())


def test_zero_retries_means_one_attempt(monkeypatch):
    monkeypatch.setattr(settings, "fundamentals_retries", 0)
    gate = threading.Event()
    r = run_fundamentals("AAPL", provider=lambda t: gate.wait(5), sleep=no_sleep)
    gate.set()
    assert r.summary["attempts"] == 1 and "1 attempt)" in r.errors[0]


# --- concurrency -------------------------------------------------------------------------------------------

def test_same_ticker_shares_one_yahoo_call():
    gate, calls = threading.Event(), []

    def provider(t):
        calls.append(t)
        gate.wait(5)
        return FULL

    results = []
    threads = [threading.Thread(target=lambda: results.append(
        run_fundamentals("AAPL", provider=provider, sleep=no_sleep))) for _ in range(4)]
    for t in threads:
        t.start()
    time.sleep(0.02)
    gate.set()
    for t in threads:
        t.join()
    assert len(calls) == 1 and [r.status for r in results] == ["success"] * 4


def test_other_tickers_are_not_blocked_by_a_hung_one():
    gate = threading.Event()

    def provider(t):
        if t == "SLOW":
            gate.wait(5)
        return FULL

    slow, fast = {}, {}
    a = threading.Thread(target=lambda: slow.update(r=run_fundamentals("SLOW", provider=provider, sleep=no_sleep)))
    a.start()
    fast["r"] = run_fundamentals("AAPL", provider=provider, sleep=no_sleep)
    a.join()
    gate.set()
    assert fast["r"].status == "success" and slow["r"].summary["reason"] == "timeout"


def test_over_capacity_fails_fast_as_busy(monkeypatch):
    monkeypatch.setattr(settings, "fundamentals_max_concurrency", 2)
    fa.reset()
    gate = threading.Event()
    hung = [threading.Thread(target=run_fundamentals, args=(t, lambda x: gate.wait(5), no_sleep)) for t in ("A", "B")]
    for t in hung:
        t.start()
    time.sleep(0.05)
    started = time.monotonic()
    r = run_fundamentals("C", provider=lambda t: FULL, sleep=no_sleep)
    assert r.summary["reason"] == "busy" and time.monotonic() - started < 0.1
    gate.set()
    for t in hung:
        t.join()


def test_slot_is_released_after_a_hung_call_finishes():
    gate = threading.Event()
    run_fundamentals("A", provider=lambda t: gate.wait(5), sleep=no_sleep)      # times out, call still running
    gate.set()
    time.sleep(0.05)
    assert run_fundamentals("A", provider=lambda t: FULL, sleep=no_sleep).status == "success"
