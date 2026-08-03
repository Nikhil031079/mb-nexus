"""Unit tests for the vendor invoice domain foundation (Sprint 4.1 M6 Phase 1).

Covers:
- VendorInvoice / VendorInvoiceItem domain entities
- VendorInvoiceService (number generation, date/due date/currency/discount/
  PO/supplier/GRN/item validation, lifecycle StateMachine, create, approve,
  pay, cancel)
- VendorInvoiceRepository contract (CRUD, by PO/supplier/GRN/status, search)
- Vendor invoice domain events
"""

from __future__ import annotations

import re
from datetime import date, timedelta

import pytest

from app.capabilities.procurement.domain.entities import Supplier
from app.capabilities.procurement.domain.exceptions import (
    InvalidPurchaseOrderStateError,
    InvalidSupplierStateError,
    InvalidVendorInvoiceStateError,
    PurchaseOrderNotFoundError,
    SupplierNotFoundError,
    VendorInvoiceNotFoundError,
    VendorInvoiceValidationError,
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
from app.capabilities.procurement.domain.vendor_invoice import (
    VendorInvoice,
    VendorInvoiceItem,
    VendorInvoiceStatus,
)
from app.capabilities.procurement.events.vendor_invoice_events import (
    VendorInvoiceApprovedEvent,
    VendorInvoiceCancelledEvent,
    VendorInvoiceCreatedEvent,
    VendorInvoicePaidEvent,
)
from app.capabilities.procurement.repositories.vendor_invoice_repo import (
    VendorInvoiceRepository,
)
from app.capabilities.procurement.services.vendor_invoice_service import (
    VendorInvoiceService,
    build_vendor_invoice_lifecycle,
)
from app.core.events.domain import DomainEvent
from app.core.lifecycle.state_machine import StateMachine

TODAY = date.today().isoformat()
FUTURE = (date.today() + timedelta(days=10)).isoformat()
PAST = (date.today() - timedelta(days=10)).isoformat()


def _inv_item(
    po_item_id: str = "po-item-1",
    product_id: str = "p1",
    description: str = "Widget",
    quantity: float = 10.0,
    unit_price: float = 5.0,
    tax_rate: float = 10.0,
    remarks: str = "",
) -> VendorInvoiceItem:
    return VendorInvoiceItem(
        po_item_id=po_item_id,
        product_id=product_id,
        description=description,
        quantity=quantity,
        unit_price=unit_price,
        tax_rate=tax_rate,
        remarks=remarks,
    )


def _invoice(
    status: VendorInvoiceStatus = VendorInvoiceStatus.DRAFT,
    po_id: str = "po-1",
    supplier_id: str = "sup-1",
    grn_id: str = "grn-1",
    invoice_number: str = "INV-20260101-0001",
    items: list[VendorInvoiceItem] | None = None,
    invoice_date: date | None = None,
    due_date: date | None = None,
    currency: str = "USD",
    discounts: float = 0.0,
    **kwargs: object,
) -> VendorInvoice:
    return VendorInvoice(
        invoice_number=invoice_number,
        supplier_id=supplier_id,
        po_id=po_id,
        grn_id=grn_id,
        invoice_date=invoice_date or date.today(),
        due_date=due_date,
        currency=currency,
        status=status,
        discounts=discounts,
        remarks=str(kwargs.get("remarks", "")),
        items=items if items is not None else [_inv_item()],
    )


def _supplier(active: bool = True) -> Supplier:
    sup = Supplier(company_name="Acme Corp")
    if active:
        sup.activate()
    return sup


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


def _grn(
    status: GoodsReceiptStatus = GoodsReceiptStatus.RECEIVED,
    po_id: str = "po-1",
    supplier_id: str = "sup-1",
    item_po_item_id: str = "po-item-1",
) -> GoodsReceipt:
    return GoodsReceipt(
        grn_number="GRN-20260101-0001",
        po_id=po_id,
        supplier_id=supplier_id,
        warehouse_id="wh-1",
        received_date=date.today(),
        status=status,
        items=[
            GoodsReceiptItem(
                po_item_id=item_po_item_id,
                product_id="p1",
                quantity_ordered=10.0,
                quantity_received=10.0,
                quantity_accepted=10.0,
            )
        ],
    )


async def _service_env() -> tuple[
    VendorInvoiceService,
    Supplier,
    PurchaseOrder,
    PurchaseOrderItem,
    GoodsReceipt,
]:
    """Build a service pre-seeded with an active supplier, issued PO, and received GRN."""
    service = VendorInvoiceService()
    sup = _supplier()
    await service.supplier_repo.add(sup)
    po_item = _po_item()
    po = _po(supplier_id=sup.id, items=[po_item])
    await service.po_repo.add(po)
    grn = _grn(po_id=po.id, supplier_id=sup.id, item_po_item_id=po_item.id)
    await service.grn_repo.add(grn)
    return service, sup, po, po_item, grn


async def _draft_invoice(
    service: VendorInvoiceService,
    po: PurchaseOrder,
    grn: GoodsReceipt | None = None,
) -> VendorInvoice:
    """Create a draft vendor invoice against the issued PO via the service."""
    grn = grn or (await service.grn_repo.by_po(po.id))[0]
    return await service.create_vendor_invoice(
        supplier_id=po.supplier_id,
        po_id=po.id,
        grn_id=grn.id,
        invoice_date=TODAY,
        due_date=FUTURE,
        items=[_inv_item(po_item_id=po.items[0].id, product_id=po.items[0].product_id)],
    )


# ===========================================================================
# 1. Vendor invoice domain entities
# ===========================================================================


class TestVendorInvoiceItem:
    def test_line_total(self) -> None:
        item = _inv_item(quantity=3.0, unit_price=5.0)
        assert item.line_total == 15.0

    def test_line_total_rounds_to_cents(self) -> None:
        item = _inv_item(quantity=3.333, unit_price=1.01)
        assert item.line_total == 3.37

    def test_tax_amount(self) -> None:
        item = _inv_item(quantity=10.0, unit_price=5.0, tax_rate=10.0)
        assert item.tax_amount == 5.0

    def test_tax_amount_zero_rate(self) -> None:
        item = _inv_item(quantity=10.0, unit_price=5.0, tax_rate=0.0)
        assert item.tax_amount == 0.0

    def test_has_positive_quantity(self) -> None:
        assert _inv_item(quantity=2.0).has_positive_quantity
        assert not _inv_item(quantity=0.0).has_positive_quantity

    def test_has_non_negative_price(self) -> None:
        assert _inv_item(unit_price=5.0).has_non_negative_price
        assert not _inv_item(unit_price=-1.0).has_non_negative_price

    def test_to_dict(self) -> None:
        d = _inv_item(quantity=3.0, unit_price=5.0, tax_rate=10.0).to_dict()
        assert d["po_item_id"] == "po-item-1"
        assert d["product_id"] == "p1"
        assert d["quantity"] == 3.0
        assert d["unit_price"] == 5.0
        assert d["tax_rate"] == 10.0
        assert d["line_total"] == 15.0
        assert d["tax_amount"] == 1.5
        assert d["vendor_invoice_id"] == ""

    def test_from_dict(self) -> None:
        item = VendorInvoiceItem.from_dict(
            {
                "po_item_id": "po-item-9",
                "product_id": "p9",
                "description": "Gadget",
                "quantity": 4,
                "unit_price": 8.5,
                "tax_rate": 5,
                "remarks": "rush order",
            }
        )
        assert item.po_item_id == "po-item-9"
        assert item.product_id == "p9"
        assert item.quantity == 4.0
        assert item.unit_price == 8.5
        assert item.tax_rate == 5.0
        assert item.remarks == "rush order"

    def test_equality_by_id(self) -> None:
        a = _inv_item()
        b = _inv_item()
        b.id = a.id
        assert a == b
        assert hash(a) == hash(b)


class TestVendorInvoice:
    def test_default_status_is_draft(self) -> None:
        assert _invoice().status == VendorInvoiceStatus.DRAFT
        assert _invoice().is_draft

    def test_status_helpers(self) -> None:
        assert _invoice(status=VendorInvoiceStatus.APPROVED).is_approved
        assert _invoice(status=VendorInvoiceStatus.PAID).is_paid
        assert _invoice(status=VendorInvoiceStatus.CANCELLED).is_cancelled

    def test_is_terminal(self) -> None:
        assert _invoice(status=VendorInvoiceStatus.PAID).is_terminal
        assert _invoice(status=VendorInvoiceStatus.CANCELLED).is_terminal
        assert not _invoice().is_terminal
        assert not _invoice(status=VendorInvoiceStatus.APPROVED).is_terminal

    def test_totals_and_item_count(self) -> None:
        invoice = _invoice(
            items=[
                _inv_item(product_id="p1", quantity=3.0, unit_price=5.0, tax_rate=10.0),
                _inv_item(
                    product_id="p2",
                    po_item_id="po-item-2",
                    quantity=2.0,
                    unit_price=10.0,
                    tax_rate=0.0,
                ),
            ]
        )
        assert invoice.subtotal == 35.0
        assert invoice.tax == 1.5
        assert invoice.total == 36.5
        assert invoice.item_count == 2

    def test_total_with_discounts(self) -> None:
        invoice = _invoice(
            discounts=5.0,
            items=[
                _inv_item(product_id="p1", quantity=3.0, unit_price=5.0, tax_rate=10.0)
            ],
        )
        assert invoice.subtotal == 15.0
        assert invoice.tax == 1.5
        assert invoice.total == 11.5

    def test_all_items_have_positive_quantity(self) -> None:
        full = _invoice(
            items=[_inv_item(quantity=10.0), _inv_item(quantity=4.0)]
        )
        assert full.all_items_have_positive_quantity
        empty_qty = _invoice(
            items=[_inv_item(quantity=10.0), _inv_item(quantity=0.0)]
        )
        assert not empty_qty.all_items_have_positive_quantity

    def test_all_items_have_positive_quantity_empty(self) -> None:
        assert not _invoice(items=[]).all_items_have_positive_quantity

    def test_add_remove_set_items(self) -> None:
        invoice = _invoice(items=[_inv_item()])
        added = _inv_item(po_item_id="po-item-2", product_id="p2")
        invoice.add_item(added)
        assert added.vendor_invoice_id == invoice.id
        assert invoice.item_count == 2
        assert invoice.remove_item(added.id)
        assert invoice.item_count == 1
        invoice.set_items([_inv_item(po_item_id="po-item-9", product_id="p9")])
        assert invoice.item_count == 1
        assert invoice.items[0].vendor_invoice_id == invoice.id
        assert invoice.items[0].product_id == "p9"

    def test_to_dict(self) -> None:
        invoice = _invoice()
        d = invoice.to_dict()
        assert d["invoice_number"] == "INV-20260101-0001"
        assert d["po_id"] == "po-1"
        assert d["supplier_id"] == "sup-1"
        assert d["grn_id"] == "grn-1"
        assert d["currency"] == "USD"
        assert d["status"] == "draft"
        assert len(d["items"]) == 1
        assert d["subtotal"] == 50.0
        assert d["tax"] == 5.0
        assert d["total"] == 55.0

    def test_equality_by_id(self) -> None:
        a = _invoice()
        b = _invoice()
        b.id = a.id
        assert a == b


# ===========================================================================
# 2. VendorInvoiceService
# ===========================================================================


@pytest.mark.asyncio
class TestVendorInvoiceServiceNumbers:
    @pytest.fixture
    def service(self) -> VendorInvoiceService:
        return VendorInvoiceService()

    async def test_generate_invoice_number_format(self, service: VendorInvoiceService) -> None:
        number = await service.generate_invoice_number()
        assert re.fullmatch(r"INV-\d{8}-\d{4}", number)

    async def test_generate_invoice_number_increments(self, service: VendorInvoiceService) -> None:
        first = await service.generate_invoice_number()
        invoice = VendorInvoice(invoice_number=first, po_id="po-1")
        await service.invoice_repo.add(invoice)
        second = await service.generate_invoice_number()
        assert second != first
        assert re.fullmatch(r"INV-\d{8}-\d{4}", second)


class TestVendorInvoiceServiceDateValidation:
    def test_missing_date_fails(self) -> None:
        with pytest.raises(VendorInvoiceValidationError):
            VendorInvoiceService().validate_invoice_date(None)
        with pytest.raises(VendorInvoiceValidationError):
            VendorInvoiceService().validate_invoice_date("")

    def test_invalid_date_format_fails(self) -> None:
        with pytest.raises(VendorInvoiceValidationError):
            VendorInvoiceService().validate_invoice_date("not-a-date")

    def test_valid_date_passes(self) -> None:
        VendorInvoiceService().validate_invoice_date(TODAY)


class TestVendorInvoiceServiceDueDateValidation:
    def test_missing_due_date_passes(self) -> None:
        VendorInvoiceService().validate_due_date(None, TODAY)
        VendorInvoiceService().validate_due_date("", TODAY)

    def test_due_date_before_invoice_date_fails(self) -> None:
        with pytest.raises(VendorInvoiceValidationError):
            VendorInvoiceService().validate_due_date(PAST, TODAY)

    def test_due_date_on_invoice_date_passes(self) -> None:
        VendorInvoiceService().validate_due_date(TODAY, TODAY)

    def test_due_date_after_invoice_date_passes(self) -> None:
        VendorInvoiceService().validate_due_date(FUTURE, TODAY)

    def test_invalid_due_date_format_fails(self) -> None:
        with pytest.raises(VendorInvoiceValidationError):
            VendorInvoiceService().validate_due_date("not-a-date", TODAY)


class TestVendorInvoiceServiceCurrencyValidation:
    def test_missing_currency_fails(self) -> None:
        with pytest.raises(VendorInvoiceValidationError):
            VendorInvoiceService().validate_currency("")
        with pytest.raises(VendorInvoiceValidationError):
            VendorInvoiceService().validate_currency("  ")

    def test_valid_currency_passes(self) -> None:
        VendorInvoiceService().validate_currency("USD")


class TestVendorInvoiceServiceDiscountValidation:
    def test_negative_discount_fails(self) -> None:
        with pytest.raises(VendorInvoiceValidationError):
            VendorInvoiceService().validate_discounts(-1.0)

    def test_zero_and_positive_discount_pass(self) -> None:
        VendorInvoiceService().validate_discounts(0.0)
        VendorInvoiceService().validate_discounts(10.0)


@pytest.mark.asyncio
class TestVendorInvoiceServicePOValidation:
    @pytest.fixture
    def service(self) -> VendorInvoiceService:
        return VendorInvoiceService()

    async def test_issued_po_passes(self, service: VendorInvoiceService) -> None:
        po = _po()
        await service.po_repo.add(po)
        found = await service.validate_po(po.id)
        assert found.id == po.id

    async def test_acknowledged_po_passes(self, service: VendorInvoiceService) -> None:
        po = _po(status=PurchaseOrderStatus.ACKNOWLEDGED)
        await service.po_repo.add(po)
        await service.validate_po(po.id)

    async def test_missing_po_id_fails(self, service: VendorInvoiceService) -> None:
        with pytest.raises(VendorInvoiceValidationError):
            await service.validate_po("")
        with pytest.raises(VendorInvoiceValidationError):
            await service.validate_po("  ")

    async def test_unknown_po_fails(self, service: VendorInvoiceService) -> None:
        with pytest.raises(PurchaseOrderNotFoundError):
            await service.validate_po("missing")

    async def test_draft_po_fails(self, service: VendorInvoiceService) -> None:
        po = _po(status=PurchaseOrderStatus.DRAFT)
        await service.po_repo.add(po)
        with pytest.raises(InvalidPurchaseOrderStateError):
            await service.validate_po(po.id)

    async def test_cancelled_po_fails(self, service: VendorInvoiceService) -> None:
        po = _po(status=PurchaseOrderStatus.CANCELLED)
        await service.po_repo.add(po)
        with pytest.raises(InvalidPurchaseOrderStateError):
            await service.validate_po(po.id)


@pytest.mark.asyncio
class TestVendorInvoiceServiceSupplierValidation:
    @pytest.fixture
    def service(self) -> VendorInvoiceService:
        return VendorInvoiceService()

    async def test_active_supplier_passes(self, service: VendorInvoiceService) -> None:
        sup = _supplier()
        await service.supplier_repo.add(sup)
        await service.validate_supplier(sup.id)

    async def test_missing_supplier_id_fails(self, service: VendorInvoiceService) -> None:
        with pytest.raises(VendorInvoiceValidationError):
            await service.validate_supplier("")
        with pytest.raises(VendorInvoiceValidationError):
            await service.validate_supplier("  ")

    async def test_unknown_supplier_fails(self, service: VendorInvoiceService) -> None:
        with pytest.raises(SupplierNotFoundError):
            await service.validate_supplier("missing")

    async def test_inactive_supplier_fails(self, service: VendorInvoiceService) -> None:
        sup = _supplier(active=False)
        await service.supplier_repo.add(sup)
        with pytest.raises(InvalidSupplierStateError):
            await service.validate_supplier(sup.id)


@pytest.mark.asyncio
class TestVendorInvoiceServiceGRNValidation:
    @pytest.fixture
    def service(self) -> VendorInvoiceService:
        return VendorInvoiceService()

    async def test_received_grn_passes(self, service: VendorInvoiceService) -> None:
        grn = _grn(status=GoodsReceiptStatus.RECEIVED)
        await service.grn_repo.add(grn)
        found = await service.validate_grn(grn.id, grn.po_id)
        assert found.id == grn.id

    async def test_completed_grn_passes(self, service: VendorInvoiceService) -> None:
        grn = _grn(status=GoodsReceiptStatus.COMPLETED)
        await service.grn_repo.add(grn)
        await service.validate_grn(grn.id, grn.po_id)

    async def test_missing_grn_id_fails(self, service: VendorInvoiceService) -> None:
        with pytest.raises(VendorInvoiceValidationError):
            await service.validate_grn("", "po-1")
        with pytest.raises(VendorInvoiceValidationError):
            await service.validate_grn("  ", "po-1")

    async def test_unknown_grn_fails(self, service: VendorInvoiceService) -> None:
        with pytest.raises(VendorInvoiceValidationError):
            await service.validate_grn("missing", "po-1")

    async def test_draft_grn_fails(self, service: VendorInvoiceService) -> None:
        grn = _grn(status=GoodsReceiptStatus.DRAFT)
        await service.grn_repo.add(grn)
        with pytest.raises(VendorInvoiceValidationError):
            await service.validate_grn(grn.id, grn.po_id)

    async def test_cancelled_grn_fails(self, service: VendorInvoiceService) -> None:
        grn = _grn(status=GoodsReceiptStatus.CANCELLED)
        await service.grn_repo.add(grn)
        with pytest.raises(VendorInvoiceValidationError):
            await service.validate_grn(grn.id, grn.po_id)

    async def test_grn_mismatched_po_fails(self, service: VendorInvoiceService) -> None:
        grn = _grn(po_id="po-other")
        await service.grn_repo.add(grn)
        with pytest.raises(VendorInvoiceValidationError):
            await service.validate_grn(grn.id, "po-1")


@pytest.mark.asyncio
class TestVendorInvoiceServiceItemValidation:
    @pytest.fixture
    def service(self) -> VendorInvoiceService:
        return VendorInvoiceService()

    async def test_valid_items_pass(self, service: VendorInvoiceService) -> None:
        po_item = _po_item()
        po = _po(items=[po_item])
        await service.po_repo.add(po)
        service.validate_items([_inv_item(po_item_id=po_item.id)], po)

    async def test_empty_items_fail(self, service: VendorInvoiceService) -> None:
        po = _po()
        await service.po_repo.add(po)
        with pytest.raises(VendorInvoiceValidationError):
            service.validate_items([], po)

    async def test_missing_po_item_id_fails(self, service: VendorInvoiceService) -> None:
        po = _po()
        await service.po_repo.add(po)
        with pytest.raises(VendorInvoiceValidationError):
            service.validate_items([_inv_item(po_item_id="")], po)

    async def test_missing_product_id_fails(self, service: VendorInvoiceService) -> None:
        po_item = _po_item()
        po = _po(items=[po_item])
        await service.po_repo.add(po)
        with pytest.raises(VendorInvoiceValidationError):
            service.validate_items([_inv_item(po_item_id=po_item.id, product_id="")], po)

    async def test_zero_quantity_fails(self, service: VendorInvoiceService) -> None:
        po_item = _po_item()
        po = _po(items=[po_item])
        await service.po_repo.add(po)
        with pytest.raises(VendorInvoiceValidationError):
            service.validate_items([_inv_item(po_item_id=po_item.id, quantity=0.0)], po)

    async def test_negative_unit_price_fails(self, service: VendorInvoiceService) -> None:
        po_item = _po_item()
        po = _po(items=[po_item])
        await service.po_repo.add(po)
        with pytest.raises(VendorInvoiceValidationError):
            service.validate_items(
                [_inv_item(po_item_id=po_item.id, unit_price=-1.0)], po
            )

    async def test_negative_tax_rate_fails(self, service: VendorInvoiceService) -> None:
        po_item = _po_item()
        po = _po(items=[po_item])
        await service.po_repo.add(po)
        with pytest.raises(VendorInvoiceValidationError):
            service.validate_items(
                [_inv_item(po_item_id=po_item.id, tax_rate=-1.0)], po
            )

    async def test_unknown_po_item_fails(self, service: VendorInvoiceService) -> None:
        po = _po()
        await service.po_repo.add(po)
        with pytest.raises(VendorInvoiceValidationError):
            service.validate_items([_inv_item(po_item_id="missing-item")], po)

    async def test_over_billing_fails(self, service: VendorInvoiceService) -> None:
        po_item = _po_item(quantity=10.0)
        po = _po(items=[po_item])
        await service.po_repo.add(po)
        with pytest.raises(VendorInvoiceValidationError):
            service.validate_items(
                [_inv_item(po_item_id=po_item.id, quantity=11.0)], po
            )

    async def test_exact_ordered_quantity_passes(self, service: VendorInvoiceService) -> None:
        po_item = _po_item(quantity=10.0)
        po = _po(items=[po_item])
        await service.po_repo.add(po)
        service.validate_items(
            [_inv_item(po_item_id=po_item.id, quantity=10.0)], po
        )


class TestVendorInvoiceLifecycle:
    def test_build_lifecycle_initial_state(self) -> None:
        sm = build_vendor_invoice_lifecycle()
        assert isinstance(sm, StateMachine)
        assert sm.current_state == "draft"

    def test_build_lifecycle_transitions(self) -> None:
        sm = build_vendor_invoice_lifecycle()
        result = sm.transition("approve")
        assert result.success
        assert result.new_state == "approved"
        result = sm.transition("pay")
        assert result.success
        assert result.new_state == "paid"
        assert sm.is_terminal()

    def test_build_lifecycle_invalid_transition(self) -> None:
        sm = build_vendor_invoice_lifecycle()
        with pytest.raises(ValueError):
            sm.transition("pay")

    def test_build_lifecycle_cancel_paths(self) -> None:
        sm = build_vendor_invoice_lifecycle()
        assert sm.transition("cancel").new_state == "cancelled"
        sm = build_vendor_invoice_lifecycle()
        sm.transition("approve")
        assert sm.transition("cancel").new_state == "cancelled"

    def test_service_lifecycle_property(self) -> None:
        assert isinstance(VendorInvoiceService().lifecycle, StateMachine)


@pytest.mark.asyncio
class TestVendorInvoiceServiceCreate:
    async def test_create_vendor_invoice(self) -> None:
        service, sup, po, po_item, grn = await _service_env()
        invoice = await service.create_vendor_invoice(
            supplier_id=sup.id,
            po_id=po.id,
            grn_id=grn.id,
            invoice_date=TODAY,
            due_date=FUTURE,
            currency="USD",
            discounts=5.0,
            remarks="net 30",
            items=[_inv_item(po_item_id=po_item.id, product_id=po_item.product_id)],
        )
        assert invoice.status == VendorInvoiceStatus.DRAFT
        assert invoice.is_draft
        assert re.fullmatch(r"INV-\d{8}-\d{4}", invoice.invoice_number)
        assert invoice.po_id == po.id
        assert invoice.supplier_id == sup.id
        assert invoice.grn_id == grn.id
        assert invoice.invoice_date is not None
        assert invoice.due_date is not None
        assert invoice.currency == "USD"
        assert invoice.discounts == 5.0
        assert invoice.remarks == "net 30"
        assert invoice.item_count == 1
        assert invoice.total == 50.0
        assert await service.invoice_repo.exists(invoice.id)

    async def test_create_rejects_draft_po(self) -> None:
        service, sup, po, po_item, grn = await _service_env()
        po.status = PurchaseOrderStatus.DRAFT
        await service.po_repo.update(po)
        with pytest.raises(InvalidPurchaseOrderStateError):
            await service.create_vendor_invoice(
                supplier_id=sup.id,
                po_id=po.id,
                grn_id=grn.id,
                invoice_date=TODAY,
                items=[_inv_item(po_item_id=po_item.id)],
            )

    async def test_create_rejects_supplier_mismatch(self) -> None:
        service, _, po, po_item, grn = await _service_env()
        other = _supplier()
        await service.supplier_repo.add(other)
        with pytest.raises(VendorInvoiceValidationError):
            await service.create_vendor_invoice(
                supplier_id=other.id,
                po_id=po.id,
                grn_id=grn.id,
                invoice_date=TODAY,
                items=[_inv_item(po_item_id=po_item.id)],
            )

    async def test_create_rejects_inactive_supplier(self) -> None:
        service, sup, po, po_item, grn = await _service_env()
        sup.deactivate()
        await service.supplier_repo.update(sup)
        with pytest.raises(InvalidSupplierStateError):
            await service.create_vendor_invoice(
                supplier_id=sup.id,
                po_id=po.id,
                grn_id=grn.id,
                invoice_date=TODAY,
                items=[_inv_item(po_item_id=po_item.id)],
            )

    async def test_create_rejects_draft_grn(self) -> None:
        service, sup, po, po_item, _ = await _service_env()
        draft_grn = _grn(status=GoodsReceiptStatus.DRAFT, po_id=po.id)
        await service.grn_repo.add(draft_grn)
        with pytest.raises(VendorInvoiceValidationError):
            await service.create_vendor_invoice(
                supplier_id=sup.id,
                po_id=po.id,
                grn_id=draft_grn.id,
                invoice_date=TODAY,
                items=[_inv_item(po_item_id=po_item.id)],
            )

    async def test_create_rejects_missing_invoice_date(self) -> None:
        service, sup, po, po_item, grn = await _service_env()
        with pytest.raises(VendorInvoiceValidationError):
            await service.create_vendor_invoice(
                supplier_id=sup.id,
                po_id=po.id,
                grn_id=grn.id,
                items=[_inv_item(po_item_id=po_item.id)],
            )

    async def test_create_requires_items(self) -> None:
        service, sup, po, _, grn = await _service_env()
        with pytest.raises(VendorInvoiceValidationError):
            await service.create_vendor_invoice(
                supplier_id=sup.id,
                po_id=po.id,
                grn_id=grn.id,
                invoice_date=TODAY,
                items=[],
            )

    async def test_create_with_metadata(self) -> None:
        service, sup, po, po_item, grn = await _service_env()
        invoice = await service.create_vendor_invoice(
            supplier_id=sup.id,
            po_id=po.id,
            grn_id=grn.id,
            invoice_date=TODAY,
            remarks="urgent",
            items=[_inv_item(po_item_id=po_item.id)],
            metadata={"source": "portal"},
        )
        assert invoice.remarks == "urgent"
        assert invoice.metadata == {"source": "portal"}


@pytest.mark.asyncio
class TestVendorInvoiceServiceApprove:
    async def test_approve_draft_invoice(self) -> None:
        service, _, po, _, grn = await _service_env()
        invoice = await _draft_invoice(service, po, grn)
        approved = await service.approve_vendor_invoice(invoice.id)
        assert approved.status == VendorInvoiceStatus.APPROVED
        assert approved.is_approved

    async def test_approve_non_draft_fails(self) -> None:
        service, _, po, _, grn = await _service_env()
        invoice = await _draft_invoice(service, po, grn)
        await service.approve_vendor_invoice(invoice.id)
        with pytest.raises(InvalidVendorInvoiceStateError):
            await service.approve_vendor_invoice(invoice.id)

    async def test_approve_missing_invoice_fails(self) -> None:
        service, _, _, _, _ = await _service_env()
        with pytest.raises(VendorInvoiceNotFoundError):
            await service.approve_vendor_invoice("missing")


@pytest.mark.asyncio
class TestVendorInvoiceServicePay:
    async def test_pay_approved_invoice(self) -> None:
        service, _, po, _, grn = await _service_env()
        invoice = await _draft_invoice(service, po, grn)
        await service.approve_vendor_invoice(invoice.id)
        paid = await service.pay_vendor_invoice(invoice.id)
        assert paid.status == VendorInvoiceStatus.PAID
        assert paid.is_paid

    async def test_pay_draft_fails(self) -> None:
        service, _, po, _, grn = await _service_env()
        invoice = await _draft_invoice(service, po, grn)
        with pytest.raises(InvalidVendorInvoiceStateError):
            await service.pay_vendor_invoice(invoice.id)

    async def test_pay_missing_invoice_fails(self) -> None:
        service, _, _, _, _ = await _service_env()
        with pytest.raises(VendorInvoiceNotFoundError):
            await service.pay_vendor_invoice("missing")


@pytest.mark.asyncio
class TestVendorInvoiceServiceCancel:
    async def test_cancel_draft(self) -> None:
        service, _, po, _, grn = await _service_env()
        invoice = await _draft_invoice(service, po, grn)
        cancelled = await service.cancel_vendor_invoice(invoice.id, reason="wrong invoice")
        assert cancelled.status == VendorInvoiceStatus.CANCELLED
        assert cancelled.is_cancelled
        assert "wrong invoice" in cancelled.remarks

    async def test_cancel_approved(self) -> None:
        service, _, po, _, grn = await _service_env()
        invoice = await _draft_invoice(service, po, grn)
        await service.approve_vendor_invoice(invoice.id)
        cancelled = await service.cancel_vendor_invoice(invoice.id)
        assert cancelled.is_cancelled

    async def test_cancel_paid_fails(self) -> None:
        service, _, po, _, grn = await _service_env()
        invoice = await _draft_invoice(service, po, grn)
        await service.approve_vendor_invoice(invoice.id)
        await service.pay_vendor_invoice(invoice.id)
        with pytest.raises(InvalidVendorInvoiceStateError):
            await service.cancel_vendor_invoice(invoice.id)

    async def test_cancel_missing_invoice_fails(self) -> None:
        service, _, _, _, _ = await _service_env()
        with pytest.raises(VendorInvoiceNotFoundError):
            await service.cancel_vendor_invoice("missing")


# ===========================================================================
# 3. Repository contract
# ===========================================================================


@pytest.mark.asyncio
class TestVendorInvoiceRepository:
    @pytest.fixture
    def repo(self) -> VendorInvoiceRepository:
        return VendorInvoiceRepository()

    async def test_crud(self, repo: VendorInvoiceRepository) -> None:
        invoice = _invoice()
        await repo.add(invoice)
        assert (await repo.get_by_id(invoice.id)).id == invoice.id
        assert await repo.exists(invoice.id)
        invoice.remarks = "Updated"
        await repo.update(invoice)
        assert (await repo.get_by_id(invoice.id)).remarks == "Updated"
        assert await repo.delete(invoice.id)
        assert not await repo.exists(invoice.id)

    async def test_get_by_invoice_number_and_exists(self, repo: VendorInvoiceRepository) -> None:
        invoice = _invoice(invoice_number="INV-20260101-0001")
        await repo.add(invoice)
        assert (await repo.get_by_invoice_number("INV-20260101-0001")).id == invoice.id
        assert await repo.invoice_number_exists("INV-20260101-0001")
        assert (
            await repo.invoice_number_exists("INV-20260101-0001", exclude_id=invoice.id)
            is False
        )

    async def test_by_po(self, repo: VendorInvoiceRepository) -> None:
        await repo.add(_invoice(po_id="po-1"))
        await repo.add(_invoice(po_id="po-2"))
        assert len(await repo.by_po("po-1")) == 1
        assert len(await repo.by_po("po-9")) == 0

    async def test_by_supplier(self, repo: VendorInvoiceRepository) -> None:
        await repo.add(_invoice(supplier_id="sup-1"))
        await repo.add(_invoice(supplier_id="sup-2"))
        assert len(await repo.by_supplier("sup-1")) == 1
        assert len(await repo.by_supplier("sup-9")) == 0

    async def test_by_grn(self, repo: VendorInvoiceRepository) -> None:
        await repo.add(_invoice(grn_id="grn-1"))
        await repo.add(_invoice(grn_id="grn-2"))
        assert len(await repo.by_grn("grn-1")) == 1
        assert len(await repo.by_grn("grn-9")) == 0

    async def test_by_status(self, repo: VendorInvoiceRepository) -> None:
        await repo.add(_invoice(status=VendorInvoiceStatus.DRAFT))
        await repo.add(_invoice(status=VendorInvoiceStatus.APPROVED))
        await repo.add(_invoice(status=VendorInvoiceStatus.APPROVED))
        assert len(await repo.by_status(VendorInvoiceStatus.APPROVED)) == 2
        assert len(await repo.by_status(VendorInvoiceStatus.DRAFT)) == 1

    async def test_search_by_invoice_number(self, repo: VendorInvoiceRepository) -> None:
        await repo.add(_invoice(invoice_number="INV-20260101-0001"))
        await repo.add(_invoice(invoice_number="INV-20260201-0002"))
        assert len(await repo.search("INV-20260101")) == 1

    async def test_search_by_supplier_id(self, repo: VendorInvoiceRepository) -> None:
        await repo.add(_invoice(supplier_id="sup-1"))
        await repo.add(_invoice(supplier_id="sup-2"))
        assert len(await repo.search("SUP-2")) == 1

    async def test_search_by_grn_id(self, repo: VendorInvoiceRepository) -> None:
        await repo.add(_invoice(grn_id="grn-1"))
        await repo.add(_invoice(grn_id="grn-2"))
        assert len(await repo.search("GRN-2")) == 1

    async def test_search_by_currency(self, repo: VendorInvoiceRepository) -> None:
        await repo.add(_invoice(currency="USD"))
        await repo.add(_invoice(currency="EUR"))
        assert len(await repo.search("eur")) == 1

    async def test_search_by_item_description(self, repo: VendorInvoiceRepository) -> None:
        await repo.add(_invoice(items=[_inv_item(description="Widget")]))
        await repo.add(_invoice(items=[_inv_item(description="Gadget")]))
        assert len(await repo.search("widget")) == 1

    async def test_search_empty_query_returns_all(self, repo: VendorInvoiceRepository) -> None:
        await repo.add(_invoice())
        await repo.add(_invoice())
        assert len(await repo.search("")) == 2
        assert len(await repo.search("   ")) == 2

    async def test_list_all_and_count(self, repo: VendorInvoiceRepository) -> None:
        await repo.add(_invoice())
        await repo.add(_invoice())
        assert len(await repo.list_all()) == 2
        assert await repo.count() == 2

    async def test_get_by_id_missing_returns_none(self, repo: VendorInvoiceRepository) -> None:
        assert await repo.get_by_id("missing") is None


# ===========================================================================
# 4. Domain events
# ===========================================================================


class TestVendorInvoiceDomainEvents:
    @pytest.mark.parametrize(
        "event_class,event_type",
        [
            (VendorInvoiceCreatedEvent, "procurement.vendor_invoice.created"),
            (VendorInvoiceApprovedEvent, "procurement.vendor_invoice.approved"),
            (VendorInvoicePaidEvent, "procurement.vendor_invoice.paid"),
            (VendorInvoiceCancelledEvent, "procurement.vendor_invoice.cancelled"),
        ],
    )
    def test_event_type(self, event_class, event_type) -> None:
        assert issubclass(event_class, DomainEvent)
        assert event_class().event_type == event_type

    def test_created_event_fields(self) -> None:
        e = VendorInvoiceCreatedEvent(
            invoice_id="inv-1",
            invoice_number="INV-1",
            po_id="po-1",
            supplier_id="s1",
            grn_id="grn-1",
            currency="USD",
            total=55.0,
            status="draft",
        )
        assert e.invoice_number == "INV-1"
        assert e.po_id == "po-1"
        assert e.supplier_id == "s1"
        assert e.grn_id == "grn-1"
        assert e.currency == "USD"
        assert e.total == 55.0

    def test_approved_event_fields(self) -> None:
        e = VendorInvoiceApprovedEvent(
            invoice_id="inv-1",
            invoice_number="INV-1",
            po_id="po-1",
            supplier_id="s1",
            total=55.0,
            status="approved",
        )
        assert e.invoice_id == "inv-1"
        assert e.total == 55.0
        assert e.status == "approved"

    def test_paid_event_fields(self) -> None:
        e = VendorInvoicePaidEvent(
            invoice_id="inv-1",
            invoice_number="INV-1",
            po_id="po-1",
            supplier_id="s1",
            total=55.0,
            status="paid",
        )
        assert e.invoice_number == "INV-1"
        assert e.status == "paid"

    def test_cancelled_event_fields(self) -> None:
        e = VendorInvoiceCancelledEvent(
            invoice_id="inv-1",
            invoice_number="INV-1",
            po_id="po-1",
            reason="wrong invoice",
            status="cancelled",
        )
        assert e.reason == "wrong invoice"
        assert e.status == "cancelled"

    def test_events_frozen(self) -> None:
        e = VendorInvoiceCreatedEvent()
        with pytest.raises(AttributeError):
            e.invoice_id = "other"  # type: ignore[misc]
