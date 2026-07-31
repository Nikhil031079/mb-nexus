"""Tests for Purchase Requisition API endpoints (Sprint 4.1 M2).

Requisition creation, update, submission, cancellation, and listing are
routed through the Intent pipeline:
Intent → Validation → Policy → Approval (when required) → Execution.
"""

from __future__ import annotations

from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient

from app.capabilities.procurement.api import routes
from app.capabilities.procurement.domain.entities import Department, Warehouse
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
    "_product_repo",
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


FUTURE = (date.today() + timedelta(days=10)).isoformat()


def _seed_reference_data() -> tuple[str, str]:
    """Seed a department, warehouse, and product for policy validation."""
    svc = routes.get_service()
    dept = Department(name="IT")
    svc.department_repo._repo._entities[dept.id] = dept  # type: ignore[attr-defined]
    wh = Warehouse(name="Main")
    svc.warehouse_repo._repo._entities[wh.id] = wh  # type: ignore[attr-defined]
    product = type("Product", (), {"id": "prod-1"})()
    routes.get_product_repo()._repo._entities["prod-1"] = product  # type: ignore[attr-defined]
    return dept.id, wh.id


def _create_request(dept_id: str, wh_id: str, **overrides) -> dict:
    body: dict = {
        "requestor_id": "user-1",
        "department_id": dept_id,
        "warehouse_id": wh_id,
        "items": [
            {
                "product_id": "prod-1",
                "description": "Widget",
                "quantity": 5,
                "unit": "ea",
                "estimated_price": 10.0,
                "tax": 0.0,
            }
        ],
        "priority": "medium",
        "required_date": FUTURE,
        "currency": "USD",
        "remarks": "",
        "user_id": "user-1",
    }
    body.update(overrides)
    return body


