def test_routes_returns_list(client):
    response = client.get("/routes")
    assert response.status_code == 200
    data = response.json()
    assert isinstance(data, list)


def test_routes_contains_expected_endpoints(client):
    response = client.get("/routes")
    data = response.json()
    paths = [route["path"] for route in data]
    assert "/" in paths
    assert "/health" in paths
    assert "/routes" in paths
