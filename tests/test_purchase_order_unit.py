"""Unit tests for the purchase order domain foundation (Sprint 4.1 M4 Phase 1).

Covers:
- PurchaseOrder / PurchaseOrderItem domain entities
- PurchaseOrderService (number generation, date/supplier/quotation validation,
  totals, create, issue, close, cancel)
- PurchaseOrderRepository contract (CRUD, by supplier/status, search)
- Purchase order domain events
"""

from __future__ import annotations

import re
from datetime import date, timedelta

import pytest

from app.capabilities.procurement.domain.entities import Supplier
from app.capabilities.procurement.domain.exceptions import (
    InvalidPurchaseOrderStateError,
    InvalidSupplierStateError,
    PurchaseOrderNotFoundError,
    PurchaseOrderValidationError,
    SupplierNotFoundError,
    SupplierQuotationNotFoundError,
)
from app.capabilities.procurement.domain.purchase_order import (
    PurchaseOrder,
    PurchaseOrderItem,
    PurchaseOrderStatus,
)
from app.capabilities.procurement.domain.rfq_entities import (
    SupplierQuotation,
    SupplierQuotationStatus,
)
from app.capabilities.procurement.events.purchase_order_events import (
    PurchaseOrderCancelledEvent,
    PurchaseOrderClosedEvent,
    PurchaseOrderCreatedEvent,
    PurchaseOrderIssuedEvent,
)
from app.capabilities.procurement.repositories.purchase_order_repo import (
    PurchaseOrderRepository,
)
from app.capabilities.procurement.services.purchase_order_service import (
    PurchaseOrderService,
)
from app.core.events.domain import DomainEvent

FUTURE = (date.today() + timedelta(days=10)).isoformat()
TODAY = date.today().isoformat()


def _po_item(
    product_id: str = "p1",
    description: str = "Widget",
    quantity: float = 10.0,
    unit_price: float = 5.0,
    discount: float = 0.0,
    tax: float = 0.0,
) -> PurchaseOrderItem:
    return PurchaseOrderItem(
        product_id=product_id,
        description=description,
        quantity=quantity,
        unit="ea",
        unit_price=unit_price,
        discount=discount,
        tax=tax,
    )


def _po(
    status: PurchaseOrderStatus = PurchaseOrderStatus.DRAFT,
    supplier_id: str = "sup-1",
    items: list[PurchaseOrderItem] | None = None,
    po_number: str = "PO-20260101-0001",
    **kwargs: object,
) -> PurchaseOrder:
    return PurchaseOrder(
        po_number=po_number,
        supplier_id=supplier_id,
        purchase_requisition_id=str(kwargs.get("purchase_requisition_id", "pr-1")),
        rfq_id=str(kwargs.get("rfq_id", "rfq-1")),
        quotation_id=str(kwargs.get("quotation_id", "qtn-1")),
        status=status,
        items=items if items is not None else [_po_item()],
    )


def _supplier(active: bool = True) -> Supplier:
    sup = Supplier(company_name="Acme Corp")
    if active:
        sup.activate()
    return sup


def _quotation(accepted: bool = True) -> SupplierQuotation:
    q = SupplierQuotation(
        rfq_id="rfq-1",
        supplier_id="sup-1",
        quotation_number="QTN-1",
    )
    if accepted:
        q.status = SupplierQuotationStatus.ACCEPTED
    return q


async def _draft_po() -> tuple[PurchaseOrderService, PurchaseOrder]:
    service = PurchaseOrderService()
    sup = _supplier()
    await service.supplier_repo.add(sup)
    po = await service.create_purchase_order(supplier_id=sup.id)
    return service, po


async def _issued_po() -> tuple[PurchaseOrderService, PurchaseOrder]:
    service, po = await _draft_po()
    await service.issue_purchase_order(po.id, order_date=TODAY, expected_delivery=FUTURE)
    return service, po


# ===========================================================================
# 1. Purchase order domain entities
# ===========================================================================


