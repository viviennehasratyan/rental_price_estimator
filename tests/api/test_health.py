def test_health_endpoint_returns_200(api_client, base_url):
    response = api_client.get(f"{base_url}/api/health")

    assert response.status_code == 200


def test_health_endpoint_reports_database_and_model(api_client, base_url):
    response = api_client.get(f"{base_url}/api/health")
    data = response.json()

    assert data["status"] == "ok"
    assert data["database"] is True
    assert data["model_loaded"] is True
    assert data["market_rows"] > 0