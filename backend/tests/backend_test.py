"""Backend pytest suite for AI Investment Assistant."""
import os
import time
import uuid
import requests
import pytest

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL", "https://threshold-alerts-pro.preview.emergentagent.com").rstrip("/")
API = f"{BASE_URL}/api"


@pytest.fixture(scope="session")
def session():
    s = requests.Session()
    s.headers.update({"Content-Type": "application/json"})
    return s


# ---------- Health ----------
def test_root(session):
    r = session.get(f"{API}/")
    assert r.status_code == 200
    d = r.json()
    assert d.get("status") == "online"
    assert "service" in d


def test_supported_pairs(session):
    r = session.get(f"{API}/supported-pairs")
    assert r.status_code == 200
    pairs = r.json().get("pairs", [])
    assert len(pairs) == 13
    for must in ["BTC/USDT", "ETH/USDT", "GOLD/USD", "POL/USDT"]:
        assert must in pairs


# ---------- Prices ----------
def test_prices_live(session):
    r = session.get(f"{API}/prices")
    assert r.status_code == 200
    d = r.json()
    assert "prices" in d and "fetched_at" in d
    # Tolerate CoinGecko 429 — but at minimum GOLD or some pair should populate
    prices = d["prices"]
    # try a refetch to populate cache if first hit was empty
    if not prices:
        time.sleep(2)
        prices = session.get(f"{API}/prices").json().get("prices", {})
    assert isinstance(prices, dict)
    # If we have prices, validate structure
    for p, info in prices.items():
        assert "price" in info and "change_24h" in info
        assert isinstance(info["price"], (int, float))


# ---------- Settings ----------
def test_settings_defaults(session):
    r = session.get(f"{API}/settings")
    assert r.status_code == 200
    d = r.json()
    assert d.get("mode") == "DAY_TRADER"
    assert d.get("threshold_pct") == 5.0
    assert d.get("recipient_email") == "semihsevinc24@gmail.com"
    # No raw key leaks
    assert "resend_api_key" not in d
    assert "resend_api_key_masked" in d


def test_settings_update(session):
    body = {"threshold_pct": 7.5, "mode": "LONG_TERM", "recipient_email": "semihsevinc24@gmail.com"}
    r = session.put(f"{API}/settings", json=body)
    assert r.status_code == 200
    d = r.json()
    assert d["threshold_pct"] == 7.5
    assert d["mode"] == "LONG_TERM"
    # restore
    session.put(f"{API}/settings", json={"threshold_pct": 5.0, "mode": "DAY_TRADER"})


# ---------- Assets CRUD ----------
@pytest.fixture
def asset_id(session):
    body = {"pair": "BTC/USDT", "amount": 0.5, "buy_price": 50000.0, "status": "ACTIVE", "note": f"TEST_{uuid.uuid4().hex[:6]}"}
    r = session.post(f"{API}/assets", json=body)
    assert r.status_code == 200
    aid = r.json()["id"]
    yield aid
    session.delete(f"{API}/assets/{aid}")


def test_create_list_asset(session, asset_id):
    r = session.get(f"{API}/assets")
    assert r.status_code == 200
    ids = [a["id"] for a in r.json()]
    assert asset_id in ids


def test_reject_unsupported_pair(session):
    r = session.post(f"{API}/assets", json={"pair": "FOO/BAR", "amount": 1, "buy_price": 1})
    assert r.status_code == 400


def test_reject_closed_without_sell(session):
    r = session.post(f"{API}/assets", json={"pair": "BTC/USDT", "amount": 1, "buy_price": 1, "status": "CLOSED"})
    assert r.status_code == 400


def test_update_asset(session, asset_id):
    body = {"pair": "BTC/USDT", "amount": 0.75, "buy_price": 51000.0, "status": "ACTIVE"}
    r = session.put(f"{API}/assets/{asset_id}", json=body)
    assert r.status_code == 200
    assert r.json()["amount"] == 0.75


def test_delete_asset(session):
    r = session.post(f"{API}/assets", json={"pair": "ETH/USDT", "amount": 1, "buy_price": 2000})
    aid = r.json()["id"]
    r2 = session.delete(f"{API}/assets/{aid}")
    assert r2.status_code == 200
    # verify gone
    r3 = session.delete(f"{API}/assets/{aid}")
    assert r3.status_code == 404


# ---------- Portfolio ----------
def test_portfolio(session, asset_id):
    r = session.get(f"{API}/portfolio")
    assert r.status_code == 200
    d = r.json()
    assert "rows" in d and "summary" in d
    s = d["summary"]
    for k in ["total_cost", "total_value", "unrealized_pl", "realized_pl", "total_pl_pct", "active_count", "closed_count"]:
        assert k in s
    # Find our row
    row = next((x for x in d["rows"] if x["id"] == asset_id), None)
    assert row is not None
    for k in ["current_price", "current_value", "pl_abs", "pl_pct", "change_24h"]:
        assert k in row


# ---------- Signals ----------
def test_signals_check(session):
    # Create asset with buy_price 30% below current BTC to deterministically trigger SELL
    prices = session.get(f"{API}/prices?pairs=BTC/USDT").json().get("prices", {})
    btc = prices.get("BTC/USDT")
    if not btc:
        pytest.skip("BTC price unavailable")
    low_buy = btc["price"] * 0.7
    r = session.post(f"{API}/assets", json={"pair": "BTC/USDT", "amount": 0.1, "buy_price": low_buy, "note": "TEST_signal"})
    aid = r.json()["id"]
    # Clear alerts to avoid 30min de-dup
    session.delete(f"{API}/alerts")
    r2 = session.post(f"{API}/signals/check")
    assert r2.status_code == 200
    d = r2.json()
    assert d["triggered"] >= 1
    a = d["alerts"][0]
    assert a["action"] == "SELL"
    assert a["rationale"]  # AI text present
    # email_sent should be False since RESEND_API_KEY empty
    assert a["email_sent"] is False
    # cleanup
    session.delete(f"{API}/assets/{aid}")


def test_alerts_list_clear(session):
    r = session.get(f"{API}/alerts")
    assert r.status_code == 200
    assert isinstance(r.json(), list)
    r2 = session.delete(f"{API}/alerts")
    assert r2.status_code == 200
    assert session.get(f"{API}/alerts").json() == []


# ---------- AI Analyze ----------
def test_ai_analyze(session):
    r = session.post(f"{API}/ai/analyze", json={"pair": "BTC/USDT", "mode": "DAY_TRADER"}, timeout=60)
    assert r.status_code == 200
    d = r.json()
    assert "analysis" in d and len(d["analysis"]) > 0


def test_ai_analyze_missing_pair(session):
    r = session.post(f"{API}/ai/analyze", json={})
    assert r.status_code == 400