class TestPurchaseOrderItem:
    def test_line_total(self) -> None:
        item = _po_item(quantity=10.0, unit_price=5.0)
        assert item.line_total == 50.0

    def test_discount_tax_and_net_total(self) -> None:
        item = _po_item(quantity=10.0, unit_price=4.0, discount=10.0, tax=5.0)
        assert item.line_total == 40.0
        assert item.discount_amount == 4.0
        assert item.tax_amount == 1.8
        assert item.net_total == 37.8

    def test_no_discount_no_tax(self) -> None:
        item = _po_item(quantity=10.0, unit_price=4.0)
        assert item.discount_amount == 0.0
        assert item.tax_amount == 0.0
        assert item.net_total == 40.0

    def test_to_dict(self) -> None:
        d = _po_item(unit_price=4.0, discount=10.0, tax=5.0).to_dict()
        assert d["unit_price"] == 4.0
        assert d["discount"] == 10.0
        assert d["tax"] == 5.0
        assert d["net_total"] == 37.8
        assert d["purchase_order_id"] == ""

    def test_from_dict(self) -> None:
        item = PurchaseOrderItem.from_dict(
            {
                "product_id": "p9",
                "description": "Gadget",
                "quantity": 3,
                "unit": "box",
                "unit_price": 20.0,
                "discount": 5.0,
                "tax": 2.0,
                "remarks": "urgent",
            }
        )
        assert item.product_id == "p9"
        assert item.quantity == 3.0
        assert item.unit_price == 20.0
        assert item.remarks == "urgent"

    def test_equality_by_id(self) -> None:
        a = _po_item()
        b = _po_item()
        b.id = a.id
        assert a == b
        assert hash(a) == hash(b)


class TestPurchaseOrder:
    def test_default_status_is_draft(self) -> None:
        assert _po().status == PurchaseOrderStatus.DRAFT
        assert _po().is_draft

    def test_status_helpers(self) -> None:
        assert _po(status=PurchaseOrderStatus.ISSUED).is_issued
        assert _po(status=PurchaseOrderStatus.ACKNOWLEDGED).is_acknowledged
        assert _po(status=PurchaseOrderStatus.PARTIALLY_RECEIVED).is_partially_received
        assert _po(status=PurchaseOrderStatus.RECEIVED).is_received
        assert _po(status=PurchaseOrderStatus.CANCELLED).is_cancelled
        assert _po(status=PurchaseOrderStatus.CLOSED).is_closed

    def test_is_terminal(self) -> None:
        assert _po(status=PurchaseOrderStatus.CANCELLED).is_terminal
        assert _po(status=PurchaseOrderStatus.CLOSED).is_terminal
        assert not _po().is_terminal
        assert not _po(status=PurchaseOrderStatus.RECEIVED).is_terminal

    def test_totals_and_item_count(self) -> None:
        po = _po(
            items=[
                _po_item(product_id="p1", quantity=2, unit_price=10.0),
                _po_item(product_id="p2", quantity=1, unit_price=100.0),
            ]
        )
        assert po.subtotal == 120.0
        assert po.total_amount == 120.0
        assert po.item_count == 2

    def test_total_amount_with_discount_and_tax(self) -> None:
        po = _po(items=[_po_item(quantity=10.0, unit_price=4.0, discount=10.0, tax=5.0)])
        assert po.total_discount == 4.0
        assert po.total_tax == 1.8
        assert po.total_amount == 37.8

    def test_add_remove_set_items(self) -> None:
        po = _po(items=[_po_item()])
        added = _po_item(product_id="p2")
        po.add_item(added)
        assert added.purchase_order_id == po.id
        assert po.item_count == 2
        assert po.remove_item(added.id)
        assert po.item_count == 1
        po.set_items([_po_item(product_id="p9")])
        assert po.item_count == 1
        assert po.items[0].purchase_order_id == po.id
        assert po.items[0].product_id == "p9"

    def test_to_dict(self) -> None:
        po = _po()
        d = po.to_dict()
        assert d["po_number"] == "PO-20260101-0001"
        assert d["supplier_id"] == "sup-1"
        assert d["status"] == "draft"
        assert d["order_date"] is None
        assert len(d["items"]) == 1
        assert d["total_amount"] == 50.0

    def test_equality_by_id(self) -> None:
        a = _po()
        b = _po()
        b.id = a.id
        assert a == b


# ===========================================================================
# 2. PurchaseOrderService
# ===========================================================================


