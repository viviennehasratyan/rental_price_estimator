
def test_market_overview_returns_valid_metrics(api_client, base_url):
    response = api_client.get(f"{base_url}/api/market/overview")

    assert response.status_code == 200
    data = response.json()

    assert data["listings"] > 0
    assert data["median_rent_amd"] > 0
    assert data["mean_rent_amd"] > 0
    assert data["median_rent_per_sqm_amd"] > 0
    assert data["districts_covered"] > 0
    assert isinstance(data["sources"], dict)


def test_market_districts_returns_district_list(api_client, base_url):
    response = api_client.get(f"{base_url}/api/market/districts")

    assert response.status_code == 200
    data = response.json()

    assert data["total_listings"] > 0
    assert isinstance(data["districts"], list)
    assert len(data["districts"]) > 0

    for district in data["districts"]:
        assert isinstance(district["district"], str)
        assert district["listings"] > 0
        assert district["median_rent_amd"] > 0
        assert isinstance(district["sufficient"], bool)


def test_market_distribution_returns_histograms(api_client, base_url):
    response = api_client.get(f"{base_url}/api/market/distribution")

    assert response.status_code == 200
    data = response.json()

    assert data["listings"] > 0
    assert isinstance(data["rent_histogram"], list)
    assert len(data["rent_histogram"]) > 0
    assert isinstance(data["rent_per_sqm_histogram"], list)
    assert len(data["rent_per_sqm_histogram"]) > 0

    for bucket in data["rent_histogram"]:
        assert bucket["from"] < bucket["to"]
        assert bucket["count"] >= 0


def test_market_distribution_room_breakdown(api_client, base_url):
    response = api_client.get(f"{base_url}/api/market/distribution")

    data = response.json()

    assert isinstance(data["rooms"], list)
    assert len(data["rooms"]) > 0

    for room in data["rooms"]:
        assert room["listings"] > 0
        assert room["median_rent_amd"] > 0


def test_market_trends_returns_valid_availability_status(api_client, base_url):
    response = api_client.get(f"{base_url}/api/market/trends")

    assert response.status_code == 200
    data = response.json()

    assert isinstance(data["available"], bool)

    if data["available"] is False:
        assert isinstance(data["reason"], str)
        assert len(data["reason"]) > 0



def test_district_detail_returns_valid_metrics(api_client, base_url):
    districts_response = api_client.get(
        f"{base_url}/api/market/districts"
    )
    assert districts_response.status_code == 200

    district_name = districts_response.json()["districts"][0]["district"]

    response = api_client.get(
        f"{base_url}/api/market/districts/{district_name}"
    )

    assert response.status_code == 200
    data = response.json()

    assert data["district"] == district_name
    assert data["listings"] > 0
    assert data["median_rent_amd"] > 0
    assert data["median_area_sqm"] > 0
    assert isinstance(data["rent_histogram"], list)
    assert isinstance(data["rooms"], list)


def test_unknown_district_returns_not_found(api_client, base_url):
    response = api_client.get(
        f"{base_url}/api/market/districts/UnknownDistrict123"
    )

    assert response.status_code == 404


def test_district_filter_by_rooms(api_client, base_url):
    response = api_client.get(
        f"{base_url}/api/market/districts",
        params={"rooms": "2"}
    )

    assert response.status_code == 200
    data = response.json()

    assert data["filters"]["rooms"] == "2"
    assert data["total_listings"] > 0


def test_district_filter_by_area(api_client, base_url):
    response = api_client.get(
        f"{base_url}/api/market/districts",
        params={"min_area": 50, "max_area": 100}
    )

    assert response.status_code == 200
    data = response.json()

    assert data["filters"]["min_area"] == 50
    assert data["filters"]["max_area"] == 100
    assert data["total_listings"] > 0


def test_district_filter_rejects_invalid_room_count(api_client, base_url):
    response = api_client.get(
        f"{base_url}/api/market/districts",
        params={"rooms": "10"}
    )

    assert response.status_code == 422


def test_district_filter_rejects_negative_area(api_client, base_url):
    response = api_client.get(
        f"{base_url}/api/market/districts",
        params={"min_area": -10}
    )

    assert response.status_code == 422
