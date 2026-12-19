"""End-to-end checks against a running RentScope API.

Run with the API up (see tests/README.md):

    MARKET_DATA_SOURCE=csv PYTHONPATH=backend:ml-engine \
      python -m uvicorn app.main:app --app-dir backend --port 8080
    python -m pytest tests/api -q
"""

import pytest

RATE_KEYS = {"amd_per_usd", "source", "status", "effective_date", "fetched_at",
             "age_seconds", "is_fresh", "detail"}


@pytest.fixture(scope="module")
def meta(api_client, base_url):
    response = api_client.get(f"{base_url}/api/meta", timeout=60)
    response.raise_for_status()
    return response.json()


def estimate(api_client, base_url, **overrides):
    body = {"district": "Kentron", "area_sqm": 60, "rooms": 2, "floor": 3, "total_floors": 9}
    body.update(overrides)
    return api_client.post(f"{base_url}/api/estimate", json=body, timeout=60)


# ------------------------------------------------------------ exchange rate
def test_exchange_rate_endpoint_describes_its_source(api_client, base_url):
    response = api_client.get(f"{base_url}/api/exchange-rate", timeout=60)
    assert response.status_code == 200
    rate = response.json()
    assert RATE_KEYS <= set(rate)
    assert rate["status"] in {"live", "cached", "dataset"}
    assert 100 < rate["amd_per_usd"] < 1000


def test_every_money_response_carries_the_same_rate(api_client, base_url, meta):
    """Frontend and backend must never convert with different rates."""
    overview = api_client.get(f"{base_url}/api/market/overview", timeout=60).json()
    estimated = estimate(api_client, base_url, building_type="New Build").json()
    rates = {meta["exchange_rate"]["amd_per_usd"],
             overview["exchange_rate"]["amd_per_usd"],
             estimated["exchange_rate"]["amd_per_usd"]}
    assert len(rates) == 1, f"responses disagree on the rate: {rates}"


def test_meta_publishes_the_limits_the_ui_validates_against(meta):
    assert meta["limits"]["rent_min_amd"] == 30_000
    assert meta["limits"]["rent_max_amd"] == 5_000_000


def test_usd_amount_is_converted_not_reinterpreted(api_client, base_url, meta):
    """$500 must become its AMD equivalent, never 500 AMD."""
    rate = meta["exchange_rate"]["amd_per_usd"]
    body = estimate(api_client, base_url, advertised_price=500, currency="USD").json()
    assert body["comparison"]["advertised_amd"] == pytest.approx(500 * rate, rel=1e-6)


def test_the_same_rent_passes_in_either_currency(api_client, base_url, meta):
    rate = meta["exchange_rate"]["amd_per_usd"]
    in_amd = estimate(api_client, base_url, advertised_price=400_000, currency="AMD").json()
    in_usd = estimate(api_client, base_url, advertised_price=400_000 / rate, currency="USD").json()
    assert in_amd["comparison"]["assessment"] == in_usd["comparison"]["assessment"]
    assert in_usd["comparison"]["advertised_amd"] == pytest.approx(400_000, rel=1e-6)


@pytest.mark.parametrize("price", [100, 29_999, 5_000_001])
def test_implausible_rents_are_refused(api_client, base_url, price):
    response = estimate(api_client, base_url, advertised_price=price, currency="AMD")
    assert response.status_code == 422


def test_dynamic_usd_limits_match_the_amd_band(api_client, base_url, meta):
    """The USD equivalent of the floor is accepted; a tenth of it is not."""
    rate = meta["exchange_rate"]["amd_per_usd"]
    floor_usd = meta["limits"]["rent_min_amd"] / rate
    assert estimate(api_client, base_url, advertised_price=floor_usd * 1.01, currency="USD").status_code == 200
    assert estimate(api_client, base_url, advertised_price=floor_usd * 0.1, currency="USD").status_code == 422


