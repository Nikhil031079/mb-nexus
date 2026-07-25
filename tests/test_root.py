def test_root_returns_200(client):
    response = client.get("/")
    assert response.status_code == 200


def test_root_returns_service_info(client):
    response = client.get("/")
    data = response.json()
    assert "service" in data
    assert "version" in data
    assert data["service"] == "mb-nexus"