@pytest.mark.asyncio
class TestPurchaseOrderServiceNumbers:
    @pytest.fixture
    def service(self) -> PurchaseOrderService:
        return PurchaseOrderService()

    async def test_generate_po_number_format(self, service: PurchaseOrderService) -> None:
        number = await service.generate_po_number()
        assert re.fullmatch(r"PO-\d{8}-\d{4}", number)

    async def test_generate_po_number_increments(self, service: PurchaseOrderService) -> None:
        first = await service.generate_po_number()
        po = PurchaseOrder(po_number=first, supplier_id="s1")
        await service.po_repo.add(po)
        second = await service.generate_po_number()
        assert second != first
        assert re.fullmatch(r"PO-\d{8}-\d{4}", second)


class TestPurchaseOrderServiceDates:
    def test_missing_order_date_fails(self) -> None:
        with pytest.raises(PurchaseOrderValidationError):
            PurchaseOrderService().validate_order_dates(None, FUTURE)

    def test_missing_expected_delivery_fails(self) -> None:
        with pytest.raises(PurchaseOrderValidationError):
            PurchaseOrderService().validate_order_dates(TODAY, None)

    def test_delivery_before_order_date_fails(self) -> None:
        future10 = (date.today() + timedelta(days=10)).isoformat()
        future5 = (date.today() + timedelta(days=5)).isoformat()
        with pytest.raises(PurchaseOrderValidationError):
            PurchaseOrderService().validate_order_dates(future10, future5)

    def test_invalid_date_format_fails(self) -> None:
        with pytest.raises(PurchaseOrderValidationError):
            PurchaseOrderService().validate_order_dates("not-a-date", FUTURE)

    def test_valid_dates_pass(self) -> None:
        today = date.today() + timedelta(days=1)
        delivery = date.today() + timedelta(days=10)
        PurchaseOrderService().validate_order_dates(today, delivery)

    def test_same_day_order_and_delivery_pass(self) -> None:
        day = date.today() + timedelta(days=1)
        PurchaseOrderService().validate_order_dates(day, day)


@pytest.mark.asyncio
class TestPurchaseOrderServiceSupplierValidation:
    @pytest.fixture
    def service(self) -> PurchaseOrderService:
        return PurchaseOrderService()

    async def test_active_supplier_passes(self, service: PurchaseOrderService) -> None:
        sup = _supplier()
        await service.supplier_repo.add(sup)
        await service.validate_supplier(sup.id)

    async def test_missing_supplier_id_fails(self, service: PurchaseOrderService) -> None:
        with pytest.raises(PurchaseOrderValidationError):
            await service.validate_supplier("")
        with pytest.raises(PurchaseOrderValidationError):
            await service.validate_supplier("  ")

    async def test_unknown_supplier_fails(self, service: PurchaseOrderService) -> None:
        with pytest.raises(SupplierNotFoundError):
            await service.validate_supplier("missing")

    async def test_inactive_supplier_fails(self, service: PurchaseOrderService) -> None:
        sup = _supplier(active=False)
        await service.supplier_repo.add(sup)
        with pytest.raises(InvalidSupplierStateError):
            await service.validate_supplier(sup.id)


@pytest.mark.asyncio
class TestPurchaseOrderServiceQuotationValidation:
    @pytest.fixture
    def service(self) -> PurchaseOrderService:
        return PurchaseOrderService()

    async def test_accepted_quotation_passes(self, service: PurchaseOrderService) -> None:
        q = _quotation()
        await service.quotation_repo.add(q)
        await service.validate_quotation(q.id)

    async def test_missing_quotation_id_fails(self, service: PurchaseOrderService) -> None:
        with pytest.raises(PurchaseOrderValidationError):
            await service.validate_quotation("")
        with pytest.raises(PurchaseOrderValidationError):
            await service.validate_quotation("  ")

    async def test_unknown_quotation_fails(self, service: PurchaseOrderService) -> None:
        with pytest.raises(SupplierQuotationNotFoundError):
            await service.validate_quotation("missing")

    async def test_unaccepted_quotation_fails(self, service: PurchaseOrderService) -> None:
        q = _quotation(accepted=False)
        await service.quotation_repo.add(q)
        with pytest.raises(PurchaseOrderValidationError):
            await service.validate_quotation(q.id)


