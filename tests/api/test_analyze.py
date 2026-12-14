
import pytest


VALID_PAYLOAD = {
    "district": "Arabkir",
    "area_sqm": 65,
    "rooms": 2,
    "asking_price": 300000,
    "currency": "AMD",
}


def analyze(api_client, base_url, payload):
    return api_client.post(
        f"{base_url}/api/listings/analyze",
        json=payload,
        timeout=10,
    )


def test_analyze_returns_valid_assessment(api_client, base_url):
    response = analyze(api_client, base_url, VALID_PAYLOAD)

    assert response.status_code == 200

    data = response.json()
    assert data["assessment"] in {
        "typical",
        "unusually_high",
        "unusually_low",
    }
    assert data["group_size"] >= 10


def test_analyze_returns_expected_fields(api_client, base_url):
    response = analyze(api_client, base_url, VALID_PAYLOAD)

    assert response.status_code == 200
    data = response.json()

    expected_fields = {
        "assessment",
        "group_size",
        "asking_rent_amd",
        "market_rent_amd",
        "median_rent_per_sqm_amd",
        "deviation_pct",
        "typical_low_per_sqm_amd",
        "typical_high_per_sqm_amd",
        "method",
    }

    assert expected_fields.issubset(data.keys())


def test_analyze_returns_valid_market_calculations(api_client, base_url):
    response = analyze(api_client, base_url, VALID_PAYLOAD)

    assert response.status_code == 200
    data = response.json()

    assert data["asking_rent_amd"] > 0
    assert data["market_rent_amd"] > 0
    assert data["median_rent_per_sqm_amd"] > 0
    assert data["typical_low_per_sqm_amd"] > 0
    assert (
        data["typical_high_per_sqm_amd"]
        > data["typical_low_per_sqm_amd"]
    )
    assert isinstance(data["deviation_pct"], (int, float))


def test_analyze_returns_method_description(api_client, base_url):
    response = analyze(api_client, base_url, VALID_PAYLOAD)

    assert response.status_code == 200
    assert "IQR" in response.json()["method"]


def test_analyze_supports_usd_currency(api_client, base_url):
    amd_payload = VALID_PAYLOAD.copy()

    usd_payload = VALID_PAYLOAD.copy()
    usd_payload["asking_price"] = 1000
    usd_payload["currency"] = "USD"

    amd_response = analyze(api_client, base_url, amd_payload)
    usd_response = analyze(api_client, base_url, usd_payload)

    assert amd_response.status_code == 200
    assert usd_response.status_code == 200

    amd_data = amd_response.json()
    usd_data = usd_response.json()

    assert usd_data["asking_rent_amd"] > 1000
    assert usd_data["asking_rent_amd"] != 1000
    assert usd_data["assessment"] in {
        "typical",
        "unusually_high",
        "unusually_low",
    }


def test_analyze_handles_insufficient_data(api_client, base_url):
    payload = VALID_PAYLOAD.copy()
    payload["district"] = "NotARealDistrict"

    response = analyze(api_client, base_url, payload)

    assert response.status_code == 200

    data = response.json()
    assert data["assessment"] == "insufficient_data"
    assert data["group_size"] == 0
    assert "message" in data


@pytest.mark.parametrize(
    "missing_field",
    ["district", "area_sqm", "rooms", "asking_price"],
)
def test_analyze_rejects_missing_required_fields(
    api_client, base_url, missing_field
):
    payload = VALID_PAYLOAD.copy()
    del payload[missing_field]

    response = analyze(api_client, base_url, payload)

    assert response.status_code == 422


@pytest.mark.parametrize("area", [0, -10, 2001])
def test_analyze_rejects_invalid_area(api_client, base_url, area):
    payload = VALID_PAYLOAD.copy()
    payload["area_sqm"] = area

    response = analyze(api_client, base_url, payload)

    assert response.status_code == 422


@pytest.mark.parametrize("rooms", [0, 21])
def test_analyze_rejects_invalid_room_count(api_client, base_url, rooms):
    payload = VALID_PAYLOAD.copy()
    payload["rooms"] = rooms

    response = analyze(api_client, base_url, payload)

    assert response.status_code == 422


@pytest.mark.parametrize("price", [0, -100])
def test_analyze_rejects_invalid_asking_price(api_client, base_url, price):
    payload = VALID_PAYLOAD.copy()
    payload["asking_price"] = price

    response = analyze(api_client, base_url, payload)

    assert response.status_code == 422


def test_analyze_rejects_unsupported_currency(api_client, base_url):
    payload = VALID_PAYLOAD.copy()
    payload["currency"] = "EUR"

    response = analyze(api_client, base_url, payload)

    assert response.status_code == 422
