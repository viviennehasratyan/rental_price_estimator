
import pytest


VALID_PAYLOAD = {
    "district": "Ajapnyak",
    "area_sqm": 65,
    "rooms": 2,
    "floor": 3,
    "total_floors": 9,
}


def test_estimator_returns_valid_estimate(api_client, base_url):
    response = api_client.post(
        f"{base_url}/api/estimate",
        json={
            **VALID_PAYLOAD,
            "advertised_price": 350000,
            "currency": "AMD",
        },
    )

    assert response.status_code == 200
    data = response.json()

    assert isinstance(data["model_version"], str)
    assert isinstance(data["predicted_at"], str)

    estimate = data["estimate"]
    assert estimate["estimate_amd"] > 0
    assert estimate["low_amd"] > 0
    assert estimate["high_amd"] > estimate["low_amd"]
    assert 0 < estimate["interval_level"] <= 1
    assert estimate["rent_per_sqm_amd"] > 0

    assert data["refusal"] is None
    assert isinstance(data["warnings"], list)


def test_estimator_returns_comparable_listings(api_client, base_url):
    response = api_client.post(
        f"{base_url}/api/estimate",
        json=VALID_PAYLOAD,
    )

    assert response.status_code == 200
    data = response.json()

    assert data["comparables_considered"] > 0
    assert isinstance(data["comparables"], list)
    assert len(data["comparables"]) > 0

    for comparable in data["comparables"]:
        assert comparable["rent_amd"] > 0
        assert comparable["area_sqm"] > 0
        assert isinstance(comparable["district"], str)
        assert isinstance(comparable["source"], str)


def test_estimator_returns_district_statistics(api_client, base_url):
    response = api_client.post(
        f"{base_url}/api/estimate",
        json=VALID_PAYLOAD,
    )

    assert response.status_code == 200
    stats = response.json()["district_stats"]

    assert stats["listings"] > 0
    assert stats["median_rent_amd"] > 0
    assert stats["mean_rent_amd"] > 0
    assert stats["median_rent_per_sqm_amd"] > 0


def test_estimator_accepts_usd_currency(api_client, base_url):
    response = api_client.post(
        f"{base_url}/api/estimate",
        json={
            **VALID_PAYLOAD,
            "currency": "USD",
        },
    )

    assert response.status_code == 200
    data = response.json()

    assert data["input"]["currency"] == "USD"
    assert data["estimate"]["estimate_amd"] > 0
    assert data["usd_rate_amd"] > 0
    assert data["comparison"] is None


def test_estimator_accepts_optional_fields_omitted(api_client, base_url):
    response = api_client.post(
        f"{base_url}/api/estimate",
        json={
            "district": "Ajapnyak",
            "area_sqm": 65,
        },
    )

    assert response.status_code == 200
    data = response.json()

    assert data["estimate"]["estimate_amd"] > 0
    assert data["input"]["district"] == "Ajapnyak"
    assert data["input"]["area_sqm"] == 65


@pytest.mark.parametrize("area", [0, -10, 2001])
def test_estimator_rejects_invalid_area(api_client, base_url, area):
    response = api_client.post(
        f"{base_url}/api/estimate",
        json={
            "district": "Ajapnyak",
            "area_sqm": area,
        },
    )

    assert response.status_code == 422


def test_estimator_rejects_invalid_currency(api_client, base_url):
    response = api_client.post(
        f"{base_url}/api/estimate",
        json={
            **VALID_PAYLOAD,
            "currency": "EUR",
        },
    )

    assert response.status_code == 422


def test_estimator_rejects_missing_required_fields(api_client, base_url):
    response = api_client.post(
        f"{base_url}/api/estimate",
        json={
            "district": "Ajapnyak",
        },
    )

    assert response.status_code == 422
