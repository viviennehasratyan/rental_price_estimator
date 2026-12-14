def test_meta_endpoint_returns_200(api_client, base_url):
    response = api_client.get(f"{base_url}/api/meta")

    assert response.status_code == 200


def test_meta_endpoint_returns_json_object(api_client, base_url):
    response = api_client.get(f"{base_url}/api/meta")

    assert isinstance(response.json(), dict)