class TestPurchaseOrderServiceCalculations:
    def test_calculate_totals(self) -> None:
        po = _po(items=[_po_item(quantity=10.0, unit_price=4.0, discount=10.0, tax=5.0)])
        totals = PurchaseOrderService.calculate_totals(po)
        assert totals == {
            "subtotal": 40.0,
            "total_discount": 4.0,
            "total_tax": 1.8,
            "total_amount": 37.8,
        }

    def test_calculate_empty_po(self) -> None:
        totals = PurchaseOrderService.calculate_totals(_po(items=[]))
        assert totals["subtotal"] == 0.0
        assert totals["total_amount"] == 0.0


@pytest.mark.asyncio
class TestPurchaseOrderServiceCreate:
    @pytest.fixture
    def service(self) -> PurchaseOrderService:
        return PurchaseOrderService()

    async def test_create_purchase_order(self, service: PurchaseOrderService) -> None:
        sup = _supplier()
        await service.supplier_repo.add(sup)
        po = await service.create_purchase_order(supplier_id=sup.id, items=[_po_item()])
        assert po.status == PurchaseOrderStatus.DRAFT
        assert po.is_draft
        assert re.fullmatch(r"PO-\d{8}-\d{4}", po.po_number)
        assert po.supplier_id == sup.id
        assert po.item_count == 1
        assert await service.po_repo.exists(po.id)

    async def test_create_with_quotation(self, service: PurchaseOrderService) -> None:
        sup = _supplier()
        q = _quotation()
        await service.supplier_repo.add(sup)
        await service.quotation_repo.add(q)
        po = await service.create_purchase_order(
            supplier_id=sup.id,
            quotation_id=q.id,
            purchase_requisition_id="pr-1",
            rfq_id="rfq-1",
        )
        assert po.quotation_id == q.id
        assert po.rfq_id == "rfq-1"
        assert po.purchase_requisition_id == "pr-1"

    async def test_create_with_dates(self, service: PurchaseOrderService) -> None:
        sup = _supplier()
        await service.supplier_repo.add(sup)
        po = await service.create_purchase_order(
            supplier_id=sup.id,
            order_date=TODAY,
            expected_delivery=FUTURE,
        )
        assert po.order_date is not None
        assert po.expected_delivery is not None

    async def test_create_rejects_inactive_supplier(self, service: PurchaseOrderService) -> None:
        sup = _supplier(active=False)
        await service.supplier_repo.add(sup)
        with pytest.raises(InvalidSupplierStateError):
            await service.create_purchase_order(supplier_id=sup.id)

    async def test_create_rejects_unaccepted_quotation(self, service: PurchaseOrderService) -> None:
        sup = _supplier()
        q = _quotation(accepted=False)
        await service.supplier_repo.add(sup)
        await service.quotation_repo.add(q)
        with pytest.raises(PurchaseOrderValidationError):
            await service.create_purchase_order(supplier_id=sup.id, quotation_id=q.id)

    async def test_create_requires_supplier(self, service: PurchaseOrderService) -> None:
        with pytest.raises(PurchaseOrderValidationError):
            await service.create_purchase_order(supplier_id="")

    async def test_create_rejects_bad_dates(self, service: PurchaseOrderService) -> None:
        sup = _supplier()
        await service.supplier_repo.add(sup)
        with pytest.raises(PurchaseOrderValidationError):
            await service.create_purchase_order(
                supplier_id=sup.id,
                order_date=FUTURE,
                expected_delivery=TODAY,
            )


@pytest.mark.asyncio
class TestPurchaseOrderServiceIssue:
    async def test_issue_purchase_order(self) -> None:
        service, po = await _draft_po()
        issued = await service.issue_purchase_order(
            po.id,
            order_date=TODAY,
            expected_delivery=FUTURE,
        )
        assert issued.status == PurchaseOrderStatus.ISSUED
        assert issued.is_issued
        assert issued.order_date is not None
        assert issued.expected_delivery is not None

    async def test_issue_requires_dates(self) -> None:
        service, po = await _draft_po()
        with pytest.raises(PurchaseOrderValidationError):
            await service.issue_purchase_order(po.id)

    async def test_issue_non_draft_fails(self) -> None:
        service, po = await _draft_po()
        await service.issue_purchase_order(po.id, order_date=TODAY, expected_delivery=FUTURE)
        with pytest.raises(InvalidPurchaseOrderStateError):
            await service.issue_purchase_order(
                po.id,
                order_date=TODAY,
                expected_delivery=FUTURE,
            )

    async def test_issue_missing_po_fails(self) -> None:
        service, _ = await _draft_po()
        with pytest.raises(PurchaseOrderNotFoundError):
            await service.issue_purchase_order(
                "missing",
                order_date=TODAY,
                expected_delivery=FUTURE,
            )


