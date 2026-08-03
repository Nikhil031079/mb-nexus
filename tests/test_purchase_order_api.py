"""Tests for Purchase Order API endpoints (Sprint 4.1 M4 Phase 4).

All purchase order endpoints are exposed through the standard intent
pipeline: Intent → Validation → Policy → Approval (when required) →
Execution → Audit. Issuance always routes through the procurement
manager approval chain, and the purchase order workflow tracks the
full create → issue → close lifecycle.
"""

from __future__ import annotations

from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient

from app.capabilities.procurement.api import routes
from app.capabilities.procurement.domain.entities import Supplier, SupplierStatus
from app.capabilities.procurement.domain.purchase_order import (
    PurchaseOrder,
    PurchaseOrderItem,
    PurchaseOrderStatus,
)
from app.capabilities.procurement.domain.rfq_entities import (
    SupplierQuotation,
    SupplierQuotationStatus,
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


ORDER_DATE = date.today().isoformat()
DELIVERY_DATE = (date.today() + timedelta(days=10)).isoformat()


def _po_item(**overrides: object) -> dict:
    """A serialized purchase order line item payload."""
    item: dict = {
        "product_id": "prod-1",
        "description": "Widget",
        "quantity": 10.0,
        "unit": "ea",
        "unit_price": 5.0,
        "discount": 0.0,
        "tax": 0.0,
    }
    item.update(overrides)
    return item


def _seed_active_supplier(supplier_id: str = "sup-1") -> str:
    """Seed an active supplier, returning its ID."""
    svc = routes.get_service()
    supplier = Supplier(
        company_name="Acme Corp",
        status=SupplierStatus.ACTIVE,
        id=supplier_id,
    )
    svc.supplier_repo._repo._entities[supplier.id] = supplier  # type: ignore[attr-defined]
    return supplier.id


def _seed_supplier(status: SupplierStatus, supplier_id: str = "sup-1") -> str:
    """Seed a supplier with the given status, returning its ID."""
    svc = routes.get_service()
    supplier = Supplier(
        company_name=f"Supplier {status.value}",
        status=status,
        id=supplier_id,
    )
    svc.supplier_repo._repo._entities[supplier.id] = supplier  # type: ignore[attr-defined]
    return supplier.id


def _seed_quotation(
    supplier_id: str,
    *,
    quotation_id: str = "qtn-1",
    status: SupplierQuotationStatus = SupplierQuotationStatus.ACCEPTED,
) -> str:
    """Seed a supplier quotation, returning its ID."""
    svc = routes.get_service()
    quotation = SupplierQuotation(
        rfq_id="rfq-1",
        supplier_id=supplier_id,
        quotation_number="QTN-1",
        status=status,
        id=quotation_id,
    )
    svc.quotation_repo._repo._entities[quotation.id] = quotation  # type: ignore[attr-defined]
    return quotation.id


def _seed_reference(supplier_id: str = "sup-1") -> tuple[str, str]:
    """Seed an active supplier and accepted quotation, returning their IDs."""
    _seed_active_supplier(supplier_id)
    return supplier_id, _seed_quotation(supplier_id)


def _seed_po(
    *,
    supplier_id: str = "sup-1",
    po_number: str = "PO-SEED-0001",
    status: PurchaseOrderStatus = PurchaseOrderStatus.DRAFT,
    order_date: date | str | None = None,
    expected_delivery: date | str | None = None,
) -> str:
    """Seed a purchase order directly into the repository, returning its ID."""
    from app.capabilities.procurement.services.purchase_order_service import (
        parse_po_date,
    )

    svc = routes.get_service()
    po = PurchaseOrder(
        po_number=po_number,
        supplier_id=supplier_id,
        order_date=parse_po_date(order_date),
        expected_delivery=parse_po_date(expected_delivery),
        status=status,
        items=[PurchaseOrderItem.from_dict(_po_item())],
    )
    svc.po_repo._repo._entities[po.id] = po  # type: ignore[attr-defined]
    return po.id


def _po_request(**overrides: object) -> dict:
    body: dict = {
        "supplier_id": "sup-1",
        "quotation_id": "qtn-1",
        "order_date": ORDER_DATE,
        "expected_delivery": DELIVERY_DATE,
        "currency": "USD",
        "remarks": "",
        "items": [_po_item()],
        "user_id": "user-1",
    }
    body.update(overrides)
    return body


def _create_po(client: TestClient, **overrides: object) -> dict:
    """Create a purchase order and return the response body."""
    _seed_reference()
    return client.post(
        "/api/v1/procurement/purchase-orders",
        json=_po_request(**overrides),
    ).json()


def _create_po_id(client: TestClient) -> str:
    """Create a purchase order and return its ID."""
    created = _create_po(client)
    assert created["success"] is True
    return created["data"]["po_id"]


def _issued_po_id(client: TestClient) -> str:
    """Create and issue (approve) a purchase order, returning its ID."""
    po_id = _create_po_id(client)

    issue = client.post(
        f"/api/v1/procurement/purchase-orders/{po_id}/issue",
        json={"user_id": "user-1"},
    )
    issue_body = issue.json()
    assert issue_body["success"] is False
    assert issue_body["status"] == "requires_approval"
    approval_id = issue_body["approval_request_id"]

    decision = client.post(
        f"/api/v1/procurement/approval/{approval_id}/decide",
        json={"decision": "approve", "approver_id": "proc-mgr-1"},
    )
    assert decision.json()["success"] is True
    assert decision.json()["data"]["execution"]["success"] is True
    return po_id


class TestPurchaseOrderCreate:
    def test_create_draft(self, client: TestClient) -> None:
        body = _create_po(client)
        assert body["success"] is True
        data = body["data"]
        assert data["status"] == "draft"
        assert data["po_number"].startswith("PO-")
        assert body["intent_id"] != ""
        assert data["workflow_instance_id"] != ""
        assert data["workflow_status"] == "waiting"

    def test_create_intent_completes_through_pipeline(self, client: TestClient) -> None:
        body = _create_po(client)
        assert body["success"] is True
        intent = routes._intent_repo._intents[body["intent_id"]]  # type: ignore[attr-defined]
        assert intent.status == IntentStatus.COMPLETED

    def test_create_missing_supplier(self, client: TestClient) -> None:
        body = _create_po(client, supplier_id="")
        assert body["success"] is False
        assert "supplier_id" in body["error"]

    def test_create_empty_items_denied(self, client: TestClient) -> None:
        body = _create_po(client, items=[])
        assert body["success"] is False
        assert "items" in body["error"]

    def test_create_unknown_supplier_denied(self, client: TestClient) -> None:
        body = _create_po(client, supplier_id="missing")
        assert body["success"] is False
        assert "Supplier" in body["error"]

    def test_create_inactive_supplier_denied(self, client: TestClient) -> None:
        supplier_id = _seed_supplier(SupplierStatus.PENDING_APPROVAL)
        _seed_quotation(supplier_id)
        resp = client.post(
            "/api/v1/procurement/purchase-orders",
            json=_po_request(),
        )
        body = resp.json()
        assert body["success"] is False
        assert "active" in body["error"].lower()

    def test_create_unaccepted_quotation_denied(self, client: TestClient) -> None:
        supplier_id = _seed_active_supplier()
        _seed_quotation(supplier_id, status=SupplierQuotationStatus.SUBMITTED)
        resp = client.post(
            "/api/v1/procurement/purchase-orders",
            json=_po_request(),
        )
        body = resp.json()
        assert body["success"] is False
        assert "accepted" in body["error"].lower()

    def test_create_unknown_quotation_denied(self, client: TestClient) -> None:
        _seed_active_supplier()
        resp = client.post(
            "/api/v1/procurement/purchase-orders",
            json=_po_request(quotation_id="missing"),
        )
        body = resp.json()
        assert body["success"] is False
        assert "does not exist" in body["error"]

    def test_create_past_delivery_denied(self, client: TestClient) -> None:
        past = (date.today() - timedelta(days=1)).isoformat()
        body = _create_po(client, expected_delivery=past)
        assert body["success"] is False


class TestPurchaseOrderListAndGet:
    def test_list_purchase_orders(self, client: TestClient) -> None:
        _create_po_id(client)
        resp = client.get("/api/v1/procurement/purchase-orders")
        body = resp.json()
        assert body["success"] is True
        assert len(body["data"]) == 1
        assert body["data"][0]["status"] == "draft"

    def test_list_by_status(self, client: TestClient) -> None:
        _create_po_id(client)
        resp = client.get(
            "/api/v1/procurement/purchase-orders",
            params={"status": "draft"},
        )
        assert resp.json()["success"] is True
        assert len(resp.json()["data"]) == 1

        issued = client.get(
            "/api/v1/procurement/purchase-orders",
            params={"status": "issued"},
        )
        assert issued.json()["success"] is True
        assert issued.json()["data"] == []

    def test_list_invalid_status(self, client: TestClient) -> None:
        resp = client.get(
            "/api/v1/procurement/purchase-orders",
            params={"status": "bogus"},
        )
        assert resp.json()["success"] is False

    def test_get_purchase_order(self, client: TestClient) -> None:
        po_id = _create_po_id(client)
        resp = client.get(f"/api/v1/procurement/purchase-orders/{po_id}")
        body = resp.json()
        assert body["success"] is True
        assert body["data"]["status"] == "draft"
        assert body["data"]["item_count"] == 1
        assert body["data"]["total_amount"] == 50.0

    def test_get_purchase_order_not_found(self, client: TestClient) -> None:
        resp = client.get("/api/v1/procurement/purchase-orders/nonexistent")
        assert resp.json()["success"] is False
        assert "not found" in resp.json()["error"]


class TestPurchaseOrderIssue:
    def test_issue_requires_approval_and_approves(self, client: TestClient) -> None:
        po_id = _create_po_id(client)

        issue = client.post(
            f"/api/v1/procurement/purchase-orders/{po_id}/issue",
            json={"user_id": "user-1"},
        )
        issue_body = issue.json()
        assert issue_body["success"] is False
        assert issue_body["status"] == "requires_approval"
        approval_id = issue_body["approval_request_id"]
        assert issue_body["intent_id"] != ""

        status = client.get(f"/api/v1/procurement/approval/{approval_id}")
        assert status.json()["success"] is True
        assert status.json()["data"]["status"] == "pending"
        assert status.json()["data"]["required_levels"] == 1

        decision = client.post(
            f"/api/v1/procurement/approval/{approval_id}/decide",
            json={"decision": "approve", "approver_id": "proc-mgr-1"},
        )
        assert decision.json()["success"] is True
        assert decision.json()["data"]["status"] == "approved"
        assert decision.json()["data"]["execution"]["success"] is True

        detail = client.get(f"/api/v1/procurement/purchase-orders/{po_id}")
        assert detail.json()["data"]["status"] == "issued"

    def test_issue_reject_does_not_issue(self, client: TestClient) -> None:
        po_id = _create_po_id(client)

        issue = client.post(
            f"/api/v1/procurement/purchase-orders/{po_id}/issue",
            json={"user_id": "user-1"},
        )
        approval_id = issue.json()["approval_request_id"]

        decision = client.post(
            f"/api/v1/procurement/approval/{approval_id}/decide",
            json={"decision": "reject", "approver_id": "proc-mgr-1"},
        )
        assert decision.json()["data"]["status"] == "rejected"

        detail = client.get(f"/api/v1/procurement/purchase-orders/{po_id}")
        assert detail.json()["data"]["status"] == "draft"

    def test_issue_unknown_po(self, client: TestClient) -> None:
        resp = client.post(
            "/api/v1/procurement/purchase-orders/missing/issue",
            json={"user_id": "user-1"},
        )
        body = resp.json()
        assert body["success"] is False
        assert "not found" in body["error"]

    def test_issue_missing_dates_denied(self, client: TestClient) -> None:
        supplier_id = _seed_active_supplier()
        po_id = _seed_po(supplier_id=supplier_id)

        issue = client.post(
            f"/api/v1/procurement/purchase-orders/{po_id}/issue",
            json={"user_id": "user-1"},
        )
        assert issue.json()["status"] == "requires_approval"
        approval_id = issue.json()["approval_request_id"]

        decision = client.post(
            f"/api/v1/procurement/approval/{approval_id}/decide",
            json={"decision": "approve", "approver_id": "proc-mgr-1"},
        )
        body = decision.json()
        assert body["success"] is True
        assert body["data"]["execution"]["success"] is False
        assert "order_date" in body["data"]["execution"]["error"]


class TestPurchaseOrderCancel:
    def test_cancel_draft(self, client: TestClient) -> None:
        po_id = _create_po_id(client)

        resp = client.post(
            f"/api/v1/procurement/purchase-orders/{po_id}/cancel",
            json={"reason": "no longer needed", "user_id": "user-1"},
        )
        body = resp.json()
        assert body["success"] is True
        assert body["data"]["status"] == "cancelled"

    def test_cancel_issued(self, client: TestClient) -> None:
        po_id = _issued_po_id(client)

        resp = client.post(
            f"/api/v1/procurement/purchase-orders/{po_id}/cancel",
            json={"reason": "duplicate order", "user_id": "user-1"},
        )
        body = resp.json()
        assert body["success"] is True
        assert body["data"]["status"] == "cancelled"

    def test_cancel_closed_denied(self, client: TestClient) -> None:
        po_id = _issued_po_id(client)
        close = client.post(
            f"/api/v1/procurement/purchase-orders/{po_id}/close",
            json={"user_id": "user-1"},
        )
        assert close.json()["success"] is True

        resp = client.post(
            f"/api/v1/procurement/purchase-orders/{po_id}/cancel",
            json={"reason": "too late", "user_id": "user-1"},
        )
        body = resp.json()
        assert body["success"] is False
        assert "cannot be modified" in body["error"]

    def test_cancel_unknown_po(self, client: TestClient) -> None:
        resp = client.post(
            "/api/v1/procurement/purchase-orders/missing/cancel",
            json={"reason": "no", "user_id": "user-1"},
        )
        body = resp.json()
        assert body["success"] is False
        assert "not found" in body["error"]


class TestPurchaseOrderClose:
    def test_close_issued_po(self, client: TestClient) -> None:
        po_id = _issued_po_id(client)

        resp = client.post(
            f"/api/v1/procurement/purchase-orders/{po_id}/close",
            json={"user_id": "user-1"},
        )
        body = resp.json()
        assert body["success"] is True
        assert body["data"]["status"] == "closed"

        detail = client.get(f"/api/v1/procurement/purchase-orders/{po_id}")
        assert detail.json()["data"]["status"] == "closed"

    def test_close_draft_denied(self, client: TestClient) -> None:
        po_id = _create_po_id(client)

        resp = client.post(
            f"/api/v1/procurement/purchase-orders/{po_id}/close",
            json={"user_id": "user-1"},
        )
        body = resp.json()
        assert body["success"] is False
        assert "cannot be closed" in body["error"]


class TestPurchaseOrderWorkflow:
    def test_create_starts_workflow_waiting_at_issue(self, client: TestClient) -> None:
        created = _create_po(client)
        workflow_id = created["data"]["workflow_instance_id"]
        assert workflow_id != ""

        instance = routes._workflow_engine.get_instance(workflow_id)  # type: ignore[attr-defined]
        assert instance is not None
        assert instance.is_waiting
        assert instance.current_step == "issue_po"

    def test_workflow_endpoint_after_create(self, client: TestClient) -> None:
        po_id = _create_po_id(client)
        resp = client.get(f"/api/v1/procurement/purchase-orders/{po_id}/workflow")
        body = resp.json()
        assert body["success"] is True
        assert body["data"]["status"] == "waiting"
        assert body["data"]["current_step"] == "issue_po"
        assert body["data"]["step_count"] == 1

    def test_workflow_endpoint_after_issue_approval(self, client: TestClient) -> None:
        po_id = _issued_po_id(client)
        resp = client.get(f"/api/v1/procurement/purchase-orders/{po_id}/workflow")
        body = resp.json()
        assert body["success"] is True
        assert body["data"]["status"] == "running"
        assert body["data"]["current_step"] == "close_po"

    def test_workflow_endpoint_after_close(self, client: TestClient) -> None:
        po_id = _issued_po_id(client)
        close = client.post(
            f"/api/v1/procurement/purchase-orders/{po_id}/close",
            json={"user_id": "user-1"},
        )
        assert close.json()["success"] is True

        resp = client.get(f"/api/v1/procurement/purchase-orders/{po_id}/workflow")
        body = resp.json()
        assert body["success"] is True
        assert body["data"]["status"] == "completed"

    def test_workflow_endpoint_unknown_po(self, client: TestClient) -> None:
        resp = client.get("/api/v1/procurement/purchase-orders/missing/workflow")
        body = resp.json()
        assert body["success"] is False
        assert "No workflow instance" in body["error"]


class TestPurchaseOrderAudit:
    def test_create_records_audit(self, client: TestClient) -> None:
        created = _create_po(client)
        po_id = created["data"]["po_id"]
        audit = routes._audit_service  # type: ignore[attr-defined]
        assert audit is not None
        completed = audit.query(
            action="procurement.purchase_order.create.execution.completed",
            success_only=True,
        )
        assert len(completed) == 1
        assert completed[0].resource_id == po_id

    def test_issue_records_audit_after_approval(self, client: TestClient) -> None:
        po_id = _issued_po_id(client)
        audit = routes._audit_service  # type: ignore[attr-defined]
        assert audit is not None
        completed = audit.query(
            action="procurement.purchase_order.issue.execution.completed",
            success_only=True,
        )
        assert len(completed) == 1
        assert completed[0].resource_id == po_id

    def test_close_records_audit(self, client: TestClient) -> None:
        po_id = _issued_po_id(client)
        close = client.post(
            f"/api/v1/procurement/purchase-orders/{po_id}/close",
            json={"user_id": "user-1"},
        )
        assert close.json()["success"] is True
        audit = routes._audit_service  # type: ignore[attr-defined]
        assert audit is not None
        completed = audit.query(
            action="procurement.purchase_order.close.execution.completed",
            success_only=True,
        )
        assert len(completed) == 1
        assert completed[0].resource_id == po_id

    def test_cancel_records_audit(self, client: TestClient) -> None:
        po_id = _create_po_id(client)
        cancel = client.post(
            f"/api/v1/procurement/purchase-orders/{po_id}/cancel",
            json={"reason": "backlog", "user_id": "user-1"},
        )
        assert cancel.json()["success"] is True
        audit = routes._audit_service  # type: ignore[attr-defined]
        assert audit is not None
        completed = audit.query(
            action="procurement.purchase_order.cancel.execution.completed",
            success_only=True,
        )
        assert len(completed) == 1
        assert completed[0].resource_id == po_id


class TestPurchaseOrderLifecycle:
    def test_full_lifecycle_through_pipeline(self, client: TestClient) -> None:
        po_id = _create_po_id(client)
        assert client.get(f"/api/v1/procurement/purchase-orders/{po_id}").json()["data"][
            "status"
        ] == "draft"

        issue = client.post(
            f"/api/v1/procurement/purchase-orders/{po_id}/issue",
            json={"user_id": "user-1"},
        )
        assert issue.json()["status"] == "requires_approval"
        approval_id = issue.json()["approval_request_id"]

        decision = client.post(
            f"/api/v1/procurement/approval/{approval_id}/decide",
            json={"decision": "approve", "approver_id": "proc-mgr-1"},
        )
        assert decision.json()["data"]["execution"]["success"] is True
        assert client.get(f"/api/v1/procurement/purchase-orders/{po_id}").json()["data"][
            "status"
        ] == "issued"

        close = client.post(
            f"/api/v1/procurement/purchase-orders/{po_id}/close",
            json={"user_id": "user-1"},
        )
        assert close.json()["success"] is True
        assert close.json()["data"]["status"] == "closed"

        workflow = client.get(f"/api/v1/procurement/purchase-orders/{po_id}/workflow")
        assert workflow.json()["data"]["status"] == "completed"
