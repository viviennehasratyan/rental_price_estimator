
import pytest


BASE_PARAMS = {
    "district": "Ajapnyak",
    "area_sqm": 65,
}


def test_comparable_listings_returns_valid_records(api_client, base_url):
    response = api_client.get(
        f"{base_url}/api/listings/comparable",
        params=BASE_PARAMS,
    )

    assert response.status_code == 200
    data = response.json()

    assert isinstance(data["records"], list)
    assert 0 < len(data["records"]) <= 5
    assert data["considered"] >= len(data["records"])

    for record in data["records"]:
        assert isinstance(record["district"], str)
        assert record["area_sqm"] > 0
        assert record["rent_amd"] > 0
        assert record["rent_per_sqm_amd"] > 0
        assert isinstance(record["source"], str)


def test_comparable_listings_respects_requested_limit(api_client, base_url):
    response = api_client.get(
        f"{base_url}/api/listings/comparable",
        params={**BASE_PARAMS, "limit": 3},
    )

    assert response.status_code == 200
    data = response.json()

    assert len(data["records"]) <= 3
    assert data["considered"] >= len(data["records"])


def test_comparable_listings_accepts_optional_filters(api_client, base_url):
    response = api_client.get(
        f"{base_url}/api/listings/comparable",
        params={
            **BASE_PARAMS,
            "rooms": 2,
            "floor": 3,
            "total_floors": 9,
            "limit": 10,
        },
    )

    assert response.status_code == 200
    data = response.json()

    assert isinstance(data["records"], list)
    assert data["considered"] >= len(data["records"])


@pytest.mark.parametrize(
    "params",
    [
        {"area_sqm": 65},
        {"district": "Ajapnyak"},
    ],
)
def test_comparable_listings_rejects_missing_required_parameters(
    api_client, base_url, params
):
    response = api_client.get(
        f"{base_url}/api/listings/comparable",
        params=params,
    )

    assert response.status_code == 422


@pytest.mark.parametrize("limit", [0, 21])
def test_comparable_listings_rejects_invalid_limit(
    api_client, base_url, limit
):
    response = api_client.get(
        f"{base_url}/api/listings/comparable",
        params={**BASE_PARAMS, "limit": limit},
    )

    assert response.status_code == 422


def test_comparable_listings_rejects_zero_area(api_client, base_url):
    response = api_client.get(
        f"{base_url}/api/listings/comparable",
        params={**BASE_PARAMS, "area_sqm": 0},
    )

    assert response.status_code == 422
