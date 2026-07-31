"""Tests for Procurement API endpoints (Sprint 4.1 M1).

Supplier creation is routed through the Intent pipeline:
Intent → Validation → Policy → Approval (when required) → Execution.
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.capabilities.procurement.api import routes
from app.capabilities.procurement.services.procurement_service import ProcurementService
from app.main import app

_PIPELINE_GLOBALS = [
    "_intent_engine",
    "_intent_processor",
    "_intent_state_machine",
    "_policy_engine",
    "_intent_handler",
    "_execution_engine",
    "_approval_engine",
    "_event_bus",
    "_intent_repo",
    "_policy_registry",
    "_execution_registry",
    "_approval_registry",
    "_approval_repository",
]


def _reset_routes() -> None:
    """Reset the service and the cached intent pipeline components."""
    routes.set_service(ProcurementService())
    for attr in _PIPELINE_GLOBALS:
        setattr(routes, attr, None)


@pytest.fixture(autouse=True)
def _reset_service() -> None:
    _reset_routes()
    yield
    _reset_routes()


@pytest.fixture
def client() -> TestClient:
    return TestClient(app)


class TestProcurementAPI:
    # --- Dashboard ---
    def test_dashboard(self, client: TestClient) -> None:
        resp = client.get("/api/v1/procurement/dashboard")
        assert resp.status_code == 200
        data = resp.json()
        assert data["success"] is True
        assert data["data"]["total_suppliers"] == 0

    # --- Suppliers via intent pipeline ---
    def test_create_supplier(self, client: TestClient) -> None:
        resp = client.post(
            "/api/v1/procurement/suppliers",
            json={
                "company_name": "Acme Corp",
                "email": "info@acme.com",
                "payment_terms": "net_60",
                "user_id": "buyer-1",
            },
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["success"] is True
        assert data["data"]["company_name"] == "Acme Corp"
        assert data["data"]["status"] == "active"
        assert "intent_id" in data["data"]
        assert "supplier_id" in data["data"]

        # supplier is persisted and visible
        detail = client.get(f"/api/v1/procurement/suppliers/{data['data']['supplier_id']}")
        assert detail.json()["data"]["status"] == "active"
        assert detail.json()["data"]["email"] == "info@acme.com"

    def test_create_supplier_missing_company_name(self, client: TestClient) -> None:
        resp = client.post("/api/v1/procurement/suppliers", json={"email": "a@b.com"})
        assert resp.status_code == 200
        assert resp.json()["success"] is False

    def test_create_supplier_duplicate_denied(self, client: TestClient) -> None:
        first = client.post(
            "/api/v1/procurement/suppliers", json={"company_name": "Acme Corp"}
        )
        assert first.json()["success"] is True

        second = client.post(
            "/api/v1/procurement/suppliers", json={"company_name": "acme corp"}
        )
        body = second.json()
        assert body["success"] is False
        assert "exists" in body["error"]

    def test_list_suppliers(self, client: TestClient) -> None:
        client.post("/api/v1/procurement/suppliers", json={"company_name": "Acme"})
        resp = client.get("/api/v1/procurement/suppliers")
        assert resp.status_code == 200
        data = resp.json()
        assert data["success"] is True
        assert len(data["data"]) >= 1
        assert data["data"][0]["company_name"] == "Acme"

    def test_list_suppliers_by_status(self, client: TestClient) -> None:
        created = client.post(
            "/api/v1/procurement/suppliers", json={"company_name": "Acme"}
        )
        supplier_id = created.json()["data"]["supplier_id"]
        client.post(f"/api/v1/procurement/suppliers/{supplier_id}/deactivate")

        active = client.get("/api/v1/procurement/suppliers", params={"status": "active"})
        assert active.json()["success"] is True
        assert all(s["status"] == "active" for s in active.json()["data"])

        inactive = client.get("/api/v1/procurement/suppliers", params={"status": "inactive"})
        assert [s["company_name"] for s in inactive.json()["data"]] == ["Acme"]

    def test_list_suppliers_invalid_status(self, client: TestClient) -> None:
        resp = client.get("/api/v1/procurement/suppliers", params={"status": "bogus"})
        assert resp.json()["success"] is False

    def test_get_supplier(self, client: TestClient) -> None:
        created = client.post(
            "/api/v1/procurement/suppliers", json={"company_name": "Acme Corp"}
        )
        supplier_id = created.json()["data"]["supplier_id"]
        resp = client.get(f"/api/v1/procurement/suppliers/{supplier_id}")
        assert resp.status_code == 200
        assert resp.json()["data"]["company_name"] == "Acme Corp"

    def test_get_supplier_not_found(self, client: TestClient) -> None:
        resp = client.get("/api/v1/procurement/suppliers/nonexistent")
        assert resp.json()["success"] is False

    def test_update_supplier(self, client: TestClient) -> None:
        created = client.post(
            "/api/v1/procurement/suppliers", json={"company_name": "Acme Corp"}
        )
        supplier_id = created.json()["data"]["supplier_id"]
        resp = client.put(
            f"/api/v1/procurement/suppliers/{supplier_id}",
            json={"company_name": "Acme Inc", "credit_limit": 5000.0},
        )
        assert resp.status_code == 200
        assert resp.json()["data"]["company_name"] == "Acme Inc"

        detail = client.get(f"/api/v1/procurement/suppliers/{supplier_id}")
        assert detail.json()["data"]["credit_limit"] == 5000.0

    def test_update_supplier_invalid_email(self, client: TestClient) -> None:
        created = client.post(
            "/api/v1/procurement/suppliers", json={"company_name": "Acme Corp"}
        )
        supplier_id = created.json()["data"]["supplier_id"]
        resp = client.put(
            f"/api/v1/procurement/suppliers/{supplier_id}", json={"email": "bad"}
        )
        assert resp.json()["success"] is False

    def test_delete_supplier(self, client: TestClient) -> None:
        created = client.post(
            "/api/v1/procurement/suppliers", json={"company_name": "Acme Corp"}
        )
        supplier_id = created.json()["data"]["supplier_id"]
        resp = client.delete(f"/api/v1/procurement/suppliers/{supplier_id}")
        assert resp.status_code == 200
        assert resp.json()["success"] is True

    # --- Supplier lifecycle ---
    def test_activate_deactivate_blacklist(self, client: TestClient) -> None:
        created = client.post(
            "/api/v1/procurement/suppliers", json={"company_name": "Acme Corp"}
        )
        supplier_id = created.json()["data"]["supplier_id"]

        deactivated = client.post(f"/api/v1/procurement/suppliers/{supplier_id}/deactivate")
        assert deactivated.json()["data"]["status"] == "inactive"

        activated = client.post(f"/api/v1/procurement/suppliers/{supplier_id}/activate")
        assert activated.json()["data"]["status"] == "active"

        blacklisted = client.post(f"/api/v1/procurement/suppliers/{supplier_id}/blacklist")
        assert blacklisted.json()["data"]["status"] == "blacklisted"

        pending = client.post(f"/api/v1/procurement/suppliers/{supplier_id}/mark-pending")
        assert pending.json()["data"]["status"] == "pending_approval"

    # --- Approval flow ---
    def test_create_supplier_requires_approval(self, client: TestClient) -> None:
        resp = client.post(
            "/api/v1/procurement/suppliers",
            json={"company_name": "Premium Corp", "credit_limit": 200000.0},
        )
        body = resp.json()
        assert body["success"] is False
        assert body["status"] == "requires_approval"
        assert body["approval_request_id"] != ""
        assert "intent_id" in body

        # no supplier created yet
        suppliers = client.get("/api/v1/procurement/suppliers")
        assert suppliers.json()["data"] == []

    def test_create_supplier_approval_pending_terms(self, client: TestClient) -> None:
        resp = client.post(
            "/api/v1/procurement/suppliers",
            json={"company_name": "Slow Pay Co", "payment_terms": "net_90"},
        )
        assert resp.json()["status"] == "requires_approval"

    def test_approval_status_and_approve(self, client: TestClient) -> None:
        created = client.post(
            "/api/v1/procurement/suppliers",
            json={
                "company_name": "Premium Corp",
                "credit_limit": 150000.0,
                "user_id": "buyer-1",
            },
        )
        approval_id = created.json()["approval_request_id"]
        intent_id = created.json()["intent_id"]

        status = client.get(f"/api/v1/procurement/approval/{approval_id}")
        assert status.json()["success"] is True
        assert status.json()["data"]["status"] == "pending"
        assert status.json()["data"]["intent_id"] == intent_id
        assert status.json()["data"]["required_levels"] == 1

        decision = client.post(
            f"/api/v1/procurement/approval/{approval_id}/decide",
            json={"decision": "approve", "approver_id": "manager-1", "comment": "ok"},
        )
        body = decision.json()
        assert body["success"] is True
        assert body["data"]["status"] == "approved"
        assert body["data"]["execution"]["success"] is True
        supplier_id = body["data"]["execution"]["supplier_id"]

        detail = client.get(f"/api/v1/procurement/suppliers/{supplier_id}")
        assert detail.json()["data"]["status"] == "active"
        assert detail.json()["data"]["company_name"] == "Premium Corp"

    def test_approval_reject_does_not_create(self, client: TestClient) -> None:
        created = client.post(
            "/api/v1/procurement/suppliers",
            json={"company_name": "Premium Corp", "credit_limit": 150000.0},
        )
        approval_id = created.json()["approval_request_id"]

        decision = client.post(
            f"/api/v1/procurement/approval/{approval_id}/decide",
            json={"decision": "reject", "approver_id": "manager-1"},
        )
        assert decision.json()["data"]["status"] == "rejected"

        suppliers = client.get("/api/v1/procurement/suppliers")
        assert suppliers.json()["data"] == []

    def test_approval_invalid_decision(self, client: TestClient) -> None:
        created = client.post(
            "/api/v1/procurement/suppliers",
            json={"company_name": "Premium Corp", "credit_limit": 150000.0},
        )
        approval_id = created.json()["approval_request_id"]

        decision = client.post(
            f"/api/v1/procurement/approval/{approval_id}/decide",
            json={"decision": "maybe"},
        )
        assert decision.json()["success"] is False

    def test_approval_not_found(self, client: TestClient) -> None:
        resp = client.get("/api/v1/procurement/approval/nonexistent")
        assert resp.json()["success"] is False

    # --- Permissions ---
    def test_list_permissions(self, client: TestClient) -> None:
        resp = client.get("/api/v1/procurement/permissions")
        assert resp.status_code == 200
        assert len(resp.json()["data"]) == 5
