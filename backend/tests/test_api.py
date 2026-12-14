"""API tests that need no database.

The market snapshot is replaced with a small hand-made frame, so the endpoints
are exercised exactly as they run in production but without PostgreSQL. The
fixture rows are test data and are never shown in the app.
"""

import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT / "ml-engine"))

from app import market as market_module  # noqa: E402
from app.currency import CurrencyService, currency  # noqa: E402
from app.main import app  # noqa: E402
from rentscope_ml import limits  # noqa: E402
from rentscope_ml.data import prepare_market_frame  # noqa: E402

RATE = 400.0
DISTRICTS = ["Kentron", "Arabkir", "Shengavit"]


def build_frame(n_per_district=60, usd_rows=False):
    rng = np.random.default_rng(7)
    rows = []
    for district in DISTRICTS:
        area = rng.integers(40, 110, n_per_district).astype(float)
        rows.append(pd.DataFrame({
            "listing_id": range(len(rows) * n_per_district + 1, len(rows) * n_per_district + n_per_district + 1),
            "source": "List.am", "transaction_type": "rent", "rental_period": "monthly",
            "property_type": "APARTMENT", "district": district, "rooms": 2.0, "area_sqm": area,
            "floor": 3.0, "total_floors": 9.0, "price_amd": area * 5000.0,
            "currency_original": "USD" if usd_rows else "AMD",
            "price_original": area * 5000.0 / (RATE if usd_rows else 1),
            "exchange_rate": RATE if usd_rows else 1.0,
            "exchange_rate_date": pd.Timestamp("2026-12-04"),
            "listing_url": "https://example.test/x", "published_at": None, "first_seen_at": None,
        }))
    return prepare_market_frame(pd.concat(rows, ignore_index=True))


@pytest.fixture(autouse=True)
def offline_rates(monkeypatch):
    isolated = CurrencyService(cache_file="")
    isolated.scheduled = True
    monkeypatch.setattr(currency, "__dict__", isolated.__dict__)


@pytest.fixture
def client(monkeypatch):
    frame = build_frame()
    currency.set_dataset_fallback(RATE, "2026-12-04")
    snap = market_module.Snapshot(frame, time.time(), RATE, len(frame))
    monkeypatch.setattr(market_module.market, "_snap", snap)
    return TestClient(app)


def rate_of(payload):
    return payload["exchange_rate"]["amd_per_usd"]


# ---------------------------------------------------------------- the rate
def test_meta_publishes_the_rate_and_the_limits(client):
    body = client.get("/api/meta").json()
    assert rate_of(body) == RATE
    assert body["usd_rate_amd"] == RATE
    assert body["limits"] == limits.payload()


def test_every_money_endpoint_reports_the_same_rate(client):
    paths = ["/api/meta", "/api/market/overview", "/api/market/districts",
             "/api/market/districts/Kentron", "/api/market/distribution"]
    rates = {p: rate_of(client.get(p).json()) for p in paths}
    assert set(rates.values()) == {RATE}, rates


def test_a_dataset_without_usd_listings_can_still_convert(monkeypatch):
    """The old behaviour returned no rate at all here, so USD went dead."""
    frame = build_frame(usd_rows=False)
    monkeypatch.setattr(market_module.market, "_snap", None)
    monkeypatch.setattr(market_module, "load_from_database", lambda: frame)
    monkeypatch.setattr(market_module, "prepare_market_frame", lambda df: df)
    body = TestClient(app).get("/api/meta").json()
    assert body["usd_rate_amd"] > 0
    assert "reference rate" in body["exchange_rate"]["source"]


def test_the_rate_in_the_data_is_preferred(monkeypatch):
    frame = build_frame(usd_rows=True)
    monkeypatch.setattr(market_module.market, "_snap", None)
    monkeypatch.setattr(market_module, "load_from_database", lambda: frame)
    monkeypatch.setattr(market_module, "prepare_market_frame", lambda df: df)
    body = TestClient(app).get("/api/meta").json()
    assert body["usd_rate_amd"] == pytest.approx(RATE)
    assert "USD-priced listings" in body["exchange_rate"]["source"]