class TestRequisitionAPI:
    # --- Create ---
    def test_create_draft(self, client: TestClient) -> None:
        dept_id, wh_id = _seed_reference_data()
        resp = client.post("/api/v1/procurement/requisitions", json=_create_request(dept_id, wh_id))
        body = resp.json()
        assert body["success"] is True
        data = body["data"]
        assert data["status"] == "draft"
        assert data["total_amount"] == 50.0
        assert data["pr_number"].startswith("PR-")
        assert body["intent_id"] != ""

    def test_create_missing_field(self, client: TestClient) -> None:
        dept_id, wh_id = _seed_reference_data()
        resp = client.post(
            "/api/v1/procurement/requisitions",
            json=_create_request(dept_id, wh_id, requestor_id=""),
        )
        body = resp.json()
        assert body["success"] is False
        assert "requestor_id" in body["error"]

    def test_create_unknown_department_denied(self, client: TestClient) -> None:
        dept_id, wh_id = _seed_reference_data()
        resp = client.post(
            "/api/v1/procurement/requisitions",
            json=_create_request("nope", wh_id),
        )
        body = resp.json()
        assert body["success"] is False
        assert "department" in body["error"].lower()

    def test_create_unknown_product_denied(self, client: TestClient) -> None:
        dept_id, wh_id = _seed_reference_data()
        body = _create_request(dept_id, wh_id)
        body["items"][0]["product_id"] = "missing"
        resp = client.post("/api/v1/procurement/requisitions", json=body)
        assert resp.json()["success"] is False
        assert "product" in resp.json()["error"].lower()

    # --- List / Get ---
    def test_list_requisitions(self, client: TestClient) -> None:
        dept_id, wh_id = _seed_reference_data()
        client.post("/api/v1/procurement/requisitions", json=_create_request(dept_id, wh_id))
        resp = client.get("/api/v1/procurement/requisitions")
        assert resp.json()["success"] is True
        assert len(resp.json()["data"]) == 1
        assert resp.json()["data"][0]["status"] == "draft"

    def test_list_by_status(self, client: TestClient) -> None:
        dept_id, wh_id = _seed_reference_data()
        created = client.post("/api/v1/procurement/requisitions", json=_create_request(dept_id, wh_id))
        rid = created.json()["data"]["requisition_id"]
        client.post(
            f"/api/v1/procurement/requisitions/{rid}/cancel",
            json={"reason": "dup", "user_id": "user-1"},
        )
        cancelled = client.get("/api/v1/procurement/requisitions", params={"status": "cancelled"})
        assert cancelled.json()["success"] is True
        assert [r["id"] for r in cancelled.json()["data"]] == [rid]

    def test_list_invalid_status(self, client: TestClient) -> None:
        resp = client.get("/api/v1/procurement/requisitions", params={"status": "bogus"})
        assert resp.json()["success"] is False

    def test_get_requisition(self, client: TestClient) -> None:
        dept_id, wh_id = _seed_reference_data()
        created = client.post("/api/v1/procurement/requisitions", json=_create_request(dept_id, wh_id))
        rid = created.json()["data"]["requisition_id"]
        resp = client.get(f"/api/v1/procurement/requisitions/{rid}")
        assert resp.json()["success"] is True
        assert resp.json()["data"]["status"] == "draft"

    def test_get_requisition_not_found(self, client: TestClient) -> None:
        resp = client.get("/api/v1/procurement/requisitions/nonexistent")
        assert resp.json()["success"] is False

    # --- Update ---
    def test_update_draft(self, client: TestClient) -> None:
        dept_id, wh_id = _seed_reference_data()
        created = client.post("/api/v1/procurement/requisitions", json=_create_request(dept_id, wh_id))
        rid = created.json()["data"]["requisition_id"]

        resp = client.put(
            f"/api/v1/procurement/requisitions/{rid}",
            json={"remarks": "expedite please", "user_id": "user-1"},
        )
        assert resp.json()["success"] is True
        assert resp.json()["data"]["status"] == "draft"

        detail = client.get(f"/api/v1/procurement/requisitions/{rid}")
        assert detail.json()["data"]["remarks"] == "expedite please"

    def test_update_items(self, client: TestClient) -> None:
        dept_id, wh_id = _seed_reference_data()
        created = client.post("/api/v1/procurement/requisitions", json=_create_request(dept_id, wh_id))
        rid = created.json()["data"]["requisition_id"]

        body = _create_request(dept_id, wh_id)
        body["items"][0]["quantity"] = 20
        resp = client.put(f"/api/v1/procurement/requisitions/{rid}", json=body)
        assert resp.json()["success"] is True

        detail = client.get(f"/api/v1/procurement/requisitions/{rid}")
        assert detail.json()["data"]["total_amount"] == 200.0

    # --- Submit / Approval flow ---
    def test_submit_requires_approval_and_approves(self, client: TestClient) -> None:
        dept_id, wh_id = _seed_reference_data()
        created = client.post("/api/v1/procurement/requisitions", json=_create_request(dept_id, wh_id))
        rid = created.json()["data"]["requisition_id"]

        submit = client.post(
            f"/api/v1/procurement/requisitions/{rid}/submit",
            json={"user_id": "user-1"},
        )
        submit_body = submit.json()
        assert submit_body["success"] is False
        assert submit_body["status"] == "requires_approval"
        approval_id = submit_body["approval_request_id"]
        intent_id = submit_body["intent_id"]

        status = client.get(f"/api/v1/procurement/approval/{approval_id}")
        assert status.json()["success"] is True
        assert status.json()["data"]["status"] == "pending"
        assert status.json()["data"]["intent_id"] == intent_id
        assert status.json()["data"]["required_levels"] == 3

        # not approved before the chain completes
        detail = client.get(f"/api/v1/procurement/requisitions/{rid}")
        assert detail.json()["data"]["status"] == "draft"

        for index, approver in enumerate(("emp-1", "dept-manager-1", "purchase-manager-1")):
            decision = client.post(
                f"/api/v1/procurement/approval/{approval_id}/decide",
                json={"decision": "approve", "approver_id": approver, "comment": "ok"},
            )
            assert decision.json()["success"] is True
            expected = "approved" if index == 2 else "pending"
            assert decision.json()["data"]["status"] == expected

        final = client.get(f"/api/v1/procurement/requisitions/{rid}")
        assert final.json()["data"]["status"] == "approved"

    def test_submit_reject_does_not_approve(self, client: TestClient) -> None:
        dept_id, wh_id = _seed_reference_data()
        created = client.post("/api/v1/procurement/requisitions", json=_create_request(dept_id, wh_id))
        rid = created.json()["data"]["requisition_id"]

        submit = client.post(
            f"/api/v1/procurement/requisitions/{rid}/submit",
            json={"user_id": "user-1"},
        )
        approval_id = submit.json()["approval_request_id"]

        decision = client.post(
            f"/api/v1/procurement/approval/{approval_id}/decide",
            json={"decision": "reject", "approver_id": "emp-1"},
        )
        assert decision.json()["data"]["status"] == "rejected"

        detail = client.get(f"/api/v1/procurement/requisitions/{rid}")
        assert detail.json()["data"]["status"] == "draft"

    # --- Cancel ---
    def test_cancel_requisition(self, client: TestClient) -> None:
        dept_id, wh_id = _seed_reference_data()
        created = client.post("/api/v1/procurement/requisitions", json=_create_request(dept_id, wh_id))
        rid = created.json()["data"]["requisition_id"]

        resp = client.post(
            f"/api/v1/procurement/requisitions/{rid}/cancel",
            json={"reason": "no longer needed", "user_id": "user-1"},
        )
        body = resp.json()
        assert body["success"] is True
        assert body["data"]["status"] == "cancelled"