@pytest.mark.asyncio
class TestPurchaseOrderServiceClose:
    async def test_close_issued_po(self) -> None:
        service, po = await _issued_po()
        closed = await service.close_purchase_order(po.id)
        assert closed.status == PurchaseOrderStatus.CLOSED
        assert closed.is_closed

    async def test_close_draft_fails(self) -> None:
        service, po = await _draft_po()
        with pytest.raises(InvalidPurchaseOrderStateError):
            await service.close_purchase_order(po.id)

    async def test_close_missing_po_fails(self) -> None:
        service, _ = await _issued_po()
        with pytest.raises(PurchaseOrderNotFoundError):
            await service.close_purchase_order("missing")


@pytest.mark.asyncio
class TestPurchaseOrderServiceCancel:
    @pytest.fixture
    def service(self) -> PurchaseOrderService:
        return PurchaseOrderService()

    async def test_cancel_draft(self, service: PurchaseOrderService) -> None:
        sup = _supplier()
        await service.supplier_repo.add(sup)
        po = await service.create_purchase_order(supplier_id=sup.id)
        cancelled = await service.cancel_purchase_order(po.id, reason="duplicate order")
        assert cancelled.status == PurchaseOrderStatus.CANCELLED
        assert cancelled.is_cancelled
        assert "duplicate order" in cancelled.remarks

    async def test_cancel_issued(self, service: PurchaseOrderService) -> None:
        sup = _supplier()
        await service.supplier_repo.add(sup)
        po = await service.create_purchase_order(supplier_id=sup.id)
        await service.issue_purchase_order(po.id, order_date=TODAY, expected_delivery=FUTURE)
        cancelled = await service.cancel_purchase_order(po.id)
        assert cancelled.is_cancelled

    async def test_cancel_closed_fails(self, service: PurchaseOrderService) -> None:
        sup = _supplier()
        await service.supplier_repo.add(sup)
        po = await service.create_purchase_order(supplier_id=sup.id)
        await service.issue_purchase_order(po.id, order_date=TODAY, expected_delivery=FUTURE)
        await service.close_purchase_order(po.id)
        with pytest.raises(InvalidPurchaseOrderStateError):
            await service.cancel_purchase_order(po.id)

    async def test_cancel_missing_po_fails(self, service: PurchaseOrderService) -> None:
        with pytest.raises(PurchaseOrderNotFoundError):
            await service.cancel_purchase_order("missing")


# ===========================================================================
# 3. Repository contract
# ===========================================================================


