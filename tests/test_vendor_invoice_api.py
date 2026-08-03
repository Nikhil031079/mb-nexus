"""Tests for Vendor Invoice REST API endpoints (Sprint 4.1 M6 Phase 4).

All vendor invoice endpoints are exposed through the standard intent
pipeline: Intent → Validation → Policy → Approval (when required) →
Execution → Audit. Paying always routes through the finance manager
approval chain (VENDOR_INVOICE_PAY_APPROVAL_CHAIN), and the vendor invoice
workflow tracks the full create → approve → pay lifecycle.
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.capabilities.procurement.api import routes
from app.capabilities.procurement.domain.entities import (
    Supplier,
    SupplierStatus,
)
from app.capabilities.procurement.domain.goods_receipt import (
    GoodsReceipt,
    GoodsReceiptItem,
    GoodsReceiptStatus,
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


def _invoice_item(po_item_id: str, **overrides: object) -> dict:
    """A serialized vendor invoice line item payload."""
    item: dict = {
        "po_item_id": po_item_id,
        "product_id": "prod-1",
        "description": "Widget",
        "quantity": 10.0,
        "unit_price": 5.0,
        "tax_rate": 10.0,
    }
    item.update(overrides)
    return item


def _seed_reference(
    grn_status: GoodsReceiptStatus = GoodsReceiptStatus.RECEIVED,
) -> tuple[str, str, str, str]:
    """Seed an active supplier, issued PO, and billable GRN; return their IDs."""
    svc = routes.get_service()
    supplier = Supplier(company_name="Acme Corp", status=SupplierStatus.ACTIVE)
    svc.supplier_repo._repo._entities[supplier.id] = supplier  # type: ignore[attr-defined]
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
    grn_item = GoodsReceiptItem(
        po_item_id=po_item.id,
        product_id="prod-1",
        description="Widget",
        quantity_ordered=10.0,
        quantity_received=10.0,
        quantity_accepted=10.0,
    )
    grn = GoodsReceipt(
        grn_number="GRN-20260101-0001",
        po_id=po.id,
        supplier_id=supplier.id,
        warehouse_id="wh-1",
        status=grn_status,
        items=[grn_item],
    )
    svc.grn_repo._repo._entities[grn.id] = grn  # type: ignore[attr-defined]
    return supplier.id, po.id, po_item.id, grn.id


def _invoice_request(**overrides: object) -> dict:
    """A valid vendor invoice creation request."""
    supplier_id, po_id, po_item_id, grn_id = _seed_reference()
    request: dict = {
        "po_id": po_id,
        "supplier_id": supplier_id,
        "grn_id": grn_id,
        "invoice_date": TODAY,
        "due_date": "2026-02-15",
        "currency": "USD",
        "discounts": 0.0,
        "remarks": "",
        "items": [_invoice_item(po_item_id)],
        "user_id": "user-1",
    }
    for key, value in overrides.items():
        request[key] = value
    return request


def _create_invoice(client: TestClient, **overrides: object) -> dict:
    """Create a vendor invoice through the API, returning the JSON body."""
    return client.post(
        "/api/v1/procurement/vendor-invoices",
        json=_invoice_request(**overrides),
    ).json()


def _create_invoice_id(client: TestClient) -> str:
    """Create a vendor invoice and return its ID."""
    created = _create_invoice(client)
    assert created["success"] is True
    return created["data"]["invoice_id"]


def _approve_invoice(client: TestClient, invoice_id: str) -> dict:
    """Approve a vendor invoice, returning the JSON body."""
    return client.post(
        f"/api/v1/procurement/vendor-invoices/{invoice_id}/approve",
        json={"user_id": "user-1"},
    ).json()


def _approved_invoice_id(client: TestClient) -> str:
    """Create and approve a vendor invoice, returning its ID."""
    invoice_id = _create_invoice_id(client)
    approve = _approve_invoice(client, invoice_id)
    assert approve["success"] is True
    assert approve["data"]["status"] == "approved"
    return invoice_id


def _pay_invoice(client: TestClient, invoice_id: str) -> dict:
    """Request paying a vendor invoice, returning the JSON body."""
    return client.post(
        f"/api/v1/procurement/vendor-invoices/{invoice_id}/pay",
        json={"user_id": "user-1"},
    ).json()


def _paid_invoice_id(client: TestClient) -> str:
    """Create, approve, and pay (approve) a vendor invoice, returning its ID."""
    invoice_id = _approved_invoice_id(client)

    pay = _pay_invoice(client, invoice_id)
    assert pay["success"] is False
    assert pay["status"] == "requires_approval"
    approval_id = pay["approval_request_id"]

    decision = client.post(
        f"/api/v1/procurement/approval/{approval_id}/decide",
        json={"decision": "approve", "approver_id": "fin-mgr-1"},
    )
    assert decision.json()["success"] is True
    assert decision.json()["data"]["execution"]["success"] is True
    return invoice_id


class TestVendorInvoiceCreate:
    def test_create_draft(self, client: TestClient) -> None:
        body = _create_invoice(client)
        assert body["success"] is True
        data = body["data"]
        assert data["status"] == "draft"
        assert data["invoice_number"].startswith("INV-")
        assert body["intent_id"] != ""
        assert data["workflow_instance_id"] != ""
        assert data["workflow_status"] == "running"

    def test_create_intent_completes_through_pipeline(self, client: TestClient) -> None:
        body = _create_invoice(client)
        assert body["success"] is True
        intent = routes._intent_repo._intents[body["intent_id"]]  # type: ignore[attr-defined]
        assert intent.status == IntentStatus.COMPLETED

    def test_create_missing_po(self, client: TestClient) -> None:
        body = _create_invoice(client, po_id="")
        assert body["success"] is False
        assert "po_id" in body["error"]

    def test_create_missing_grn(self, client: TestClient) -> None:
        body = _create_invoice(client, grn_id="")
        assert body["success"] is False
        assert "grn_id" in body["error"]

    def test_create_empty_items_denied(self, client: TestClient) -> None:
        body = _create_invoice(client, items=[])
        assert body["success"] is False
        assert "items" in body["error"]

    def test_create_unknown_po_denied(self, client: TestClient) -> None:
        body = _create_invoice(client, po_id="missing")
        assert body["success"] is False
        assert "Purchase order" in body["error"]

    def test_create_unknown_supplier_denied(self, client: TestClient) -> None:
        body = _create_invoice(client, supplier_id="missing")
        assert body["success"] is False
        assert "Supplier" in body["error"]

    def test_create_unknown_grn_denied(self, client: TestClient) -> None:
        body = _create_invoice(client, grn_id="missing")
        assert body["success"] is False
        assert "Goods receipt" in body["error"]

    def test_create_draft_grn_denied(self, client: TestClient) -> None:
        supplier_id, po_id, _, _ = _seed_reference()
        svc = routes.get_service()
        draft_grn = GoodsReceipt(
            grn_number="GRN-DRAFT-0001",
            po_id=po_id,
            supplier_id=supplier_id,
            status=GoodsReceiptStatus.DRAFT,
        )
        svc.grn_repo._repo._entities[draft_grn.id] = draft_grn  # type: ignore[attr-defined]
        body = _create_invoice(client, grn_id=draft_grn.id)
        assert body["success"] is False
        assert "must be received or completed" in body["error"]


class TestVendorInvoiceListAndGet:
    def test_list_vendor_invoices(self, client: TestClient) -> None:
        _create_invoice_id(client)
        resp = client.get("/api/v1/procurement/vendor-invoices")
        body = resp.json()
        assert body["success"] is True
        assert len(body["data"]) == 1
        assert body["data"][0]["status"] == "draft"

    def test_list_by_status(self, client: TestClient) -> None:
        _create_invoice_id(client)
        resp = client.get(
            "/api/v1/procurement/vendor-invoices",
            params={"status": "draft"},
        )
        assert resp.json()["success"] is True
        assert len(resp.json()["data"]) == 1

        paid = client.get(
            "/api/v1/procurement/vendor-invoices",
            params={"status": "paid"},
        )
        assert paid.json()["success"] is True
        assert paid.json()["data"] == []

    def test_list_invalid_status(self, client: TestClient) -> None:
        resp = client.get(
            "/api/v1/procurement/vendor-invoices",
            params={"status": "bogus"},
        )
        assert resp.json()["success"] is False

    def test_get_vendor_invoice(self, client: TestClient) -> None:
        invoice_id = _create_invoice_id(client)
        resp = client.get(f"/api/v1/procurement/vendor-invoices/{invoice_id}")
        body = resp.json()
        assert body["success"] is True
        assert body["data"]["status"] == "draft"
        assert body["data"]["item_count"] == 1
        assert body["data"]["subtotal"] == 50.0
        assert body["data"]["tax"] == 5.0
        assert body["data"]["total"] == 55.0

    def test_get_vendor_invoice_not_found(self, client: TestClient) -> None:
        resp = client.get("/api/v1/procurement/vendor-invoices/nonexistent")
        assert resp.json()["success"] is False
        assert "not found" in resp.json()["error"]


class TestVendorInvoiceApprove:
    def test_approve_draft(self, client: TestClient) -> None:
        invoice_id = _create_invoice_id(client)
        approve = _approve_invoice(client, invoice_id)
        assert approve["success"] is True
        assert approve["data"]["status"] == "approved"

        detail = client.get(f"/api/v1/procurement/vendor-invoices/{invoice_id}")
        assert detail.json()["data"]["status"] == "approved"

    def test_approve_twice_denied(self, client: TestClient) -> None:
        invoice_id = _approved_invoice_id(client)
        approve = _approve_invoice(client, invoice_id)
        assert approve["success"] is False
        assert "cannot be modified" in approve["error"]

    def test_approve_unknown_invoice(self, client: TestClient) -> None:
        resp = client.post(
            "/api/v1/procurement/vendor-invoices/missing/approve",
            json={"user_id": "user-1"},
        )
        body = resp.json()
        assert body["success"] is False
        assert "not found" in body["error"]

    def test_pay_before_approve_denied(self, client: TestClient) -> None:
        invoice_id = _create_invoice_id(client)
        pay = _pay_invoice(client, invoice_id)
        assert pay["success"] is False
        assert "cannot be modified" in pay["error"]


class TestVendorInvoicePay:
    def test_pay_requires_approval_and_approves(self, client: TestClient) -> None:
        invoice_id = _approved_invoice_id(client)

        pay = _pay_invoice(client, invoice_id)
        assert pay["success"] is False
        assert pay["status"] == "requires_approval"
        approval_id = pay["approval_request_id"]
        assert pay["intent_id"] != ""

        status = client.get(f"/api/v1/procurement/approval/{approval_id}")
        assert status.json()["success"] is True
        assert status.json()["data"]["status"] == "pending"
        assert status.json()["data"]["required_levels"] == 1

        decision = client.post(
            f"/api/v1/procurement/approval/{approval_id}/decide",
            json={"decision": "approve", "approver_id": "fin-mgr-1"},
        )
        assert decision.json()["success"] is True
        assert decision.json()["data"]["status"] == "approved"
        assert decision.json()["data"]["execution"]["success"] is True

        detail = client.get(f"/api/v1/procurement/vendor-invoices/{invoice_id}")
        assert detail.json()["data"]["status"] == "paid"

    def test_pay_reject_does_not_pay(self, client: TestClient) -> None:
        invoice_id = _approved_invoice_id(client)

        pay = _pay_invoice(client, invoice_id)
        approval_id = pay["approval_request_id"]

        decision = client.post(
            f"/api/v1/procurement/approval/{approval_id}/decide",
            json={"decision": "reject", "approver_id": "fin-mgr-1"},
        )
        assert decision.json()["data"]["status"] == "rejected"

        detail = client.get(f"/api/v1/procurement/vendor-invoices/{invoice_id}")
        assert detail.json()["data"]["status"] == "approved"

    def test_pay_unknown_invoice(self, client: TestClient) -> None:
        resp = client.post(
            "/api/v1/procurement/vendor-invoices/missing/pay",
            json={"user_id": "user-1"},
        )
        body = resp.json()
        assert body["success"] is False
        assert "not found" in body["error"]

    def test_pay_twice_denied(self, client: TestClient) -> None:
        invoice_id = _paid_invoice_id(client)
        pay = _pay_invoice(client, invoice_id)
        assert pay["success"] is False
        assert "cannot be modified" in pay["error"]


class TestVendorInvoiceCancel:
    def test_cancel_draft(self, client: TestClient) -> None:
        invoice_id = _create_invoice_id(client)
        cancel = client.post(
            f"/api/v1/procurement/vendor-invoices/{invoice_id}/cancel",
            json={"reason": "wrong invoice", "user_id": "user-1"},
        )
        body = cancel.json()
        assert body["success"] is True
        assert body["data"]["status"] == "cancelled"

    def test_cancel_approved(self, client: TestClient) -> None:
        invoice_id = _approved_invoice_id(client)
        cancel = client.post(
            f"/api/v1/procurement/vendor-invoices/{invoice_id}/cancel",
            json={"reason": "dispute", "user_id": "user-1"},
        )
        body = cancel.json()
        assert body["success"] is True
        assert body["data"]["status"] == "cancelled"

    def test_cancel_paid_denied(self, client: TestClient) -> None:
        invoice_id = _paid_invoice_id(client)
        cancel = client.post(
            f"/api/v1/procurement/vendor-invoices/{invoice_id}/cancel",
            json={"reason": "late", "user_id": "user-1"},
        )
        body = cancel.json()
        assert body["success"] is False
        assert "cannot be modified" in body["error"]

    def test_cancel_unknown_invoice(self, client: TestClient) -> None:
        resp = client.post(
            "/api/v1/procurement/vendor-invoices/missing/cancel",
            json={"reason": "oops", "user_id": "user-1"},
        )
        body = resp.json()
        assert body["success"] is False
        assert "not found" in body["error"]


class TestVendorInvoiceWorkflow:
    def test_create_starts_workflow_running_at_approve(self, client: TestClient) -> None:
        created = _create_invoice(client)
        workflow_id = created["data"]["workflow_instance_id"]
        assert workflow_id != ""

        instance = routes._workflow_engine.get_instance(workflow_id)  # type: ignore[attr-defined]
        assert instance is not None
        assert instance.is_running
        assert instance.current_step == "approve_invoice"

    def test_workflow_endpoint_after_create(self, client: TestClient) -> None:
        invoice_id = _create_invoice_id(client)
        resp = client.get(f"/api/v1/procurement/vendor-invoices/{invoice_id}/workflow")
        body = resp.json()
        assert body["success"] is True
        assert body["data"]["status"] == "running"
        assert body["data"]["current_step"] == "approve_invoice"
        assert body["data"]["step_count"] == 1

    def test_workflow_endpoint_after_approve(self, client: TestClient) -> None:
        invoice_id = _approved_invoice_id(client)
        resp = client.get(f"/api/v1/procurement/vendor-invoices/{invoice_id}/workflow")
        body = resp.json()
        assert body["success"] is True
        assert body["data"]["status"] == "waiting"
        assert body["data"]["current_step"] == "pay_invoice"

    def test_workflow_endpoint_after_pay_approval(self, client: TestClient) -> None:
        invoice_id = _paid_invoice_id(client)
        resp = client.get(f"/api/v1/procurement/vendor-invoices/{invoice_id}/workflow")
        body = resp.json()
        assert body["success"] is True
        assert body["data"]["status"] == "completed"

    def test_workflow_endpoint_unknown_invoice(self, client: TestClient) -> None:
        resp = client.get("/api/v1/procurement/vendor-invoices/missing/workflow")
        body = resp.json()
        assert body["success"] is False
        assert "No workflow instance" in body["error"]


class TestVendorInvoiceAudit:
    def test_create_records_audit(self, client: TestClient) -> None:
        created = _create_invoice(client)
        invoice_id = created["data"]["invoice_id"]
        audit = routes._audit_service  # type: ignore[attr-defined]
        assert audit is not None
        completed = audit.query(
            action="procurement.vendor_invoice.create.execution.completed",
            success_only=True,
        )
        assert len(completed) == 1
        assert completed[0].resource_id == invoice_id

    def test_approve_records_audit(self, client: TestClient) -> None:
        invoice_id = _approved_invoice_id(client)
        audit = routes._audit_service  # type: ignore[attr-defined]
        assert audit is not None
        completed = audit.query(
            action="procurement.vendor_invoice.approve.execution.completed",
            success_only=True,
        )
        assert len(completed) == 1
        assert completed[0].resource_id == invoice_id

    def test_pay_records_audit_after_approval(self, client: TestClient) -> None:
        invoice_id = _paid_invoice_id(client)
        audit = routes._audit_service  # type: ignore[attr-defined]
        assert audit is not None
        completed = audit.query(
            action="procurement.vendor_invoice.pay.execution.completed",
            success_only=True,
        )
        assert len(completed) == 1
        assert completed[0].resource_id == invoice_id

    def test_cancel_records_audit(self, client: TestClient) -> None:
        invoice_id = _create_invoice_id(client)
        cancel = client.post(
            f"/api/v1/procurement/vendor-invoices/{invoice_id}/cancel",
            json={"reason": "backlog", "user_id": "user-1"},
        )
        assert cancel.json()["success"] is True
        audit = routes._audit_service  # type: ignore[attr-defined]
        assert audit is not None
        completed = audit.query(
            action="procurement.vendor_invoice.cancel.execution.completed",
            success_only=True,
        )
        assert len(completed) == 1
        assert completed[0].resource_id == invoice_id


class TestVendorInvoicePermissions:
    def test_list_permissions_includes_vendor_invoice_approve(
        self, client: TestClient
    ) -> None:
        resp = client.get("/api/v1/procurement/permissions")
        assert resp.status_code == 200
        permissions = resp.json()["data"]
        assert {
            "resource": "procurement.vendor_invoice",
            "action": "approve",
        } in permissions


class TestVendorInvoiceLifecycle:
    def test_full_lifecycle_through_pipeline(self, client: TestClient) -> None:
        invoice_id = _create_invoice_id(client)
        assert client.get(f"/api/v1/procurement/vendor-invoices/{invoice_id}").json()[
            "data"
        ]["status"] == "draft"

        approve = _approve_invoice(client, invoice_id)
        assert approve["success"] is True
        assert approve["data"]["status"] == "approved"

        pay = _pay_invoice(client, invoice_id)
        assert pay["status"] == "requires_approval"
        approval_id = pay["approval_request_id"]

        decision = client.post(
            f"/api/v1/procurement/approval/{approval_id}/decide",
            json={"decision": "approve", "approver_id": "fin-mgr-1"},
        )
        assert decision.json()["data"]["execution"]["success"] is True
        assert client.get(f"/api/v1/procurement/vendor-invoices/{invoice_id}").json()[
            "data"
        ]["status"] == "paid"

        workflow = client.get(f"/api/v1/procurement/vendor-invoices/{invoice_id}/workflow")
        assert workflow.json()["data"]["status"] == "completed"