# ------------------------------------------------------------ building type
def test_meta_offers_only_categories_the_model_saw(meta):
    assert meta["model_uses_building_features"] is True
    assert meta["building_types"], "the dropdown has no options to show"
    seen = meta["model"]["building_feature_coverage"]["building_type"]["categories"]
    for option in meta["building_types"]:
        assert option["value"] in seen
        assert option["training_rows"] == seen[option["value"]]
        assert isinstance(option["well_evidenced"], bool)


def test_building_type_reaches_the_model(api_client, base_url, meta):
    """Accepting the field is not enough; it has to change the number."""
    values = [None] + [o["value"] for o in meta["building_types"]]
    estimates = {}
    for value in values:
        response = estimate(api_client, base_url, building_type=value)
        assert response.status_code == 200
        estimates[value] = response.json()["estimate"]["estimate_amd"]
    assert len(set(round(v, 2) for v in estimates.values())) > 1, estimates


def test_building_type_is_echoed_in_the_result(api_client, base_url):
    body = estimate(api_client, base_url, building_type="New Build").json()
    assert body["input"]["building_type"] == "New Build"
    assert body["estimate"]["building_type"] == "New Build"


def test_a_listing_with_no_building_type_still_gets_an_estimate(api_client, base_url):
    """Backward compatibility: the old payload shape must keep working."""
    response = api_client.post(
        f"{base_url}/api/estimate",
        json={"district": "Kentron", "area_sqm": 60, "rooms": 2},
        timeout=60,
    )
    assert response.status_code == 200
    assert response.json()["estimate"]["estimate_amd"] > 0


def test_an_unseen_category_is_accepted_and_flagged(api_client, base_url):
    response = estimate(api_client, base_url, building_type="Spaceship Building")
    assert response.status_code == 200
    body = response.json()
    assert body["estimate"] is not None
    assert any("spaceship" in w.lower() for w in body["warnings"])


def test_comparable_listings_carry_building_characteristics(api_client, base_url):
    response = api_client.get(
        f"{base_url}/api/listings/comparable",
        params={"district": "Kentron", "area_sqm": 60, "rooms": 2, "limit": 20},
        timeout=60,
    )
    assert response.status_code == 200
    records = response.json()["records"]
    assert records
    for record in records:
        assert {"building_type", "construction_type", "is_new_build", "renovation_condition"} <= set(record)
    assert any(r["building_type"] for r in records), "no comparable carries a building type"


# -------------------------------------------------------------- model/health
def test_health_reports_the_building_aware_model_and_the_rate(api_client, base_url):
    body = api_client.get(f"{base_url}/api/health", timeout=60).json()
    assert body["model_loaded"] is True
    assert body["model_uses_building_features"] is True
    assert body["exchange_rate_status"] in {"live", "cached", "dataset"}


def test_model_card_reports_the_baseline_comparison(api_client, base_url):
    card = api_client.get(f"{base_url}/api/model", timeout=60).json()
    comparison = card["validation"]["comparison"]
    assert comparison["baseline"]["test"]["mae_amd"] > 0
    assert comparison["enhanced"]["test"]["mae_amd"] > 0
    assert set(comparison["enhanced"]["features"]) > set(comparison["baseline"]["features"])


def test_predictions_stay_in_amd(api_client, base_url):
    card = api_client.get(f"{base_url}/api/model", timeout=60).json()
    assert "AMD" in card["target"]


def test_converted_rent_boundaries(api_client, base_url, meta):
    import math

    rate = meta["exchange_rate"]["amd_per_usd"]
    for unit, factor in [("USD", rate), ("AMD", 1)]:
        lower = math.ceil(30_000 * 100 / factor) / 100
        upper = math.floor(5_000_000 * 100 / factor) / 100
        for price, expected in [(lower, 200), (upper, 200), (lower - 0.01, 422), (upper + 0.01, 422)]:
            response = api_client.post(
                f"{base_url}/api/estimate",
                json={"district": "Arabkir", "rooms": 2, "area_sqm": 65,
                      "currency": unit, "advertised_price": price},
                timeout=10,
            )
            assert response.status_code == expected, response.text
