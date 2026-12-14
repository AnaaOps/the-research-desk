"""Market overview and watchlist."""
import time

import pytest

from app import markets


def fake(symbol):
    if symbol == "BAD":
        raise ConnectionError("down")
    if symbol == "ZERO":
        return {"price": 0, "previous": 1}
    if symbol == "NAN":
        return {"price": float("nan"), "previous": 1}
    return {"price": 110.0, "previous": 100.0, "currency": "USD"}


@pytest.fixture(autouse=True)
def patch_quotes(monkeypatch):
    monkeypatch.setattr(markets, "_yahoo_quote", fake)


def test_overview_is_public_and_lists_all_indices(unauthenticated_client):
    data = unauthenticated_client.get("/api/market/overview").json()
    assert [d["name"] for d in data] == ["S&P 500", "Nasdaq", "Dow Jones", "Nifty 50", "Sensex"]
    assert data[0]["price"] == 110.0 and data[0]["change"] == 10.0 and data[0]["change_pct"] == 10.0


@pytest.mark.parametrize("sym", ["BAD", "ZERO", "NAN"])
def test_bad_quotes_have_no_price_not_a_fake_one(sym):
    q = markets.quotes([sym])[sym]
    assert q["price"] is None and q["error"]


def test_quotes_are_cached(monkeypatch):
    calls = []
    monkeypatch.setattr(markets, "_yahoo_quote", lambda s: calls.append(s) or fake(s))
    markets.quotes(["AAPL"]); markets.quotes(["AAPL"])
    assert calls == ["AAPL"]


def test_slow_quote_times_out_without_blocking(monkeypatch):
    monkeypatch.setattr(markets, "DEADLINE", 0.1)
    q = markets.quotes(["SLOW"], fetch=lambda s: time.sleep(0.5) or fake(s))
    assert q["SLOW"]["price"] is None


def test_watchlist_requires_login(unauthenticated_client):
    assert unauthenticated_client.get("/api/watchlist").status_code == 401
    assert unauthenticated_client.post("/api/watchlist", json={"ticker": "AAPL"}).status_code == 401


def test_watchlist_add_list_remove(client):
    assert client.get("/api/watchlist").json() == []
    assert client.post("/api/watchlist", json={"ticker": "aapl"}).json() == {"ticker": "AAPL"}
    client.post("/api/watchlist", json={"ticker": "AAPL"})           # adding twice keeps one
    client.post("/api/watchlist", json={"ticker": "TCS.NS"})
    items = client.get("/api/watchlist").json()
    assert [i["ticker"] for i in items] == ["AAPL", "TCS.NS"] and items[0]["price"] == 110.0
    assert client.delete("/api/watchlist/AAPL").status_code == 204
    assert [i["ticker"] for i in client.get("/api/watchlist").json()] == ["TCS.NS"]


def test_watchlist_item_with_failed_quote_stays_listed(client):
    client.post("/api/watchlist", json={"ticker": "BAD"})
    item = client.get("/api/watchlist").json()[0]
    assert item["ticker"] == "BAD" and item["price"] is None


def test_watchlist_validates_and_caps(client, monkeypatch):
    assert client.post("/api/watchlist", json={"ticker": "bad ticker!"}).status_code == 422
    for i in range(25):
        assert client.post("/api/watchlist", json={"ticker": f"T{chr(65 + i)}"}).status_code == 201
    assert client.post("/api/watchlist", json={"ticker": "EXTRA"}).status_code == 409
    assert client.post("/api/watchlist", json={"ticker": "TA"}).status_code == 201     # existing one is fine


def test_watchlists_are_private(client):
    from fastapi.testclient import TestClient
    from app import main
    client.post("/api/watchlist", json={"ticker": "AAPL"})
    with TestClient(main.app) as other:
        token = other.get("/api/auth/csrf").json()["csrf_token"]
        other.post("/api/auth/signup", headers={"X-CSRF-Token": token},
                   json={"name": "B", "email": "b@example.com", "password": "another long password"})
        assert other.get("/api/watchlist").json() == []
