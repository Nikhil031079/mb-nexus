"""Unit tests for the goods receipt domain foundation (Sprint 4.1 M5 Phase 1).

Covers:
- GoodsReceipt / GoodsReceiptItem domain entities
- GoodsReceiptService (number generation, date/PO/supplier/warehouse/item
  validation, lifecycle StateMachine, create, receive, complete, cancel)
- GoodsReceiptRepository contract (CRUD, by PO/supplier/status, search)
- Goods receipt domain events
"""

from __future__ import annotations

import re
from datetime import date, timedelta

import pytest

from app.capabilities.procurement.domain.entities import Supplier, Warehouse
from app.capabilities.procurement.domain.exceptions import (
    GoodsReceiptNotFoundError,
    GoodsReceiptValidationError,
    InvalidGoodsReceiptStateError,
    InvalidPurchaseOrderStateError,
    InvalidSupplierStateError,
    PurchaseOrderNotFoundError,
    SupplierNotFoundError,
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
from app.capabilities.procurement.events.goods_receipt_events import (
    GoodsReceiptCancelledEvent,
    GoodsReceiptCompletedEvent,
    GoodsReceiptCreatedEvent,
    GoodsReceiptReceivedEvent,
)
from app.capabilities.procurement.repositories.goods_receipt_repo import (
    GoodsReceiptRepository,
)
from app.capabilities.procurement.services.goods_receipt_service import (
    GoodsReceiptService,
    build_goods_receipt_lifecycle,
)
from app.core.events.domain import DomainEvent
from app.core.lifecycle.state_machine import StateMachine

TODAY = date.today().isoformat()
FUTURE = (date.today() + timedelta(days=10)).isoformat()


def _grn_item(
    po_item_id: str = "po-item-1",
    product_id: str = "p1",
    description: str = "Widget",
    quantity_ordered: float = 10.0,
    quantity_received: float = 10.0,
    quantity_accepted: float = 10.0,
    quantity_rejected: float = 0.0,
    unit: str = "ea",
    remarks: str = "",
) -> GoodsReceiptItem:
    return GoodsReceiptItem(
        po_item_id=po_item_id,
        product_id=product_id,
        description=description,
        quantity_ordered=quantity_ordered,
        quantity_received=quantity_received,
        quantity_accepted=quantity_accepted,
        quantity_rejected=quantity_rejected,
        unit=unit,
        remarks=remarks,
    )


def _grn(
    status: GoodsReceiptStatus = GoodsReceiptStatus.DRAFT,
    po_id: str = "po-1",
    supplier_id: str = "sup-1",
    warehouse_id: str = "wh-1",
    grn_number: str = "GRN-20260101-0001",
    items: list[GoodsReceiptItem] | None = None,
    received_date: date | None = None,
    **kwargs: object,
) -> GoodsReceipt:
    return GoodsReceipt(
        grn_number=grn_number,
        po_id=po_id,
        supplier_id=supplier_id,
        warehouse_id=warehouse_id,
        received_date=received_date or date.today(),
        status=status,
        remarks=str(kwargs.get("remarks", "")),
        items=items if items is not None else [_grn_item()],
    )


def _supplier(active: bool = True) -> Supplier:
    sup = Supplier(company_name="Acme Corp")
    if active:
        sup.activate()
    return sup


def _warehouse(active: bool = True) -> Warehouse:
    wh = Warehouse(name="Main Warehouse", code="MAIN", id="wh-1")
    if not active:
        wh.is_active = False
    return wh


def _po(
    status: PurchaseOrderStatus = PurchaseOrderStatus.ISSUED,
    supplier_id: str = "sup-1",
    items: list[PurchaseOrderItem] | None = None,
    po_number: str = "PO-20260101-0001",
) -> PurchaseOrder:
    return PurchaseOrder(
        po_number=po_number,
        supplier_id=supplier_id,
        purchase_requisition_id="pr-1",
        rfq_id="rfq-1",
        quotation_id="qtn-1",
        status=status,
        items=items if items is not None else [_po_item()],
    )


def _po_item(
    product_id: str = "p1",
    description: str = "Widget",
    quantity: float = 10.0,
    unit_price: float = 5.0,
) -> PurchaseOrderItem:
    return PurchaseOrderItem(
        product_id=product_id,
        description=description,
        quantity=quantity,
        unit="ea",
        unit_price=unit_price,
    )


async def _service_env() -> tuple[
    GoodsReceiptService,
    Supplier,
    Warehouse,
    PurchaseOrder,
    PurchaseOrderItem,
]:
    """Build a service pre-seeded with an active supplier, warehouse, and issued PO."""
    service = GoodsReceiptService()
    sup = _supplier()
    await service.supplier_repo.add(sup)
    wh = _warehouse()
    await service.warehouse_repo.add(wh)
    po_item = _po_item()
    po = _po(supplier_id=sup.id, items=[po_item])
    await service.po_repo.add(po)
    return service, sup, wh, po, po_item


async def _draft_grn(service: GoodsReceiptService, po: PurchaseOrder) -> GoodsReceipt:
    """Create a draft goods receipt against the issued PO via the service."""
    return await service.create_goods_receipt(
        po_id=po.id,
        supplier_id=po.supplier_id,
        warehouse_id="wh-1",
        received_date=TODAY,
        items=[_grn_item(po_item_id=po.items[0].id, product_id=po.items[0].product_id)],
    )


# ===========================================================================
# 1. Goods receipt domain entities
# ===========================================================================


class TestGoodsReceiptItem:
    def test_fully_received(self) -> None:
        item = _grn_item(quantity_ordered=10.0, quantity_received=10.0)
        assert item.is_fully_received
        assert not item.is_partially_received

    def test_partially_received(self) -> None:
        item = _grn_item(quantity_ordered=10.0, quantity_received=4.0)
        assert item.is_partially_received
        assert not item.is_fully_received

    def test_zero_received_is_neither(self) -> None:
        item = _grn_item(quantity_ordered=10.0, quantity_received=0.0)
        assert not item.is_fully_received
        assert not item.is_partially_received

    def test_has_rejection_and_rate(self) -> None:
        item = _grn_item(quantity_received=10.0, quantity_rejected=2.0)
        assert item.has_rejection
        assert item.rejection_rate == 20.0

    def test_no_rejection(self) -> None:
        item = _grn_item(quantity_received=10.0, quantity_rejected=0.0)
        assert not item.has_rejection
        assert item.rejection_rate == 0.0

    def test_rejection_rate_without_received(self) -> None:
        item = _grn_item(quantity_received=0.0, quantity_rejected=2.0)
        assert item.rejection_rate == 0.0

    def test_to_dict(self) -> None:
        d = _grn_item(quantity_received=8.0, quantity_accepted=6.0, quantity_rejected=2.0).to_dict()
        assert d["po_item_id"] == "po-item-1"
        assert d["product_id"] == "p1"
        assert d["quantity_received"] == 8.0
        assert d["quantity_accepted"] == 6.0
        assert d["quantity_rejected"] == 2.0
        assert d["rejection_rate"] == 25.0
        assert d["goods_receipt_id"] == ""

    def test_from_dict(self) -> None:
        item = GoodsReceiptItem.from_dict(
            {
                "po_item_id": "po-item-9",
                "product_id": "p9",
                "description": "Gadget",
                "quantity_ordered": 5,
                "quantity_received": 3,
                "quantity_accepted": 3,
                "quantity_rejected": 0,
                "unit": "box",
                "remarks": "damaged carton",
            }
        )
        assert item.po_item_id == "po-item-9"
        assert item.product_id == "p9"
        assert item.quantity_received == 3.0
        assert item.unit == "box"
        assert item.remarks == "damaged carton"

    def test_equality_by_id(self) -> None:
        a = _grn_item()
        b = _grn_item()
        b.id = a.id
        assert a == b
        assert hash(a) == hash(b)


class TestGoodsReceipt:
    def test_default_status_is_draft(self) -> None:
        assert _grn().status == GoodsReceiptStatus.DRAFT
        assert _grn().is_draft

    def test_status_helpers(self) -> None:
        assert _grn(status=GoodsReceiptStatus.RECEIVED).is_received
        assert _grn(status=GoodsReceiptStatus.COMPLETED).is_completed
        assert _grn(status=GoodsReceiptStatus.CANCELLED).is_cancelled

    def test_is_terminal(self) -> None:
        assert _grn(status=GoodsReceiptStatus.COMPLETED).is_terminal
        assert _grn(status=GoodsReceiptStatus.CANCELLED).is_terminal
        assert not _grn().is_terminal
        assert not _grn(status=GoodsReceiptStatus.RECEIVED).is_terminal

    def test_totals_and_item_count(self) -> None:
        grn = _grn(
            items=[
                _grn_item(product_id="p1", quantity_received=5.0, quantity_accepted=5.0),
                _grn_item(product_id="p2", quantity_received=3.0, quantity_accepted=2.0, quantity_rejected=1.0),
            ]
        )
        assert grn.total_received == 8.0
        assert grn.total_accepted == 7.0
        assert grn.total_rejected == 1.0
        assert grn.item_count == 2

    def test_all_items_fully_received(self) -> None:
        full = _grn(items=[_grn_item(quantity_received=10.0), _grn_item(quantity_received=10.0)])
        assert full.all_items_fully_received
        partial = _grn(items=[_grn_item(quantity_received=10.0), _grn_item(quantity_received=4.0)])
        assert not partial.all_items_fully_received

    def test_all_items_fully_received_empty(self) -> None:
        assert not _grn(items=[]).all_items_fully_received

    def test_add_remove_set_items(self) -> None:
        grn = _grn(items=[_grn_item()])
        added = _grn_item(po_item_id="po-item-2", product_id="p2")
        grn.add_item(added)
        assert added.goods_receipt_id == grn.id
        assert grn.item_count == 2
        assert grn.remove_item(added.id)
        assert grn.item_count == 1
        grn.set_items([_grn_item(po_item_id="po-item-9", product_id="p9")])
        assert grn.item_count == 1
        assert grn.items[0].goods_receipt_id == grn.id
        assert grn.items[0].product_id == "p9"

    def test_to_dict(self) -> None:
        grn = _grn()
        d = grn.to_dict()
        assert d["grn_number"] == "GRN-20260101-0001"
        assert d["po_id"] == "po-1"
        assert d["supplier_id"] == "sup-1"
        assert d["warehouse_id"] == "wh-1"
        assert d["status"] == "draft"
        assert len(d["items"]) == 1
        assert d["total_received"] == 10.0

    def test_equality_by_id(self) -> None:
        a = _grn()
        b = _grn()
        b.id = a.id
        assert a == b


# ===========================================================================
# 2. GoodsReceiptService
# ===========================================================================


@pytest.mark.asyncio
class TestGoodsReceiptServiceNumbers:
    @pytest.fixture
    def service(self) -> GoodsReceiptService:
        return GoodsReceiptService()

    async def test_generate_grn_number_format(self, service: GoodsReceiptService) -> None:
        number = await service.generate_grn_number()
        assert re.fullmatch(r"GRN-\d{8}-\d{4}", number)

    async def test_generate_grn_number_increments(self, service: GoodsReceiptService) -> None:
        first = await service.generate_grn_number()
        grn = GoodsReceipt(grn_number=first, po_id="po-1")
        await service.grn_repo.add(grn)
        second = await service.generate_grn_number()
        assert second != first
        assert re.fullmatch(r"GRN-\d{8}-\d{4}", second)


class TestGoodsReceiptServiceDateValidation:
    def test_missing_date_fails(self) -> None:
        with pytest.raises(GoodsReceiptValidationError):
            GoodsReceiptService().validate_grn_date(None)
        with pytest.raises(GoodsReceiptValidationError):
            GoodsReceiptService().validate_grn_date("")

    def test_invalid_date_format_fails(self) -> None:
        with pytest.raises(GoodsReceiptValidationError):
            GoodsReceiptService().validate_grn_date("not-a-date")

    def test_valid_date_passes(self) -> None:
        GoodsReceiptService().validate_grn_date(TODAY)


@pytest.mark.asyncio
class TestGoodsReceiptServicePOValidation:
    @pytest.fixture
    def service(self) -> GoodsReceiptService:
        return GoodsReceiptService()

    async def test_issued_po_passes(self, service: GoodsReceiptService) -> None:
        po = _po()
        await service.po_repo.add(po)
        found = await service.validate_po(po.id)
        assert found.id == po.id

    async def test_acknowledged_po_passes(self, service: GoodsReceiptService) -> None:
        po = _po(status=PurchaseOrderStatus.ACKNOWLEDGED)
        await service.po_repo.add(po)
        await service.validate_po(po.id)

    async def test_missing_po_id_fails(self, service: GoodsReceiptService) -> None:
        with pytest.raises(GoodsReceiptValidationError):
            await service.validate_po("")
        with pytest.raises(GoodsReceiptValidationError):
            await service.validate_po("  ")

    async def test_unknown_po_fails(self, service: GoodsReceiptService) -> None:
        with pytest.raises(PurchaseOrderNotFoundError):
            await service.validate_po("missing")

    async def test_draft_po_fails(self, service: GoodsReceiptService) -> None:
        po = _po(status=PurchaseOrderStatus.DRAFT)
        await service.po_repo.add(po)
        with pytest.raises(InvalidPurchaseOrderStateError):
            await service.validate_po(po.id)

    async def test_cancelled_po_fails(self, service: GoodsReceiptService) -> None:
        po = _po(status=PurchaseOrderStatus.CANCELLED)
        await service.po_repo.add(po)
        with pytest.raises(InvalidPurchaseOrderStateError):
            await service.validate_po(po.id)


@pytest.mark.asyncio
class TestGoodsReceiptServiceSupplierValidation:
    @pytest.fixture
    def service(self) -> GoodsReceiptService:
        return GoodsReceiptService()

    async def test_active_supplier_passes(self, service: GoodsReceiptService) -> None:
        sup = _supplier()
        await service.supplier_repo.add(sup)
        await service.validate_supplier(sup.id)

    async def test_missing_supplier_id_fails(self, service: GoodsReceiptService) -> None:
        with pytest.raises(GoodsReceiptValidationError):
            await service.validate_supplier("")
        with pytest.raises(GoodsReceiptValidationError):
            await service.validate_supplier("  ")

    async def test_unknown_supplier_fails(self, service: GoodsReceiptService) -> None:
        with pytest.raises(SupplierNotFoundError):
            await service.validate_supplier("missing")

    async def test_inactive_supplier_fails(self, service: GoodsReceiptService) -> None:
        sup = _supplier(active=False)
        await service.supplier_repo.add(sup)
        with pytest.raises(InvalidSupplierStateError):
            await service.validate_supplier(sup.id)


@pytest.mark.asyncio
class TestGoodsReceiptServiceWarehouseValidation:
    @pytest.fixture
    def service(self) -> GoodsReceiptService:
        return GoodsReceiptService()

    async def test_active_warehouse_passes(self, service: GoodsReceiptService) -> None:
        wh = _warehouse()
        await service.warehouse_repo.add(wh)
        await service.validate_warehouse(wh.id)

    async def test_missing_warehouse_id_fails(self, service: GoodsReceiptService) -> None:
        with pytest.raises(GoodsReceiptValidationError):
            await service.validate_warehouse("")
        with pytest.raises(GoodsReceiptValidationError):
            await service.validate_warehouse("  ")

    async def test_unknown_warehouse_fails(self, service: GoodsReceiptService) -> None:
        with pytest.raises(GoodsReceiptValidationError):
            await service.validate_warehouse("missing")

    async def test_inactive_warehouse_fails(self, service: GoodsReceiptService) -> None:
        wh = _warehouse(active=False)
        await service.warehouse_repo.add(wh)
        with pytest.raises(GoodsReceiptValidationError):
            await service.validate_warehouse(wh.id)


@pytest.mark.asyncio
class TestGoodsReceiptServiceItemValidation:
    @pytest.fixture
    def service(self) -> GoodsReceiptService:
        return GoodsReceiptService()

    async def test_valid_items_pass(self, service: GoodsReceiptService) -> None:
        po_item = _po_item()
        po = _po(items=[po_item])
        await service.po_repo.add(po)
        service.validate_items([_grn_item(po_item_id=po_item.id)], po)

    async def test_partial_receipt_with_rejection_passes(
        self, service: GoodsReceiptService
    ) -> None:
        po_item = _po_item()
        po = _po(items=[po_item])
        await service.po_repo.add(po)
        service.validate_items(
            [_grn_item(po_item_id=po_item.id, quantity_received=6.0, quantity_accepted=5.0, quantity_rejected=1.0)],
            po,
        )

    async def test_empty_items_fail(self, service: GoodsReceiptService) -> None:
        po = _po()
        await service.po_repo.add(po)
        with pytest.raises(GoodsReceiptValidationError):
            service.validate_items([], po)

    async def test_missing_po_item_id_fails(self, service: GoodsReceiptService) -> None:
        po = _po()
        await service.po_repo.add(po)
        with pytest.raises(GoodsReceiptValidationError):
            service.validate_items([_grn_item(po_item_id="")], po)

    async def test_missing_product_id_fails(self, service: GoodsReceiptService) -> None:
        po_item = _po_item()
        po = _po(items=[po_item])
        await service.po_repo.add(po)
        with pytest.raises(GoodsReceiptValidationError):
            service.validate_items([_grn_item(po_item_id=po_item.id, product_id="")], po)

    async def test_zero_received_fails(self, service: GoodsReceiptService) -> None:
        po_item = _po_item()
        po = _po(items=[po_item])
        await service.po_repo.add(po)
        with pytest.raises(GoodsReceiptValidationError):
            service.validate_items(
                [_grn_item(po_item_id=po_item.id, quantity_received=0.0)], po
            )

    async def test_negative_accepted_or_rejected_fails(
        self, service: GoodsReceiptService
    ) -> None:
        po_item = _po_item()
        po = _po(items=[po_item])
        await service.po_repo.add(po)
        with pytest.raises(GoodsReceiptValidationError):
            service.validate_items(
                [_grn_item(po_item_id=po_item.id, quantity_accepted=-1.0)], po
            )
        with pytest.raises(GoodsReceiptValidationError):
            service.validate_items(
                [_grn_item(po_item_id=po_item.id, quantity_rejected=-1.0)], po
            )

    async def test_accepted_plus_rejected_exceeds_received_fails(
        self, service: GoodsReceiptService
    ) -> None:
        po_item = _po_item()
        po = _po(items=[po_item])
        await service.po_repo.add(po)
        with pytest.raises(GoodsReceiptValidationError):
            service.validate_items(
                [
                    _grn_item(
                        po_item_id=po_item.id,
                        quantity_received=5.0,
                        quantity_accepted=4.0,
                        quantity_rejected=2.0,
                    )
                ],
                po,
            )

    async def test_unknown_po_item_fails(self, service: GoodsReceiptService) -> None:
        po = _po()
        await service.po_repo.add(po)
        with pytest.raises(GoodsReceiptValidationError):
            service.validate_items([_grn_item(po_item_id="missing-item")], po)

    async def test_over_receipt_fails(self, service: GoodsReceiptService) -> None:
        po_item = _po_item(quantity=10.0)
        po = _po(items=[po_item])
        await service.po_repo.add(po)
        with pytest.raises(GoodsReceiptValidationError):
            service.validate_items(
                [_grn_item(po_item_id=po_item.id, quantity_received=11.0)], po
            )

    async def test_exact_ordered_receipt_passes(self, service: GoodsReceiptService) -> None:
        po_item = _po_item(quantity=10.0)
        po = _po(items=[po_item])
        await service.po_repo.add(po)
        service.validate_items(
            [_grn_item(po_item_id=po_item.id, quantity_received=10.0)], po
        )


class TestGoodsReceiptLifecycle:
    def test_build_lifecycle_initial_state(self) -> None:
        sm = build_goods_receipt_lifecycle()
        assert isinstance(sm, StateMachine)
        assert sm.current_state == "draft"

    def test_build_lifecycle_transitions(self) -> None:
        sm = build_goods_receipt_lifecycle()
        result = sm.transition("receive")
        assert result.success
        assert result.new_state == "received"
        result = sm.transition("complete")
        assert result.success
        assert result.new_state == "completed"
        assert sm.is_terminal()

    def test_build_lifecycle_invalid_transition(self) -> None:
        sm = build_goods_receipt_lifecycle()
        with pytest.raises(ValueError):
            sm.transition("complete")

    def test_build_lifecycle_cancel_paths(self) -> None:
        sm = build_goods_receipt_lifecycle()
        assert sm.transition("cancel").new_state == "cancelled"
        sm = build_goods_receipt_lifecycle()
        sm.transition("receive")
        assert sm.transition("cancel").new_state == "cancelled"

    def test_service_lifecycle_property(self) -> None:
        assert isinstance(GoodsReceiptService().lifecycle, StateMachine)


@pytest.mark.asyncio
class TestGoodsReceiptServiceCreate:
    async def test_create_goods_receipt(self) -> None:
        service, sup, wh, po, po_item = await _service_env()
        grn = await service.create_goods_receipt(
            po_id=po.id,
            supplier_id=sup.id,
            warehouse_id=wh.id,
            received_date=TODAY,
            items=[_grn_item(po_item_id=po_item.id, product_id=po_item.product_id)],
        )
        assert grn.status == GoodsReceiptStatus.DRAFT
        assert grn.is_draft
        assert re.fullmatch(r"GRN-\d{8}-\d{4}", grn.grn_number)
        assert grn.po_id == po.id
        assert grn.supplier_id == sup.id
        assert grn.warehouse_id == wh.id
        assert grn.received_date is not None
        assert grn.item_count == 1
        assert await service.grn_repo.exists(grn.id)

    async def test_create_rejects_draft_po(self) -> None:
        service, sup, wh, po, po_item = await _service_env()
        po.status = PurchaseOrderStatus.DRAFT
        await service.po_repo.update(po)
        with pytest.raises(InvalidPurchaseOrderStateError):
            await service.create_goods_receipt(
                po_id=po.id,
                supplier_id=sup.id,
                warehouse_id=wh.id,
                received_date=TODAY,
                items=[_grn_item(po_item_id=po_item.id)],
            )

    async def test_create_rejects_supplier_mismatch(self) -> None:
        service, sup, wh, po, po_item = await _service_env()
        other = _supplier()
        await service.supplier_repo.add(other)
        with pytest.raises(GoodsReceiptValidationError):
            await service.create_goods_receipt(
                po_id=po.id,
                supplier_id=other.id,
                warehouse_id=wh.id,
                received_date=TODAY,
                items=[_grn_item(po_item_id=po_item.id)],
            )

    async def test_create_rejects_inactive_supplier(self) -> None:
        service, sup, wh, po, po_item = await _service_env()
        sup.deactivate()
        await service.supplier_repo.update(sup)
        with pytest.raises(InvalidSupplierStateError):
            await service.create_goods_receipt(
                po_id=po.id,
                supplier_id=sup.id,
                warehouse_id=wh.id,
                received_date=TODAY,
                items=[_grn_item(po_item_id=po_item.id)],
            )

    async def test_create_rejects_inactive_warehouse(self) -> None:
        service, sup, wh, po, po_item = await _service_env()
        wh.is_active = False
        await service.warehouse_repo.update(wh)
        with pytest.raises(GoodsReceiptValidationError):
            await service.create_goods_receipt(
                po_id=po.id,
                supplier_id=sup.id,
                warehouse_id=wh.id,
                received_date=TODAY,
                items=[_grn_item(po_item_id=po_item.id)],
            )

    async def test_create_rejects_missing_date(self) -> None:
        service, sup, wh, po, po_item = await _service_env()
        with pytest.raises(GoodsReceiptValidationError):
            await service.create_goods_receipt(
                po_id=po.id,
                supplier_id=sup.id,
                warehouse_id=wh.id,
                items=[_grn_item(po_item_id=po_item.id)],
            )

    async def test_create_requires_items(self) -> None:
        service, sup, wh, po, _ = await _service_env()
        with pytest.raises(GoodsReceiptValidationError):
            await service.create_goods_receipt(
                po_id=po.id,
                supplier_id=sup.id,
                warehouse_id=wh.id,
                received_date=TODAY,
                items=[],
            )

    async def test_create_with_metadata(self) -> None:
        service, sup, wh, po, po_item = await _service_env()
        grn = await service.create_goods_receipt(
            po_id=po.id,
            supplier_id=sup.id,
            warehouse_id=wh.id,
            received_date=TODAY,
            remarks="urgent",
            items=[_grn_item(po_item_id=po_item.id)],
            metadata={"source": "dropship"},
        )
        assert grn.remarks == "urgent"
        assert grn.metadata == {"source": "dropship"}


@pytest.mark.asyncio
class TestGoodsReceiptServiceReceive:
    async def test_receive_draft_grn(self) -> None:
        service, _, _, po, _ = await _service_env()
        grn = await _draft_grn(service, po)
        received = await service.receive_goods_receipt(grn.id)
        assert received.status == GoodsReceiptStatus.RECEIVED
        assert received.is_received

    async def test_receive_non_draft_fails(self) -> None:
        service, _, _, po, _ = await _service_env()
        grn = await _draft_grn(service, po)
        await service.receive_goods_receipt(grn.id)
        with pytest.raises(InvalidGoodsReceiptStateError):
            await service.receive_goods_receipt(grn.id)

    async def test_receive_missing_grn_fails(self) -> None:
        service, _, _, _, _ = await _service_env()
        with pytest.raises(GoodsReceiptNotFoundError):
            await service.receive_goods_receipt("missing")


@pytest.mark.asyncio
class TestGoodsReceiptServiceComplete:
    async def test_complete_received_grn(self) -> None:
        service, _, _, po, _ = await _service_env()
        grn = await _draft_grn(service, po)
        await service.receive_goods_receipt(grn.id)
        completed = await service.complete_goods_receipt(grn.id)
        assert completed.status == GoodsReceiptStatus.COMPLETED
        assert completed.is_completed

    async def test_complete_draft_fails(self) -> None:
        service, _, _, po, _ = await _service_env()
        grn = await _draft_grn(service, po)
        with pytest.raises(InvalidGoodsReceiptStateError):
            await service.complete_goods_receipt(grn.id)

    async def test_complete_missing_grn_fails(self) -> None:
        service, _, _, _, _ = await _service_env()
        with pytest.raises(GoodsReceiptNotFoundError):
            await service.complete_goods_receipt("missing")


@pytest.mark.asyncio
class TestGoodsReceiptServiceCancel:
    async def test_cancel_draft(self) -> None:
        service, _, _, po, _ = await _service_env()
        grn = await _draft_grn(service, po)
        cancelled = await service.cancel_goods_receipt(grn.id, reason="wrong goods")
        assert cancelled.status == GoodsReceiptStatus.CANCELLED
        assert cancelled.is_cancelled
        assert "wrong goods" in cancelled.remarks

    async def test_cancel_received(self) -> None:
        service, _, _, po, _ = await _service_env()
        grn = await _draft_grn(service, po)
        await service.receive_goods_receipt(grn.id)
        cancelled = await service.cancel_goods_receipt(grn.id)
        assert cancelled.is_cancelled

    async def test_cancel_completed_fails(self) -> None:
        service, _, _, po, _ = await _service_env()
        grn = await _draft_grn(service, po)
        await service.receive_goods_receipt(grn.id)
        await service.complete_goods_receipt(grn.id)
        with pytest.raises(InvalidGoodsReceiptStateError):
            await service.cancel_goods_receipt(grn.id)

    async def test_cancel_missing_grn_fails(self) -> None:
        service, _, _, _, _ = await _service_env()
        with pytest.raises(GoodsReceiptNotFoundError):
            await service.cancel_goods_receipt("missing")


# ===========================================================================
# 3. Repository contract
# ===========================================================================


@pytest.mark.asyncio
class TestGoodsReceiptRepository:
    @pytest.fixture
    def repo(self) -> GoodsReceiptRepository:
        return GoodsReceiptRepository()

    async def test_crud(self, repo: GoodsReceiptRepository) -> None:
        grn = _grn()
        await repo.add(grn)
        assert (await repo.get_by_id(grn.id)).id == grn.id
        assert await repo.exists(grn.id)
        grn.remarks = "Updated"
        await repo.update(grn)
        assert (await repo.get_by_id(grn.id)).remarks == "Updated"
        assert await repo.delete(grn.id)
        assert not await repo.exists(grn.id)

    async def test_get_by_grn_number_and_exists(self, repo: GoodsReceiptRepository) -> None:
        grn = _grn(grn_number="GRN-00000001-0001")
        await repo.add(grn)
        assert (await repo.get_by_grn_number("GRN-00000001-0001")).id == grn.id
        assert await repo.grn_number_exists("GRN-00000001-0001")
        assert await repo.grn_number_exists("GRN-00000001-0001", exclude_id=grn.id) is False

    async def test_by_po(self, repo: GoodsReceiptRepository) -> None:
        await repo.add(_grn(po_id="po-1"))
        await repo.add(_grn(po_id="po-2"))
        assert len(await repo.by_po("po-1")) == 1
        assert len(await repo.by_po("po-9")) == 0

    async def test_by_supplier(self, repo: GoodsReceiptRepository) -> None:
        await repo.add(_grn(supplier_id="sup-1"))
        await repo.add(_grn(supplier_id="sup-2"))
        assert len(await repo.by_supplier("sup-1")) == 1
        assert len(await repo.by_supplier("sup-9")) == 0

    async def test_by_status(self, repo: GoodsReceiptRepository) -> None:
        await repo.add(_grn(status=GoodsReceiptStatus.DRAFT))
        await repo.add(_grn(status=GoodsReceiptStatus.RECEIVED))
        await repo.add(_grn(status=GoodsReceiptStatus.RECEIVED))
        assert len(await repo.by_status(GoodsReceiptStatus.RECEIVED)) == 2
        assert len(await repo.by_status(GoodsReceiptStatus.DRAFT)) == 1

    async def test_search_by_grn_number(self, repo: GoodsReceiptRepository) -> None:
        await repo.add(_grn(grn_number="GRN-20260101-0001"))
        await repo.add(_grn(grn_number="GRN-20260201-0002"))
        assert len(await repo.search("GRN-20260101")) == 1

    async def test_search_by_supplier_id(self, repo: GoodsReceiptRepository) -> None:
        await repo.add(_grn(supplier_id="sup-1"))
        await repo.add(_grn(supplier_id="sup-2"))
        assert len(await repo.search("SUP-2")) == 1

    async def test_search_by_item_description(self, repo: GoodsReceiptRepository) -> None:
        await repo.add(_grn(items=[_grn_item(description="Widget")]))
        await repo.add(_grn(items=[_grn_item(description="Gadget")]))
        assert len(await repo.search("widget")) == 1

    async def test_search_empty_query_returns_all(self, repo: GoodsReceiptRepository) -> None:
        await repo.add(_grn())
        await repo.add(_grn())
        assert len(await repo.search("")) == 2
        assert len(await repo.search("   ")) == 2

    async def test_list_all_and_count(self, repo: GoodsReceiptRepository) -> None:
        await repo.add(_grn())
        await repo.add(_grn())
        assert len(await repo.list_all()) == 2
        assert await repo.count() == 2

    async def test_get_by_id_missing_returns_none(self, repo: GoodsReceiptRepository) -> None:
        assert await repo.get_by_id("missing") is None


# ===========================================================================
# 4. Domain events
# ===========================================================================


class TestGoodsReceiptDomainEvents:
    @pytest.mark.parametrize(
        "event_class,event_type",
        [
            (GoodsReceiptCreatedEvent, "procurement.goods_receipt.created"),
            (GoodsReceiptReceivedEvent, "procurement.goods_receipt.received"),
            (GoodsReceiptCompletedEvent, "procurement.goods_receipt.completed"),
            (GoodsReceiptCancelledEvent, "procurement.goods_receipt.cancelled"),
        ],
    )
    def test_event_type(self, event_class, event_type) -> None:
        assert issubclass(event_class, DomainEvent)
        assert event_class().event_type == event_type

    def test_created_event_fields(self) -> None:
        e = GoodsReceiptCreatedEvent(
            grn_id="grn-1",
            grn_number="GRN-1",
            po_id="po-1",
            supplier_id="s1",
            warehouse_id="w1",
            total_received=10.0,
            status="draft",
        )
        assert e.grn_number == "GRN-1"
        assert e.po_id == "po-1"
        assert e.supplier_id == "s1"
        assert e.warehouse_id == "w1"
        assert e.total_received == 10.0

    def test_received_event_fields(self) -> None:
        e = GoodsReceiptReceivedEvent(
            grn_id="grn-1",
            grn_number="GRN-1",
            po_id="po-1",
            supplier_id="s1",
            received_date="2026-01-01",
            total_accepted=8.0,
            total_rejected=2.0,
            status="received",
        )
        assert e.received_date == "2026-01-01"
        assert e.total_accepted == 8.0
        assert e.total_rejected == 2.0

    def test_completed_event_fields(self) -> None:
        e = GoodsReceiptCompletedEvent(
            grn_id="grn-1",
            grn_number="GRN-1",
            po_id="po-1",
            status="completed",
        )
        assert e.grn_id == "grn-1"
        assert e.status == "completed"

    def test_cancelled_event_fields(self) -> None:
        e = GoodsReceiptCancelledEvent(
            grn_id="grn-1",
            grn_number="GRN-1",
            po_id="po-1",
            reason="wrong goods",
            status="cancelled",
        )
        assert e.reason == "wrong goods"
        assert e.status == "cancelled"

    def test_events_frozen(self) -> None:
        e = GoodsReceiptCreatedEvent()
        with pytest.raises(AttributeError):
            e.grn_id = "other"  # type: ignore[misc]
