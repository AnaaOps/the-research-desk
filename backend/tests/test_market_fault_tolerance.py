from concurrent.futures import ThreadPoolExecutor

import pandas as pd

from app.agents import market as market_agent
from app.config import settings


def history(rows=None):
    if rows is None:
        dates = pd.bdate_range(end="2026-11-03", periods=130)
        rows = [(100 + i, 102 + i, 99 + i, 101 + i, 1000 + i) for i in range(len(dates))]
        return pd.DataFrame(rows, columns=["Open", "High", "Low", "Close", "Volume"], index=dates)
    return pd.DataFrame(rows, columns=["Open", "High", "Low", "Close", "Volume"],
                        index=pd.date_range("2026-11-01", periods=len(rows), freq="D"))


class FakeTicker:
    def __init__(self, symbol, histories, metadata=None):
        self.symbol = symbol
        self.histories = histories
        self.history_metadata = ({"longName": symbol, "fullExchangeName": "NASDAQ", "currency": "USD"}
                                 if metadata is None else metadata)

    def history(self, period, timeout, raise_errors):
        assert period == "6mo"
        assert timeout == settings.yahoo_finance_timeout_seconds
        assert raise_errors is True
        item = self.histories[self.symbol]
        if isinstance(item, Exception):
            raise item
        return item


def install(monkeypatch, histories, metadata=None):
    calls = []
    def factory(symbol):
        calls.append(symbol)
        return FakeTicker(symbol, histories, metadata)
    monkeypatch.setattr(market_agent.yf, "Ticker", factory)
    monkeypatch.setattr(settings, "yahoo_finance_retries", 2)
    monkeypatch.setattr(settings, "yahoo_finance_retry_delay_seconds", 0)
    return calls


def test_success_uses_timeout_and_preserves_summary(monkeypatch):
    calls = install(monkeypatch, {"AAPL": history()})
    result = market_agent.run_market("AAPL")
    assert result.status == "success" and result.ok
    assert result.summary["last_close"] == 230
    assert result.summary["history"][-1] == {"date": "2026-11-03", "close": 230}
    assert calls == ["AAPL"]


def test_timeout_then_success_retries_once(monkeypatch):
    sequence = iter([TimeoutError("private internal detail"), history()])
    calls = []
    def factory(symbol):
        calls.append(symbol)
        item = next(sequence)
        return FakeTicker(symbol, {symbol: item})
    monkeypatch.setattr(market_agent.yf, "Ticker", factory)
    monkeypatch.setattr(settings, "yahoo_finance_retries", 1)
    monkeypatch.setattr(settings, "yahoo_finance_retry_delay_seconds", 0)
    result = market_agent.run_market("AAPL")
    assert result.ok and len(calls) == 2


def test_timeout_exhaustion_is_sanitized_and_bounded(monkeypatch):
    calls = install(monkeypatch, {"AAPL": TimeoutError("token=secret stack detail")})
    result = market_agent.run_market("AAPL")
    assert result.status == "timeout" and not result.ok
    assert len(calls) == 3
    assert "secret" not in " ".join(result.errors)


def test_zero_retries_performs_exactly_one_attempt(monkeypatch):
    calls = install(monkeypatch, {"AAPL": TimeoutError("request timeout")})
    monkeypatch.setattr(settings, "yahoo_finance_retries", 0)
    result = market_agent.run_market("AAPL")
    assert result.status == "timeout" and len(calls) == 1


def test_empty_history_and_unexpected_type_fail_safely(monkeypatch):
    for value in (pd.DataFrame(), {"Close": [1]}):
        install(monkeypatch, {"AAPL": value})
        result = market_agent.run_market("AAPL")
        assert not result.ok and result.status == "error"


def test_partial_valid_history_rejects_bad_ohlc_and_missing_fields(monkeypatch):
    rows = [(100, 102, 99, 101, 1000), (101, 90, 100, 103, 1200)]
    install(monkeypatch, {"AAPL": history(rows)}, metadata={})
    result = market_agent.run_market("AAPL")
    assert result.ok and result.status == "partial"
    assert len(result.summary["history"]) == 1
    assert result.summary["last_close"] == 101
    assert "invalid_history_records" in result.summary["unavailable_fields"]
    assert result.summary["currency"] == ""


def test_invalid_dates_preserve_well_formed_rows(monkeypatch):
    frame = history([(100, 102, 99, 101, 1000), (101, 104, 100, 103, 1200), (103, 105, 102, 104, 1100)])
    frame.index = ["2026-11-01", "not-a-date", "2026-11-03"]
    install(monkeypatch, {"AAPL": frame})
    result = market_agent.run_market("AAPL")
    assert result.ok and result.status == "partial"
    assert [row["date"] for row in result.summary["history"]] == ["2026-11-01", "2026-11-03"]


def test_missing_volume_is_not_replaced_with_zero(monkeypatch):
    frame = history()
    frame["Volume"] = frame["Volume"].astype(object)
    frame.loc[frame.index[-1], "Volume"] = float("nan")
    install(monkeypatch, {"AAPL": frame})
    result = market_agent.run_market("AAPL")
    assert result.status == "partial"
    assert result.summary["last_volume"] is None
    assert "volume" in result.summary["unavailable_fields"]


def test_malformed_volume_does_not_discard_valid_close(monkeypatch):
    frame = history()
    frame["Volume"] = frame["Volume"].astype(object)
    frame.loc[frame.index[-1], "Volume"] = "not-a-volume"
    install(monkeypatch, {"AAPL": frame})
    result = market_agent.run_market("AAPL")
    assert result.ok and result.status == "partial"
    assert result.summary["last_close"] == 230
    assert result.summary["last_volume"] is None


def test_invalid_configuration_is_rejected(monkeypatch):
    monkeypatch.setattr(settings, "yahoo_finance_timeout_seconds", 0)
    result = market_agent.run_market("AAPL")
    assert not result.ok and result.status == "error"


def test_retry_and_timeout_configuration_boundaries(monkeypatch):
    invalid = (("yahoo_finance_timeout_seconds", -1), ("yahoo_finance_timeout_seconds", float("nan")),
               ("yahoo_finance_retries", -1), ("yahoo_finance_retries", 11),
               ("yahoo_finance_retry_delay_seconds", -0.1))
    for key, value in invalid:
        monkeypatch.setattr(settings, key, value)
        result = market_agent.run_market("AAPL")
        assert not result.ok and result.status == "error"


def test_concurrent_tickers_are_request_scoped(monkeypatch):
    calls = install(monkeypatch, {"AAA": history(), "BBB": history([(200, 205, 198, 202, 900),
                                                                       (202, 207, 201, 206, 1100)])})
    with ThreadPoolExecutor(max_workers=2) as pool:
        a, b = list(pool.map(market_agent.run_market, ["AAA", "BBB"]))
    assert a.summary["last_close"] == 230
    assert b.summary["last_close"] == 206
    assert sorted(calls) == ["AAA", "BBB"]


def test_concurrent_timeout_does_not_affect_successful_ticker(monkeypatch):
    install(monkeypatch, {"AAA": TimeoutError("request timeout"), "BBB": history()})
    with ThreadPoolExecutor(max_workers=2) as pool:
        timed_out, succeeded = list(pool.map(market_agent.run_market, ["AAA", "BBB"]))
    assert timed_out.status == "timeout" and not timed_out.ok
    assert succeeded.status == "success" and succeeded.summary["last_close"] == 230
