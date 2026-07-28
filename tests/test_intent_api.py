"""Tests for Intent API endpoints."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.core.intent import api as intent_api
from app.core.intent.engine import IntentEngine
from app.core.intent.repository import IntentRepository
from app.main import app


@pytest.fixture(autouse=True)
def _reset_engine() -> None:
    intent_api.set_engine(IntentEngine(repository=IntentRepository()))
    yield
    intent_api.set_engine(IntentEngine(repository=IntentRepository()))


@pytest.fixture
def client() -> TestClient:
    return TestClient(app)


class TestIntentAPI:
    def test_create_intent(self, client: TestClient) -> None:
        resp = client.post(
            "/api/v1/intents",
            json={
                "intent_type": "order.create",
                "description": "Create a new order",
                "source": "ai",
                "created_by": "user1",
            },
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["success"] is True
        assert data["data"]["intent_type"] == "order.create"
        assert data["data"]["source"] == "ai"
        assert data["data"]["status"] == "draft"

    def test_create_intent_minimal(self, client: TestClient) -> None:
        resp = client.post(
            "/api/v1/intents",
            json={"intent_type": "stock.adjust"},
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["success"] is True
        assert data["data"]["intent_type"] == "stock.adjust"
        assert data["data"]["source"] == "user"

    def test_create_intent_empty_type(self, client: TestClient) -> None:
        resp = client.post(
            "/api/v1/intents",
            json={"intent_type": ""},
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["success"] is False

    def test_create_intent_with_payload(self, client: TestClient) -> None:
        resp = client.post(
            "/api/v1/intents",
            json={
                "intent_type": "order.create",
                "action_payload": {"product_id": "p1", "quantity": "10"},
                "metadata": {"source": "recommendation"},
                "priority": "high",
            },
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["success"] is True
        assert data["data"]["action_payload"]["product_id"] == "p1"
        assert data["data"]["priority"] == "high"

    def test_get_intent(self, client: TestClient) -> None:
        create = client.post(
            "/api/v1/intents",
            json={"intent_type": "order.create", "description": "Test"},
        )
        intent_id = create.json()["data"]["intent_id"]
        resp = client.get(f"/api/v1/intents/{intent_id}")
        assert resp.status_code == 200
        data = resp.json()
        assert data["success"] is True
        assert data["data"]["intent_id"] == intent_id
        assert data["data"]["intent_type"] == "order.create"

    def test_get_intent_not_found(self, client: TestClient) -> None:
        resp = client.get("/api/v1/intents/nonexistent")
        assert resp.status_code == 200
        data = resp.json()
        assert data["success"] is False

    def test_list_intents(self, client: TestClient) -> None:
        client.post("/api/v1/intents", json={"intent_type": "order.create"})
        client.post("/api/v1/intents", json={"intent_type": "stock.adjust"})
        resp = client.get("/api/v1/intents")
        assert resp.status_code == 200
        data = resp.json()
        assert data["success"] is True
        assert data["count"] == 2
        assert len(data["data"]) == 2

    def test_list_intents_empty(self, client: TestClient) -> None:
        resp = client.get("/api/v1/intents")
        assert resp.status_code == 200
        data = resp.json()
        assert data["success"] is True
        assert data["count"] == 0
        assert len(data["data"]) == 0

    def test_create_and_retrieve_lifecycle(self, client: TestClient) -> None:
        create = client.post(
            "/api/v1/intents",
            json={
                "intent_type": "order.create",
                "description": "Create order for customer",
                "source": "ai",
                "created_by": "ai_system",
                "tenant_id": "tenant_1",
                "priority": "urgent",
                "action_payload": {"product_id": "SKU-001", "quantity": "5"},
            },
        )
        assert create.json()["success"] is True
        intent_id = create.json()["data"]["intent_id"]

        get_resp = client.get(f"/api/v1/intents/{intent_id}")
        data = get_resp.json()["data"]
        assert data["intent_type"] == "order.create"
        assert data["source"] == "ai"
        assert data["created_by"] == "ai_system"
        assert data["tenant_id"] == "tenant_1"
        assert data["priority"] == "urgent"
        assert data["status"] == "draft"

        list_resp = client.get("/api/v1/intents")
        assert list_resp.json()["count"] == 1
