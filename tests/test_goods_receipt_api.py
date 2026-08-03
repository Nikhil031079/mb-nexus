"""Tests for Goods Receipt REST API endpoints (Sprint 4.1 M5 Phase 4).

All goods receipt endpoints are exposed through the standard intent
pipeline: Intent → Validation → Policy → Approval (when required) →
Execution → Audit. Receiving always routes through the warehouse manager
approval chain (GRN_RECEIVE_APPROVAL_CHAIN), and the goods receipt
workflow tracks the full create → receive → complete lifecycle.
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.capabilities.procurement.api import routes
from app.capabilities.procurement.domain.entities import (
    Supplier,
    SupplierStatus,
    Warehouse,
)
from app.capabilities.procurement.domain.purchase_order import (
    PurchaseOrder,
    PurchaseOrderItem,
    PurchaseOrderStatus,
)
from app.capabilities.procurement.services.procurement_service import ProcurementService
from app.core.intent.enums import IntentStatus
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
    "_audit_service",
    "_workflow_registry",
    "_workflow_repository",
    "_workflow_engine",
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


TODAY = "2026-01-15"


def _grn_item(po_item_id: str, **overrides: object) -> dict:
    """A serialized goods receipt line item payload."""
    item: dict = {
        "po_item_id": po_item_id,
        "product_id": "prod-1",
        "description": "Widget",
        "quantity_ordered": 10.0,
        "quantity_received": 10.0,
        "quantity_accepted": 10.0,
        "quantity_rejected": 0.0,
        "unit": "ea",
    }
    item.update(overrides)
    return item


def _seed_reference() -> tuple[str, str, str]:
    """Seed an active supplier, active warehouse, and issued PO; return their IDs."""
    svc = routes.get_service()
    supplier = Supplier(company_name="Acme Corp", status=SupplierStatus.ACTIVE)
    svc.supplier_repo._repo._entities[supplier.id] = supplier  # type: ignore[attr-defined]
    warehouse = Warehouse(name="Main Warehouse", code="MAIN", id="wh-1")
    svc.warehouse_repo._repo._entities[warehouse.id] = warehouse  # type: ignore[attr-defined]
    po_item = PurchaseOrderItem(
        product_id="prod-1",
        description="Widget",
        quantity=10.0,
        unit_price=5.0,
    )
    po = PurchaseOrder(
        po_number="PO-20260101-0001",
        supplier_id=supplier.id,
        status=PurchaseOrderStatus.ISSUED,
        items=[po_item],
    )
    svc.po_repo._repo._entities[po.id] = po  # type: ignore[attr-defined]
    return supplier.id, po.id, po_item.id


def _grn_request(**overrides: object) -> dict:
    """A valid goods receipt creation request."""
    supplier_id, po_id, po_item_id = _seed_reference()
    request: dict = {
        "po_id": po_id,
        "supplier_id": supplier_id,
        "warehouse_id": "wh-1",
        "received_date": TODAY,
        "remarks": "",
        "items": [_grn_item(po_item_id)],
        "user_id": "user-1",
    }
    for key, value in overrides.items():
        request[key] = value
    return request


def _create_grn(client: TestClient, **overrides: object) -> dict:
    """Create a goods receipt through the API, returning the JSON body."""
    return client.post(
        "/api/v1/procurement/goods-receipts",
        json=_grn_request(**overrides),
    ).json()


def _create_grn_id(client: TestClient) -> str:
    """Create a goods receipt and return its ID."""
    created = _create_grn(client)
    assert created["success"] is True
    return created["data"]["grn_id"]


def _receive_grn(client: TestClient, grn_id: str) -> dict:
    """Request receiving a goods receipt, returning the JSON body."""
    return client.post(
        f"/api/v1/procurement/goods-receipts/{grn_id}/receive",
        json={"user_id": "user-1"},
    ).json()


def _received_grn_id(client: TestClient) -> str:
    """Create and receive (approve) a goods receipt, returning its ID."""
    grn_id = _create_grn_id(client)

    receive = _receive_grn(client, grn_id)
    assert receive["success"] is False
    assert receive["status"] == "requires_approval"
    approval_id = receive["approval_request_id"]

    decision = client.post(
        f"/api/v1/procurement/approval/{approval_id}/decide",
        json={"decision": "approve", "approver_id": "wh-mgr-1"},
    )
    assert decision.json()["success"] is True
    assert decision.json()["data"]["execution"]["success"] is True
    return grn_id


def _completed_grn_id(client: TestClient) -> str:
    """Create, receive (approve), and complete a goods receipt, returning its ID."""
    grn_id = _received_grn_id(client)
    complete = client.post(
        f"/api/v1/procurement/goods-receipts/{grn_id}/complete",
        json={"user_id": "user-1"},
    )
    assert complete.json()["success"] is True
    return grn_id


class TestGoodsReceiptCreate:
    def test_create_draft(self, client: TestClient) -> None:
        body = _create_grn(client)
        assert body["success"] is True
        data = body["data"]
        assert data["status"] == "draft"
        assert data["grn_number"].startswith("GRN-")
        assert body["intent_id"] != ""
        assert data["workflow_instance_id"] != ""
        assert data["workflow_status"] == "waiting"

    def test_create_intent_completes_through_pipeline(self, client: TestClient) -> None:
        body = _create_grn(client)
        assert body["success"] is True
        intent = routes._intent_repo._intents[body["intent_id"]]  # type: ignore[attr-defined]
        assert intent.status == IntentStatus.COMPLETED

    def test_create_missing_po(self, client: TestClient) -> None:
        body = _create_grn(client, po_id="")
        assert body["success"] is False
        assert "po_id" in body["error"]

    def test_create_empty_items_denied(self, client: TestClient) -> None:
        body = _create_grn(client, items=[])
        assert body["success"] is False
        assert "items" in body["error"]

    def test_create_unknown_po_denied(self, client: TestClient) -> None:
        body = _create_grn(client, po_id="missing")
        assert body["success"] is False
        assert "Purchase order" in body["error"]

    def test_create_unknown_supplier_denied(self, client: TestClient) -> None:
        body = _create_grn(client, supplier_id="missing")
        assert body["success"] is False
        assert "Supplier" in body["error"]

    def test_create_unknown_warehouse_denied(self, client: TestClient) -> None:
        body = _create_grn(client, warehouse_id="wh-missing")
        assert body["success"] is False
        assert "Warehouse" in body["error"]


class TestGoodsReceiptListAndGet:
    def test_list_goods_receipts(self, client: TestClient) -> None:
        _create_grn_id(client)
        resp = client.get("/api/v1/procurement/goods-receipts")
        body = resp.json()
        assert body["success"] is True
        assert len(body["data"]) == 1
        assert body["data"][0]["status"] == "draft"

    def test_list_by_status(self, client: TestClient) -> None:
        _create_grn_id(client)
        resp = client.get(
            "/api/v1/procurement/goods-receipts",
            params={"status": "draft"},
        )
        assert resp.json()["success"] is True
        assert len(resp.json()["data"]) == 1

        received = client.get(
            "/api/v1/procurement/goods-receipts",
            params={"status": "received"},
        )
        assert received.json()["success"] is True
        assert received.json()["data"] == []

    def test_list_invalid_status(self, client: TestClient) -> None:
        resp = client.get(
            "/api/v1/procurement/goods-receipts",
            params={"status": "bogus"},
        )
        assert resp.json()["success"] is False

    def test_get_goods_receipt(self, client: TestClient) -> None:
        grn_id = _create_grn_id(client)
        resp = client.get(f"/api/v1/procurement/goods-receipts/{grn_id}")
        body = resp.json()
        assert body["success"] is True
        assert body["data"]["status"] == "draft"
        assert body["data"]["item_count"] == 1
        assert body["data"]["total_received"] == 10.0

    def test_get_goods_receipt_not_found(self, client: TestClient) -> None:
        resp = client.get("/api/v1/procurement/goods-receipts/nonexistent")
        assert resp.json()["success"] is False
        assert "not found" in resp.json()["error"]


class TestGoodsReceiptReceive:
    def test_receive_requires_approval_and_approves(self, client: TestClient) -> None:
        grn_id = _create_grn_id(client)

        receive = _receive_grn(client, grn_id)
        assert receive["success"] is False
        assert receive["status"] == "requires_approval"
        approval_id = receive["approval_request_id"]
        assert receive["intent_id"] != ""

        status = client.get(f"/api/v1/procurement/approval/{approval_id}")
        assert status.json()["success"] is True
        assert status.json()["data"]["status"] == "pending"
        assert status.json()["data"]["required_levels"] == 1

        decision = client.post(
            f"/api/v1/procurement/approval/{approval_id}/decide",
            json={"decision": "approve", "approver_id": "wh-mgr-1"},
        )
        assert decision.json()["success"] is True
        assert decision.json()["data"]["status"] == "approved"
        assert decision.json()["data"]["execution"]["success"] is True

        detail = client.get(f"/api/v1/procurement/goods-receipts/{grn_id}")
        assert detail.json()["data"]["status"] == "received"

    def test_receive_reject_does_not_receive(self, client: TestClient) -> None:
        grn_id = _create_grn_id(client)

        receive = _receive_grn(client, grn_id)
        approval_id = receive["approval_request_id"]

        decision = client.post(
            f"/api/v1/procurement/approval/{approval_id}/decide",
            json={"decision": "reject", "approver_id": "wh-mgr-1"},
        )
        assert decision.json()["data"]["status"] == "rejected"

        detail = client.get(f"/api/v1/procurement/goods-receipts/{grn_id}")
        assert detail.json()["data"]["status"] == "draft"

    def test_receive_unknown_grn(self, client: TestClient) -> None:
        resp = client.post(
            "/api/v1/procurement/goods-receipts/missing/receive",
            json={"user_id": "user-1"},
        )
        body = resp.json()
        assert body["success"] is False
        assert "not found" in body["error"]

    def test_receive_twice_denied(self, client: TestClient) -> None:
        grn_id = _received_grn_id(client)

        receive = _receive_grn(client, grn_id)
        assert receive["success"] is False
        assert "cannot be modified" in receive["error"]


class TestGoodsReceiptComplete:
    def test_complete_requires_received(self, client: TestClient) -> None:
        grn_id = _create_grn_id(client)
        complete = client.post(
            f"/api/v1/procurement/goods-receipts/{grn_id}/complete",
            json={"user_id": "user-1"},
        )
        body = complete.json()
        assert body["success"] is False
        assert "cannot be modified" in body["error"]

    def test_complete_received_grn(self, client: TestClient) -> None:
        grn_id = _received_grn_id(client)
        complete = client.post(
            f"/api/v1/procurement/goods-receipts/{grn_id}/complete",
            json={"user_id": "user-1"},
        )
        body = complete.json()
        assert body["success"] is True
        assert body["data"]["status"] == "completed"

        detail = client.get(f"/api/v1/procurement/goods-receipts/{grn_id}")
        assert detail.json()["data"]["status"] == "completed"


class TestGoodsReceiptCancel:
    def test_cancel_draft(self, client: TestClient) -> None:
        grn_id = _create_grn_id(client)
        cancel = client.post(
            f"/api/v1/procurement/goods-receipts/{grn_id}/cancel",
            json={"reason": "wrong goods", "user_id": "user-1"},
        )
        body = cancel.json()
        assert body["success"] is True
        assert body["data"]["status"] == "cancelled"

    def test_cancel_completed_denied(self, client: TestClient) -> None:
        grn_id = _completed_grn_id(client)
        cancel = client.post(
            f"/api/v1/procurement/goods-receipts/{grn_id}/cancel",
            json={"reason": "late", "user_id": "user-1"},
        )
        body = cancel.json()
        assert body["success"] is False
        assert "cannot be modified" in body["error"]

    def test_cancel_unknown_grn(self, client: TestClient) -> None:
        resp = client.post(
            "/api/v1/procurement/goods-receipts/missing/cancel",
            json={"reason": "oops", "user_id": "user-1"},
        )
        body = resp.json()
        assert body["success"] is False
        assert "not found" in body["error"]


class TestGoodsReceiptWorkflow:
    def test_create_starts_workflow_waiting_at_receive(self, client: TestClient) -> None:
        created = _create_grn(client)
        workflow_id = created["data"]["workflow_instance_id"]
        assert workflow_id != ""

        instance = routes._workflow_engine.get_instance(workflow_id)  # type: ignore[attr-defined]
        assert instance is not None
        assert instance.is_waiting
        assert instance.current_step == "receive_grn"

    def test_workflow_endpoint_after_create(self, client: TestClient) -> None:
        grn_id = _create_grn_id(client)
        resp = client.get(f"/api/v1/procurement/goods-receipts/{grn_id}/workflow")
        body = resp.json()
        assert body["success"] is True
        assert body["data"]["status"] == "waiting"
        assert body["data"]["current_step"] == "receive_grn"
        assert body["data"]["step_count"] == 1

    def test_workflow_endpoint_after_receive_approval(self, client: TestClient) -> None:
        grn_id = _received_grn_id(client)
        resp = client.get(f"/api/v1/procurement/goods-receipts/{grn_id}/workflow")
        body = resp.json()
        assert body["success"] is True
        assert body["data"]["status"] == "running"
        assert body["data"]["current_step"] == "complete_grn"

    def test_workflow_endpoint_after_complete(self, client: TestClient) -> None:
        grn_id = _completed_grn_id(client)
        resp = client.get(f"/api/v1/procurement/goods-receipts/{grn_id}/workflow")
        body = resp.json()
        assert body["success"] is True
        assert body["data"]["status"] == "completed"

    def test_workflow_endpoint_unknown_grn(self, client: TestClient) -> None:
        resp = client.get("/api/v1/procurement/goods-receipts/missing/workflow")
        body = resp.json()
        assert body["success"] is False
        assert "No workflow instance" in body["error"]


class TestGoodsReceiptAudit:
    def test_create_records_audit(self, client: TestClient) -> None:
        created = _create_grn(client)
        grn_id = created["data"]["grn_id"]
        audit = routes._audit_service  # type: ignore[attr-defined]
        assert audit is not None
        completed = audit.query(
            action="procurement.goods_receipt.create.execution.completed",
            success_only=True,
        )
        assert len(completed) == 1
        assert completed[0].resource_id == grn_id

    def test_receive_records_audit_after_approval(self, client: TestClient) -> None:
        grn_id = _received_grn_id(client)
        audit = routes._audit_service  # type: ignore[attr-defined]
        assert audit is not None
        completed = audit.query(
            action="procurement.goods_receipt.receive.execution.completed",
            success_only=True,
        )
        assert len(completed) == 1
        assert completed[0].resource_id == grn_id

    def test_complete_records_audit(self, client: TestClient) -> None:
        grn_id = _completed_grn_id(client)
        audit = routes._audit_service  # type: ignore[attr-defined]
        assert audit is not None
        completed = audit.query(
            action="procurement.goods_receipt.complete.execution.completed",
            success_only=True,
        )
        assert len(completed) == 1
        assert completed[0].resource_id == grn_id

    def test_cancel_records_audit(self, client: TestClient) -> None:
        grn_id = _create_grn_id(client)
        cancel = client.post(
            f"/api/v1/procurement/goods-receipts/{grn_id}/cancel",
            json={"reason": "backlog", "user_id": "user-1"},
        )
        assert cancel.json()["success"] is True
        audit = routes._audit_service  # type: ignore[attr-defined]
        assert audit is not None
        completed = audit.query(
            action="procurement.goods_receipt.cancel.execution.completed",
            success_only=True,
        )
        assert len(completed) == 1
        assert completed[0].resource_id == grn_id


class TestGoodsReceiptPermissions:
    def test_list_permissions_includes_grn_approve(self, client: TestClient) -> None:
        resp = client.get("/api/v1/procurement/permissions")
        assert resp.status_code == 200
        permissions = resp.json()["data"]
        assert {"resource": "procurement.goods_receipt", "action": "approve"} in permissions


class TestGoodsReceiptLifecycle:
    def test_full_lifecycle_through_pipeline(self, client: TestClient) -> None:
        grn_id = _create_grn_id(client)
        assert client.get(f"/api/v1/procurement/goods-receipts/{grn_id}").json()["data"][
            "status"
        ] == "draft"

        receive = _receive_grn(client, grn_id)
        assert receive["status"] == "requires_approval"
        approval_id = receive["approval_request_id"]

        decision = client.post(
            f"/api/v1/procurement/approval/{approval_id}/decide",
            json={"decision": "approve", "approver_id": "wh-mgr-1"},
        )
        assert decision.json()["data"]["execution"]["success"] is True
        assert client.get(f"/api/v1/procurement/goods-receipts/{grn_id}").json()["data"][
            "status"
        ] == "received"

        complete = client.post(
            f"/api/v1/procurement/goods-receipts/{grn_id}/complete",
            json={"user_id": "user-1"},
        )
        assert complete.json()["success"] is True
        assert complete.json()["data"]["status"] == "completed"

        workflow = client.get(f"/api/v1/procurement/goods-receipts/{grn_id}/workflow")
        assert workflow.json()["data"]["status"] == "completed"
