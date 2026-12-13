
import pytest


def test_anomalies_returns_valid_overview(api_client, base_url):
    response = api_client.get(f"{base_url}/api/listings/anomalies")

    assert response.status_code == 200
    data = response.json()

    assert data["total_listings"] > 0
    assert data["total_matching"] >= 0
    assert isinstance(data["counts"], dict)
    assert isinstance(data["records"], list)

    assert sum(data["counts"].values()) >= 0
    assert len(data["records"]) <= 50
    assert data["total_matching"] >= len(data["records"])


def test_anomalies_records_have_valid_fields(api_client, base_url):
    response = api_client.get(
        f"{base_url}/api/listings/anomalies",
        params={"limit": 5},
    )

    assert response.status_code == 200
    records = response.json()["records"]

    assert len(records) > 0

    for record in records:
        assert isinstance(record["listing_id"], int)
        assert isinstance(record["district"], str)
        assert record["area_sqm"] > 0
        assert record["asking_rent_amd"] > 0
        assert record["market_rent_amd"] > 0
        assert isinstance(record["deviation_pct"], (int, float))
        assert isinstance(record["category"], str)
        assert isinstance(record["reason"], str)
        assert isinstance(record["method"], str)
        assert isinstance(record["review_status"], str)


def test_anomalies_category_filter(api_client, base_url):
    response = api_client.get(
        f"{base_url}/api/listings/anomalies",
        params={"category": "unusually_high_price"},
    )

    assert response.status_code == 200
    data = response.json()

    assert data["total_matching"] > 0
    assert len(data["records"]) > 0

    for record in data["records"]:
        assert record["category"] == "unusually_high_price"


def test_anomalies_district_filter(api_client, base_url):
    response = api_client.get(
        f"{base_url}/api/listings/anomalies",
        params={"district": "Arabkir"},
    )

    assert response.status_code == 200
    data = response.json()

    assert data["total_matching"] > 0
    assert len(data["records"]) > 0

    for record in data["records"]:
        assert record["district"] == "Arabkir"


def test_anomalies_limit_filter(api_client, base_url):
    response = api_client.get(
        f"{base_url}/api/listings/anomalies",
        params={"limit": 3},
    )

    assert response.status_code == 200
    data = response.json()

    assert len(data["records"]) == 3
    assert data["total_matching"] >= 3


def test_anomalies_combined_filters(api_client, base_url):
    response = api_client.get(
        f"{base_url}/api/listings/anomalies",
        params={
            "category": "unusually_high_price",
            "district": "Arabkir",
            "limit": 5,
        },
    )

    assert response.status_code == 200
    data = response.json()

    assert data["total_matching"] >= len(data["records"])  
    assert len(data["records"]) == 5

    for record in data["records"]:
        assert record["category"] == "unusually_high_price"
        assert record["district"] == "Arabkir"


def test_anomalies_unknown_category_returns_empty_results(
    api_client, base_url
):
    response = api_client.get(
        f"{base_url}/api/listings/anomalies",
        params={"category": "not_a_real_category"},
    )

    assert response.status_code == 200
    data = response.json()

    assert data["total_matching"] == 0
    assert data["records"] == []


@pytest.mark.parametrize("limit", [0, 501])
def test_anomalies_rejects_invalid_limit(api_client, base_url, limit):
    response = api_client.get(
        f"{base_url}/api/listings/anomalies",
        params={"limit": limit},
    )

    assert response.status_code == 422