@pytest.mark.asyncio
class TestPurchaseOrderRepository:
    @pytest.fixture
    def repo(self) -> PurchaseOrderRepository:
        return PurchaseOrderRepository()

    async def test_crud(self, repo: PurchaseOrderRepository) -> None:
        po = _po()
        await repo.add(po)
        assert (await repo.get_by_id(po.id)).id == po.id
        assert await repo.exists(po.id)
        po.remarks = "Updated"
        await repo.update(po)
        assert (await repo.get_by_id(po.id)).remarks == "Updated"
        assert await repo.delete(po.id)
        assert not await repo.exists(po.id)

    async def test_get_by_po_number_and_exists(self, repo: PurchaseOrderRepository) -> None:
        po = _po(po_number="PO-00000001-0001")
        await repo.add(po)
        assert (await repo.get_by_po_number("PO-00000001-0001")).id == po.id
        assert await repo.po_number_exists("PO-00000001-0001")
        assert await repo.po_number_exists("PO-00000001-0001", exclude_id=po.id) is False

    async def test_by_supplier(self, repo: PurchaseOrderRepository) -> None:
        await repo.add(_po(supplier_id="sup-1"))
        await repo.add(_po(supplier_id="sup-2"))
        assert len(await repo.by_supplier("sup-1")) == 1
        assert len(await repo.by_supplier("sup-9")) == 0

    async def test_by_status(self, repo: PurchaseOrderRepository) -> None:
        await repo.add(_po(status=PurchaseOrderStatus.DRAFT))
        await repo.add(_po(status=PurchaseOrderStatus.ISSUED))
        await repo.add(_po(status=PurchaseOrderStatus.ISSUED))
        assert len(await repo.by_status(PurchaseOrderStatus.ISSUED)) == 2
        assert len(await repo.by_status(PurchaseOrderStatus.DRAFT)) == 1

    async def test_search_by_po_number(self, repo: PurchaseOrderRepository) -> None:
        await repo.add(_po(po_number="PO-20260101-0001"))
        await repo.add(_po(po_number="PO-20260201-0002"))
        assert len(await repo.search("PO-20260101")) == 1

    async def test_search_by_supplier_id(self, repo: PurchaseOrderRepository) -> None:
        await repo.add(_po(supplier_id="sup-1"))
        await repo.add(_po(supplier_id="sup-2"))
        assert len(await repo.search("SUP-2")) == 1

    async def test_search_by_item_description(self, repo: PurchaseOrderRepository) -> None:
        await repo.add(_po(items=[_po_item(description="Widget")]))
        await repo.add(_po(items=[_po_item(description="Gadget")]))
        assert len(await repo.search("widget")) == 1

    async def test_search_empty_query_returns_all(self, repo: PurchaseOrderRepository) -> None:
        await repo.add(_po())
        await repo.add(_po())
        assert len(await repo.search("")) == 2
        assert len(await repo.search("   ")) == 2

    async def test_list_all_and_count(self, repo: PurchaseOrderRepository) -> None:
        await repo.add(_po())
        await repo.add(_po())
        assert len(await repo.list_all()) == 2
        assert await repo.count() == 2

    async def test_get_by_id_missing_returns_none(self, repo: PurchaseOrderRepository) -> None:
        assert await repo.get_by_id("missing") is None


# ===========================================================================
# 4. Domain events
# ===========================================================================


class TestPurchaseOrderDomainEvents:
    @pytest.mark.parametrize(
        "event_class,event_type",
        [
            (PurchaseOrderCreatedEvent, "procurement.purchase_order.created"),
            (PurchaseOrderIssuedEvent, "procurement.purchase_order.issued"),
            (PurchaseOrderCancelledEvent, "procurement.purchase_order.cancelled"),
            (PurchaseOrderClosedEvent, "procurement.purchase_order.closed"),
        ],
    )
    def test_event_type(self, event_class, event_type) -> None:
        assert issubclass(event_class, DomainEvent)
        assert event_class().event_type == event_type

    def test_created_event_fields(self) -> None:
        e = PurchaseOrderCreatedEvent(
            po_id="po-1",
            po_number="PO-1",
            supplier_id="s1",
            purchase_requisition_id="pr-1",
            quotation_id="qtn-1",
            total_amount=37.8,
            status="draft",
        )
        assert e.po_number == "PO-1"
        assert e.supplier_id == "s1"
        assert e.purchase_requisition_id == "pr-1"
        assert e.total_amount == 37.8

    def test_issued_event_fields(self) -> None:
        e = PurchaseOrderIssuedEvent(
            po_id="po-1",
            po_number="PO-1",
            supplier_id="s1",
            order_date="2026-01-01",
            expected_delivery="2026-01-10",
            status="issued",
        )
        assert e.order_date == "2026-01-01"
        assert e.expected_delivery == "2026-01-10"

    def test_cancelled_event_fields(self) -> None:
        e = PurchaseOrderCancelledEvent(
            po_id="po-1",
            po_number="PO-1",
            supplier_id="s1",
            reason="duplicate order",
            status="cancelled",
        )
        assert e.reason == "duplicate order"
        assert e.status == "cancelled"

    def test_closed_event_fields(self) -> None:
        e = PurchaseOrderClosedEvent(
            po_id="po-1",
            po_number="PO-1",
            supplier_id="s1",
            status="closed",
        )
        assert e.po_id == "po-1"
        assert e.status == "closed"

    def test_events_frozen(self) -> None:
        e = PurchaseOrderCreatedEvent()
        with pytest.raises(AttributeError):
            e.po_id = "other"  # type: ignore[misc]