# ---------------------------------------------------------------- estimate
def estimate_body(**over):
    return {"district": "Kentron", "area_sqm": 70, "rooms": 2, "floor": 3, "total_floors": 9, **over}


@pytest.mark.skipif(not (ROOT / "ml-engine/models/model_card.json").exists(), reason="model not trained")
def test_the_same_price_in_either_currency_gives_the_same_comparison(client):
    amd = client.post("/api/estimate", json=estimate_body(advertised_price=400_000, currency="AMD")).json()
    usd = client.post("/api/estimate", json=estimate_body(advertised_price=400_000 / RATE, currency="USD")).json()
    assert amd["comparison"]["advertised_amd"] == pytest.approx(usd["comparison"]["advertised_amd"])
    assert amd["comparison"]["assessment"] == usd["comparison"]["assessment"]
    assert amd["estimate"]["estimate_amd"] == pytest.approx(usd["estimate"]["estimate_amd"])


@pytest.mark.skipif(not (ROOT / "ml-engine/models/model_card.json").exists(), reason="model not trained")
def test_the_estimate_stays_inside_the_plausible_band(client):
    body = client.post("/api/estimate", json=estimate_body()).json()
    e = body["estimate"]
    assert limits.RENT_MIN_AMD <= e["low_amd"] <= e["estimate_amd"] <= e["high_amd"] <= limits.RENT_MAX_AMD
    assert body["limits"] == limits.payload()


@pytest.mark.parametrize("price,currency", [
    (900, "AMD"),                      # a rent typed without its thousands
    (4_500_000_000, "AMD"),            # a rent inflated a thousandfold
    (2, "USD"),                        # 800 AMD
    (50_000, "USD"),                   # 20,000,000 AMD
])
def test_an_impossible_advertised_price_is_refused(client, price, currency):
    r = client.post("/api/estimate", json=estimate_body(advertised_price=price, currency=currency))
    assert r.status_code == 422
    assert "plausible monthly rent" in r.json()["detail"]


@pytest.mark.skipif(not (ROOT / "ml-engine/models/model_card.json").exists(), reason="model not trained")
def test_an_unusual_advertised_price_is_accepted_with_a_note(client):
    body = client.post("/api/estimate", json=estimate_body(advertised_price=2_000_000)).json()
    assert body["comparison"]["advertised_amd"] == 2_000_000
    assert any("outside the usual range" in w for w in body["warnings"])


# ---------------------------------------------------------------- analyze
def analyze_body(**over):
    return {"district": "Kentron", "area_sqm": 70, "rooms": 2, "asking_price": 400_000,
            "currency": "AMD", **over}


def test_analyze_converts_usd_before_comparing(client):
    amd = client.post("/api/listings/analyze", json=analyze_body()).json()
    usd = client.post("/api/listings/analyze", json=analyze_body(asking_price=400_000 / RATE,
                                                                currency="USD")).json()
    assert amd["asking_rent_amd"] == pytest.approx(usd["asking_rent_amd"])
    assert amd["assessment"] == usd["assessment"]
    assert amd["deviation_pct"] == pytest.approx(usd["deviation_pct"])
    assert rate_of(amd) == RATE


@pytest.mark.parametrize("price,currency", [(900, "AMD"), (50_000, "USD")])
def test_analyze_refuses_an_impossible_asking_price(client, price, currency):
    r = client.post("/api/listings/analyze", json=analyze_body(asking_price=price, currency=currency))
    assert r.status_code == 422


# ---------------------------------------------------------------- unchanged
def test_market_and_risk_endpoints_still_answer(client):
    assert client.get("/api/health").json()["database"] is True
    assert client.get("/api/market/overview").json()["listings"] == 180
    assert len(client.get("/api/market/districts").json()["districts"]) == len(DISTRICTS)
    assert client.get("/api/listings/anomalies").json()["total_listings"] == 180
    assert client.get("/api/listings/comparable?district=Kentron&area_sqm=70").json()["considered"] > 0
    assert client.get("/api/market/trends").json()["available"] is False
    assert client.get("/api/market/districts/Nowhere").status_code == 404
