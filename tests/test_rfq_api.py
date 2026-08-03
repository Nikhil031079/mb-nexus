"""Tests for RFQ API endpoints (Sprint 4.1 M3 Phase 4).

All nine RFQ endpoints are exposed through the standard intent pipeline:
Intent → Validation → Policy → Approval (when required) → Execution.
The award endpoint always routes through the procurement manager
approval chain regardless of the policy outcome.
"""

from __future__ import annotations

from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient

from app.capabilities.procurement.api import routes
from app.capabilities.procurement.domain.entities import (
    PurchaseRequisition,
    PurchaseRequisitionStatus,
    Supplier,
    SupplierStatus,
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


ISSUE_DATE = (date.today() + timedelta(days=5)).isoformat()
CLOSING_DATE = (date.today() + timedelta(days=10)).isoformat()


def _seed_approved_requisition() -> str:
    """Seed an approved purchase requisition for RFQ policy validation."""
    svc = routes.get_service()
    requisition = PurchaseRequisition(
        pr_number="PR-APPROVED-1",
        requestor_id="user-1",
        department_id="dept-1",
        warehouse_id="wh-1",
        status=PurchaseRequisitionStatus.APPROVED,
    )
    svc.requisition_repo._repo._entities[requisition.id] = requisition  # type: ignore[attr-defined]
    return requisition.id


def _seed_requisition(status: PurchaseRequisitionStatus) -> str:
    """Seed a purchase requisition with the given status."""
    svc = routes.get_service()
    requisition = PurchaseRequisition(
        pr_number=f"PR-{status.value.upper()}",
        requestor_id="user-1",
        department_id="dept-1",
        warehouse_id="wh-1",
        status=status,
    )
    svc.requisition_repo._repo._entities[requisition.id] = requisition  # type: ignore[attr-defined]
    return requisition.id


def _seed_suppliers(*statuses: SupplierStatus) -> list[str]:
    """Seed suppliers with the given statuses, returning their IDs."""
    svc = routes.get_service()
    ids: list[str] = []
    for index, status in enumerate(statuses):
        supplier = Supplier(
            company_name=f"Supplier {index}",
            status=status,
            id=f"sup-{index}",
        )
        svc.supplier_repo._repo._entities[supplier.id] = supplier  # type: ignore[attr-defined]
        ids.append(supplier.id)
    return ids


def _rfq_request(req_id: str, **overrides: object) -> dict:
    body: dict = {
        "purchase_requisition_id": req_id,
        "title": "Widget RFQ",
        "description": "Request for widget quotes",
        "issue_date": ISSUE_DATE,
        "closing_date": CLOSING_DATE,
        "currency": "USD",
        "remarks": "",
        "items": [
            {
                "product_id": "prod-1",
                "description": "Widget",
                "quantity": 5,
                "unit": "ea",
                "estimated_price": 10.0,
            }
        ],
        "user_id": "user-1",
    }
    body.update(overrides)
    return body


def _create_rfq(client: TestClient, **overrides: object) -> dict:
    """Create an RFQ and return the response body."""
    requisition_id = _seed_approved_requisition()
    return client.post(
        "/api/v1/procurement/rfqs",
        json=_rfq_request(requisition_id, **overrides),
    ).json()


def _issued_rfq(client: TestClient, supplier_id: str) -> str:
    """Create and issue an RFQ, returning its ID."""
    created = _create_rfq(client)
    assert created["success"] is True
    rfq_id = created["data"]["rfq_id"]
    issue = client.post(
        f"/api/v1/procurement/rfqs/{rfq_id}/issue",
        json={"supplier_ids": [supplier_id], "user_id": "user-1"},
    )
    assert issue.json()["success"] is True
    return rfq_id


class TestRFQCreate:
    def test_create_draft(self, client: TestClient) -> None:
        body = _create_rfq(client)
        assert body["success"] is True
        data = body["data"]
        assert data["status"] == "draft"
        assert data["rfq_number"].startswith("RFQ-")
        assert body["intent_id"] != ""

    def test_create_intent_completes_through_pipeline(self, client: TestClient) -> None:
        body = _create_rfq(client)
        assert body["success"] is True
        intent = routes._intent_repo._intents[body["intent_id"]]  # type: ignore[attr-defined]
        assert intent.status == IntentStatus.COMPLETED

    def test_create_missing_field(self, client: TestClient) -> None:
        body = _create_rfq(client, title="")
        assert body["success"] is False
        assert "title" in body["error"]

    def test_create_unapproved_requisition_denied(self, client: TestClient) -> None:
        requisition_id = _seed_requisition(PurchaseRequisitionStatus.DRAFT)
        resp = client.post(
            "/api/v1/procurement/rfqs",
            json=_rfq_request(requisition_id),
        )
        body = resp.json()
        assert body["success"] is False
        assert "not approved" in body["error"].lower()

    def test_create_unknown_requisition_denied(self, client: TestClient) -> None:
        resp = client.post(
            "/api/v1/procurement/rfqs",
            json=_rfq_request("missing"),
        )
        body = resp.json()
        assert body["success"] is False
        assert "does not exist" in body["error"]

    def test_create_past_closing_date_denied(self, client: TestClient) -> None:
        past = (date.today() - timedelta(days=1)).isoformat()
        body = _create_rfq(client, closing_date=past)
        assert body["success"] is False

    def test_create_empty_items_denied(self, client: TestClient) -> None:
        body = _create_rfq(client, items=[])
        assert body["success"] is False


class TestRFQListAndGet:
    def test_list_rfqs(self, client: TestClient) -> None:
        _create_rfq(client)
        resp = client.get("/api/v1/procurement/rfqs")
        assert resp.json()["success"] is True
        assert len(resp.json()["data"]) == 1
        assert resp.json()["data"][0]["status"] == "draft"

    def test_list_by_status(self, client: TestClient) -> None:
        _create_rfq(client)
        resp = client.get("/api/v1/procurement/rfqs", params={"status": "draft"})
        assert resp.json()["success"] is True
        assert len(resp.json()["data"]) == 1

        issued = client.get("/api/v1/procurement/rfqs", params={"status": "issued"})
        assert issued.json()["success"] is True
        assert issued.json()["data"] == []

    def test_list_invalid_status(self, client: TestClient) -> None:
        resp = client.get("/api/v1/procurement/rfqs", params={"status": "bogus"})
        assert resp.json()["success"] is False

    def test_get_rfq(self, client: TestClient) -> None:
        body = _create_rfq(client)
        rfq_id = body["data"]["rfq_id"]
        resp = client.get(f"/api/v1/procurement/rfqs/{rfq_id}")
        assert resp.json()["success"] is True
        assert resp.json()["data"]["status"] == "draft"
        assert resp.json()["data"]["item_count"] == 1

    def test_get_rfq_not_found(self, client: TestClient) -> None:
        resp = client.get("/api/v1/procurement/rfqs/nonexistent")
        assert resp.json()["success"] is False


class TestRFQUpdate:
    def test_update_draft(self, client: TestClient) -> None:
        created = _create_rfq(client)
        rfq_id = created["data"]["rfq_id"]

        resp = client.put(
            f"/api/v1/procurement/rfqs/{rfq_id}",
            json={"remarks": "expedite please", "user_id": "user-1"},
        )
        assert resp.json()["success"] is True
        assert resp.json()["data"]["status"] == "draft"

        detail = client.get(f"/api/v1/procurement/rfqs/{rfq_id}")
        assert detail.json()["data"]["remarks"] == "expedite please"

    def test_update_items(self, client: TestClient) -> None:
        created = _create_rfq(client)
        rfq_id = created["data"]["rfq_id"]

        requisition_id = created["data"]["purchase_requisition_id"]
        body = _rfq_request(requisition_id)
        body["items"][0]["quantity"] = 20
        resp = client.put(f"/api/v1/procurement/rfqs/{rfq_id}", json=body)
        assert resp.json()["success"] is True

        detail = client.get(f"/api/v1/procurement/rfqs/{rfq_id}")
        assert detail.json()["data"]["total_estimated_amount"] == 200.0

    def test_update_non_draft_denied(self, client: TestClient) -> None:
        supplier_id = _seed_suppliers(SupplierStatus.ACTIVE)[0]
        rfq_id = _issued_rfq(client, supplier_id)

        resp = client.put(
            f"/api/v1/procurement/rfqs/{rfq_id}",
            json={"remarks": "too late", "user_id": "user-1"},
        )
        body = resp.json()
        assert body["success"] is False
        assert "state" in body["error"].lower()


class TestRFQIssue:
    def test_issue_rfq(self, client: TestClient) -> None:
        supplier_id = _seed_suppliers(SupplierStatus.ACTIVE)[0]
        created = _create_rfq(client)
        rfq_id = created["data"]["rfq_id"]

        resp = client.post(
            f"/api/v1/procurement/rfqs/{rfq_id}/issue",
            json={"supplier_ids": [supplier_id], "user_id": "user-1"},
        )
        body = resp.json()
        assert body["success"] is True
        assert body["data"]["status"] == "issued"

        detail = client.get(f"/api/v1/procurement/rfqs/{rfq_id}")
        assert detail.json()["data"]["status"] == "issued"

    def test_issue_no_suppliers_denied(self, client: TestClient) -> None:
        created = _create_rfq(client)
        rfq_id = created["data"]["rfq_id"]

        resp = client.post(
            f"/api/v1/procurement/rfqs/{rfq_id}/issue",
            json={"supplier_ids": [], "user_id": "user-1"},
        )
        body = resp.json()
        assert body["success"] is False
        assert "supplier" in body["error"].lower()

    def test_issue_inactive_supplier_denied(self, client: TestClient) -> None:
        supplier_id = _seed_suppliers(SupplierStatus.PENDING_APPROVAL)[0]
        created = _create_rfq(client)
        rfq_id = created["data"]["rfq_id"]

        resp = client.post(
            f"/api/v1/procurement/rfqs/{rfq_id}/issue",
            json={"supplier_ids": [supplier_id], "user_id": "user-1"},
        )
        body = resp.json()
        assert body["success"] is False
        assert "active" in body["error"].lower()


class TestRFQSupplierQuotation:
    def test_submit_quotation(self, client: TestClient) -> None:
        supplier_id = _seed_suppliers(SupplierStatus.ACTIVE)[0]
        rfq_id = _issued_rfq(client, supplier_id)

        resp = client.post(
            f"/api/v1/procurement/rfqs/{rfq_id}/supplier-quotations",
            json={"supplier_id": supplier_id, "total_amount": 40.0, "user_id": "user-1"},
        )
        body = resp.json()
        assert body["success"] is True
        assert body["data"]["quotation_number"].startswith("QTN-")
        assert body["data"]["rfq_id"] == rfq_id

    def test_submit_duplicate_quotation_denied(self, client: TestClient) -> None:
        supplier_id = _seed_suppliers(SupplierStatus.ACTIVE)[0]
        rfq_id = _issued_rfq(client, supplier_id)

        payload = {"supplier_id": supplier_id, "total_amount": 40.0, "user_id": "user-1"}
        first = client.post(
            f"/api/v1/procurement/rfqs/{rfq_id}/supplier-quotations",
            json=payload,
        )
        assert first.json()["success"] is True

        second = client.post(
            f"/api/v1/procurement/rfqs/{rfq_id}/supplier-quotations",
            json=payload,
        )
        assert second.json()["success"] is False
        assert "already" in second.json()["error"]

    def test_submit_missing_field(self, client: TestClient) -> None:
        supplier_id = _seed_suppliers(SupplierStatus.ACTIVE)[0]
        rfq_id = _issued_rfq(client, supplier_id)

        resp = client.post(
            f"/api/v1/procurement/rfqs/{rfq_id}/supplier-quotations",
            json={"user_id": "user-1"},
        )
        body = resp.json()
        assert body["success"] is False
        assert "supplier_id" in body["error"]

    def test_list_quotations(self, client: TestClient) -> None:
        supplier_id = _seed_suppliers(SupplierStatus.ACTIVE)[0]
        rfq_id = _issued_rfq(client, supplier_id)

        client.post(
            f"/api/v1/procurement/rfqs/{rfq_id}/supplier-quotations",
            json={"supplier_id": supplier_id, "total_amount": 40.0, "user_id": "user-1"},
        )
        resp = client.get(f"/api/v1/procurement/rfqs/{rfq_id}/quotations")
        assert resp.json()["success"] is True
        assert len(resp.json()["data"]) == 1
        assert resp.json()["data"][0]["supplier_id"] == supplier_id


class TestRFQClose:
    def test_close_issued_rfq(self, client: TestClient) -> None:
        supplier_id = _seed_suppliers(SupplierStatus.ACTIVE)[0]
        rfq_id = _issued_rfq(client, supplier_id)

        resp = client.post(
            f"/api/v1/procurement/rfqs/{rfq_id}/close",
            json={"user_id": "user-1"},
        )
        body = resp.json()
        assert body["success"] is True
        assert body["data"]["status"] == "closed"

        detail = client.get(f"/api/v1/procurement/rfqs/{rfq_id}")
        assert detail.json()["data"]["status"] == "closed"

    def test_close_draft_denied(self, client: TestClient) -> None:
        created = _create_rfq(client)
        rfq_id = created["data"]["rfq_id"]

        resp = client.post(
            f"/api/v1/procurement/rfqs/{rfq_id}/close",
            json={"user_id": "user-1"},
        )
        body = resp.json()
        assert body["success"] is False
        assert "state" in body["error"].lower()


class TestRFQAward:
    def test_award_requires_approval_and_approves(self, client: TestClient) -> None:
        supplier_id = _seed_suppliers(SupplierStatus.ACTIVE)[0]
        rfq_id = _issued_rfq(client, supplier_id)

        quotation = client.post(
            f"/api/v1/procurement/rfqs/{rfq_id}/supplier-quotations",
            json={"supplier_id": supplier_id, "total_amount": 40.0, "user_id": "user-1"},
        )
        quotation_id = quotation.json()["data"]["quotation_id"]

        award = client.post(
            f"/api/v1/procurement/rfqs/{rfq_id}/award",
            json={"quotation_id": quotation_id, "user_id": "user-1"},
        )
        award_body = award.json()
        assert award_body["success"] is False
        assert award_body["status"] == "requires_approval"
        approval_id = award_body["approval_request_id"]
        assert award_body["intent_id"] != ""

        status = client.get(f"/api/v1/procurement/approval/{approval_id}")
        assert status.json()["success"] is True
        assert status.json()["data"]["status"] == "pending"
        assert status.json()["data"]["required_levels"] == 1

        detail = client.get(f"/api/v1/procurement/rfqs/{rfq_id}")
        assert detail.json()["data"]["status"] == "issued"

        decision = client.post(
            f"/api/v1/procurement/approval/{approval_id}/decide",
            json={"decision": "approve", "approver_id": "proc-mgr-1"},
        )
        assert decision.json()["success"] is True
        assert decision.json()["data"]["status"] == "approved"
        assert decision.json()["data"]["execution"]["success"] is True

        final = client.get(f"/api/v1/procurement/rfqs/{rfq_id}")
        assert final.json()["data"]["status"] == "awarded"

    def test_award_reject_does_not_award(self, client: TestClient) -> None:
        supplier_id = _seed_suppliers(SupplierStatus.ACTIVE)[0]
        rfq_id = _issued_rfq(client, supplier_id)

        quotation = client.post(
            f"/api/v1/procurement/rfqs/{rfq_id}/supplier-quotations",
            json={"supplier_id": supplier_id, "total_amount": 40.0, "user_id": "user-1"},
        )
        quotation_id = quotation.json()["data"]["quotation_id"]

        award = client.post(
            f"/api/v1/procurement/rfqs/{rfq_id}/award",
            json={"quotation_id": quotation_id, "user_id": "user-1"},
        )
        approval_id = award.json()["approval_request_id"]

        decision = client.post(
            f"/api/v1/procurement/approval/{approval_id}/decide",
            json={"decision": "reject", "approver_id": "proc-mgr-1"},
        )
        assert decision.json()["data"]["status"] == "rejected"

        detail = client.get(f"/api/v1/procurement/rfqs/{rfq_id}")
        assert detail.json()["data"]["status"] == "issued"

    def test_award_missing_quotation(self, client: TestClient) -> None:
        supplier_id = _seed_suppliers(SupplierStatus.ACTIVE)[0]
        rfq_id = _issued_rfq(client, supplier_id)

        resp = client.post(
            f"/api/v1/procurement/rfqs/{rfq_id}/award",
            json={"user_id": "user-1"},
        )
        assert resp.json()["success"] is False
        assert "quotation_id" in resp.json()["error"]

    def test_award_unknown_quotation(self, client: TestClient) -> None:
        supplier_id = _seed_suppliers(SupplierStatus.ACTIVE)[0]
        rfq_id = _issued_rfq(client, supplier_id)

        resp = client.post(
            f"/api/v1/procurement/rfqs/{rfq_id}/award",
            json={"quotation_id": "missing", "user_id": "user-1"},
        )
        assert resp.json()["success"] is False
        assert "not found" in resp.json()["error"]


class TestRFQLifecycle:
    def test_full_lifecycle_through_pipeline(self, client: TestClient) -> None:
        supplier_id = _seed_suppliers(SupplierStatus.ACTIVE)[0]
        created = _create_rfq(client)
        rfq_id = created["data"]["rfq_id"]

        issue = client.post(
            f"/api/v1/procurement/rfqs/{rfq_id}/issue",
            json={"supplier_ids": [supplier_id], "user_id": "user-1"},
        )
        assert issue.json()["success"] is True

        quotation = client.post(
            f"/api/v1/procurement/rfqs/{rfq_id}/supplier-quotations",
            json={"supplier_id": supplier_id, "total_amount": 40.0, "user_id": "user-1"},
        )
        assert quotation.json()["success"] is True

        close = client.post(
            f"/api/v1/procurement/rfqs/{rfq_id}/close",
            json={"user_id": "user-1"},
        )
        assert close.json()["success"] is True
        assert close.json()["data"]["status"] == "closed"
