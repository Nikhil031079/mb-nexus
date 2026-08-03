"""Vendor invoice domain service.

Pure business logic for the vendor invoice aggregate: number generation,
purchase order, supplier and goods receipt validation, line item
validation, and lifecycle operations (create, approve, pay, cancel).
Lifecycle transitions are driven by the generic Lifecycle StateMachine —
the service performs no API, workflow, approval, or intent orchestration;
those arrive in later phases.
"""

from __future__ import annotations

from datetime import UTC, date, datetime

from app.capabilities.procurement.domain.entities import SupplierStatus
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
    GoodsReceiptStatus,
)
from app.capabilities.procurement.domain.purchase_order import (
    PurchaseOrder,
    PurchaseOrderStatus,
)
from app.capabilities.procurement.domain.vendor_invoice import (
    VendorInvoice,
    VendorInvoiceItem,
    VendorInvoiceStatus,
)
from app.capabilities.procurement.repositories.goods_receipt_repo import (
    GoodsReceiptRepository,
)
from app.capabilities.procurement.repositories.purchase_order_repo import (
    PurchaseOrderRepository,
)
from app.capabilities.procurement.repositories.supplier_repo import SupplierRepository
from app.capabilities.procurement.repositories.vendor_invoice_repo import (
    VendorInvoiceRepository,
)
from app.core.lifecycle.state_machine import StateMachine

STATE_DRAFT = "draft"
STATE_APPROVED = "approved"
STATE_PAID = "paid"
STATE_CANCELLED = "cancelled"

EVENT_APPROVE = "approve"
EVENT_PAY = "pay"
EVENT_CANCEL = "cancel"


def parse_invoice_date(raw: date | str | None) -> date | None:
    """Parse an ISO date string into a ``datetime.date``."""
    if raw is None or raw == "":
        return None
    if isinstance(raw, date):
        return raw
    return datetime.fromisoformat(raw).date() if "T" in raw else date.fromisoformat(raw)


def build_vendor_invoice_lifecycle(name: str = "vendor_invoice") -> StateMachine:
    """Build a StateMachine modelling the vendor invoice lifecycle.

    Reuses the generic Lifecycle StateMachine from the core Lifecycle
    framework. States: draft → approved → paid, or cancelled from draft
    or approved.
    """
    sm = StateMachine(name=name)

    sm.add_state(STATE_DRAFT, is_initial=True)
    sm.add_state(STATE_APPROVED)
    sm.add_state(STATE_PAID, is_terminal=True)
    sm.add_state(STATE_CANCELLED, is_terminal=True)

    sm.add_transition(STATE_DRAFT, STATE_APPROVED, event=EVENT_APPROVE)
    sm.add_transition(STATE_APPROVED, STATE_PAID, event=EVENT_PAY)
    sm.add_transition(STATE_DRAFT, STATE_CANCELLED, event=EVENT_CANCEL)
    sm.add_transition(STATE_APPROVED, STATE_CANCELLED, event=EVENT_CANCEL)

    return sm


class VendorInvoiceService:
    """Domain service for vendor invoice business rules."""

    def __init__(
        self,
        invoice_repo: VendorInvoiceRepository | None = None,
        po_repo: PurchaseOrderRepository | None = None,
        supplier_repo: SupplierRepository | None = None,
        grn_repo: GoodsReceiptRepository | None = None,
    ) -> None:
        self._invoice_repo = invoice_repo or VendorInvoiceRepository()
        self._po_repo = po_repo or PurchaseOrderRepository()
        self._supplier_repo = supplier_repo or SupplierRepository()
        self._grn_repo = grn_repo or GoodsReceiptRepository()

    @property
    def invoice_repo(self) -> VendorInvoiceRepository:
        """Access the vendor invoice repository."""
        return self._invoice_repo

    @property
    def po_repo(self) -> PurchaseOrderRepository:
        """Access the purchase order repository."""
        return self._po_repo

    @property
    def supplier_repo(self) -> SupplierRepository:
        """Access the supplier repository."""
        return self._supplier_repo

    @property
    def grn_repo(self) -> GoodsReceiptRepository:
        """Access the goods receipt reference repository."""
        return self._grn_repo

    @property
    def lifecycle(self) -> StateMachine:
        """Build a fresh vendor invoice lifecycle StateMachine."""
        return build_vendor_invoice_lifecycle()

    # ------------------------------------------------------------------
    # Number generation
    # ------------------------------------------------------------------

    async def generate_invoice_number(self) -> str:
        """Generate the next invoice number in the form INV-YYYYMMDD-XXXX."""
        date_part = datetime.now(UTC).strftime("%Y%m%d")
        sequence = (await self._invoice_repo.count()) + 1
        candidate = f"INV-{date_part}-{sequence:04d}"
        while await self._invoice_repo.invoice_number_exists(candidate):
            sequence += 1
            candidate = f"INV-{date_part}-{sequence:04d}"
        return candidate

    # ------------------------------------------------------------------
    # Validation
    # ------------------------------------------------------------------

    def validate_invoice_date(self, invoice_date: date | str | None) -> None:
        """Ensure the invoice date is present and well-formed.

        Raises:
            VendorInvoiceValidationError: If the date is missing or malformed.
        """
        if invoice_date is None or invoice_date == "":
            raise VendorInvoiceValidationError("invoice_date is required")
        try:
            parse_invoice_date(invoice_date)
        except ValueError:
            raise VendorInvoiceValidationError(
                "invoice_date must be a valid ISO date"
            ) from None

    def validate_due_date(
        self, due_date: date | str | None, invoice_date: date | str | None
    ) -> None:
        """Ensure an optional due date is well-formed and not before the invoice date.

        Raises:
            VendorInvoiceValidationError: If the due date is malformed or
                precedes the invoice date.
        """
        if due_date is None or due_date == "":
            return
        try:
            parsed_due = parse_invoice_date(due_date)
        except ValueError:
            raise VendorInvoiceValidationError(
                "due_date must be a valid ISO date"
            ) from None
        if parsed_due is not None and invoice_date is not None:
            parsed_invoice = parse_invoice_date(invoice_date)
            if parsed_invoice is not None and parsed_due < parsed_invoice:
                raise VendorInvoiceValidationError(
                    "due_date cannot be earlier than invoice_date"
                )

    def validate_currency(self, currency: str) -> None:
        """Ensure the currency code is present and well-formed.

        Raises:
            VendorInvoiceValidationError: If the currency is missing.
        """
        if not currency or not currency.strip():
            raise VendorInvoiceValidationError("currency is required")

    def validate_discounts(self, discounts: float) -> None:
        """Ensure the invoice-level discount is non-negative.

        Raises:
            VendorInvoiceValidationError: If the discount is negative.
        """
        if discounts < 0:
            raise VendorInvoiceValidationError("discounts cannot be negative")

    async def validate_po(self, po_id: str) -> PurchaseOrder:
        """Ensure a purchase order exists and can be invoiced against.

        Raises:
            VendorInvoiceValidationError: If the PO ID is missing.
            PurchaseOrderNotFoundError: If the purchase order does not exist.
            InvalidPurchaseOrderStateError: If the purchase order is not
                issued or acknowledged.
        """
        if not po_id or not po_id.strip():
            raise VendorInvoiceValidationError("po_id is required")
        po = await self._po_repo.get_by_id(po_id.strip())
        if po is None:
            raise PurchaseOrderNotFoundError(f"Purchase order '{po_id}' not found")
        if po.status not in (PurchaseOrderStatus.ISSUED, PurchaseOrderStatus.ACKNOWLEDGED):
            raise InvalidPurchaseOrderStateError(
                f"Cannot invoice against purchase order '{po_id}' "
                f"in state '{po.status.value}'"
            )
        return po

    async def validate_supplier(self, supplier_id: str) -> None:
        """Ensure a supplier exists and is active before invoicing from them.

        Raises:
            VendorInvoiceValidationError: If the supplier ID is missing.
            SupplierNotFoundError: If the supplier does not exist.
            InvalidSupplierStateError: If the supplier is not active.
        """
        if not supplier_id or not supplier_id.strip():
            raise VendorInvoiceValidationError("supplier_id is required")
        supplier = await self._supplier_repo.get_by_id(supplier_id.strip())
        if supplier is None:
            raise SupplierNotFoundError(f"Supplier '{supplier_id}' not found")
        if supplier.status != SupplierStatus.ACTIVE:
            raise InvalidSupplierStateError(
                f"Supplier '{supplier_id}' must be active to invoice from"
            )

    async def validate_grn(self, grn_id: str, po_id: str) -> GoodsReceipt:
        """Ensure a goods receipt exists and can be invoiced against.

        The goods receipt must be received or completed and must belong to
        the same purchase order being invoiced.

        Raises:
            VendorInvoiceValidationError: If the GRN ID is missing, unknown,
                not in a billable state, or references a different purchase
                order.
        """
        if not grn_id or not grn_id.strip():
            raise VendorInvoiceValidationError("grn_id is required")
        grn = await self._grn_repo.get_by_id(grn_id.strip())
        if grn is None:
            raise VendorInvoiceValidationError(f"Goods receipt '{grn_id}' not found")
        if grn.status not in (GoodsReceiptStatus.RECEIVED, GoodsReceiptStatus.COMPLETED):
            raise VendorInvoiceValidationError(
                f"Goods receipt '{grn_id}' must be received or completed "
                f"to be invoiced (state '{grn.status.value}')"
            )
        if grn.po_id != po_id.strip():
            raise VendorInvoiceValidationError(
                f"Goods receipt '{grn_id}' does not reference purchase order '{po_id}'"
            )
        return grn

    def validate_items(
        self,
        items: list[VendorInvoiceItem],
        po: PurchaseOrder,
    ) -> None:
        """Ensure vendor invoice line items are consistent with the purchase order.

        Each line must reference a purchase order item, carry a product
        reference, have a positive quantity and non-negative unit price and
        tax rate, and must not bill more than the ordered quantity on the
        purchase order line.

        Raises:
            VendorInvoiceValidationError: If any line item rule is violated.
        """
        if not items:
            raise VendorInvoiceValidationError("At least one line item is required")
        po_items = {item.id: item for item in po.items}
        for index, item in enumerate(items):
            if not item.po_item_id or not item.po_item_id.strip():
                raise VendorInvoiceValidationError(
                    f"Item at index {index} is missing po_item_id"
                )
            if not item.product_id or not item.product_id.strip():
                raise VendorInvoiceValidationError(
                    f"Item at index {index} is missing product_id"
                )
            if item.quantity <= 0:
                raise VendorInvoiceValidationError(
                    f"Item at index {index} must have a positive quantity"
                )
            if item.unit_price < 0:
                raise VendorInvoiceValidationError(
                    f"Item at index {index} cannot have a negative unit_price"
                )
            if item.tax_rate < 0:
                raise VendorInvoiceValidationError(
                    f"Item at index {index} cannot have a negative tax_rate"
                )
            po_item = po_items.get(item.po_item_id)
            if po_item is None:
                raise VendorInvoiceValidationError(
                    f"Item at index {index} references unknown purchase order line "
                    f"'{item.po_item_id}'"
                )
            if item.quantity > po_item.quantity:
                raise VendorInvoiceValidationError(
                    f"Item at index {index} cannot bill more than the ordered "
                    f"quantity ({po_item.quantity})"
                )

    # ------------------------------------------------------------------
    # Lifecycle transitions
    # ------------------------------------------------------------------

    def _apply_transition(
        self,
        vendor_invoice: VendorInvoice,
        event: str,
    ) -> VendorInvoiceStatus:
        """Apply a lifecycle transition using the generic StateMachine."""
        sm = build_vendor_invoice_lifecycle()
        sm.force_transition(vendor_invoice.status.value)
        try:
            result = sm.transition(event)
        except ValueError:
            raise InvalidVendorInvoiceStateError(
                f"Cannot apply event '{event}' from state '{vendor_invoice.status.value}'"
            ) from None
        if not result.success:
            reasons = "; ".join(result.guard_failures) or "transition denied"
            raise InvalidVendorInvoiceStateError(
                f"Cannot apply event '{event}' from state "
                f"'{vendor_invoice.status.value}': {reasons}"
            )
        return VendorInvoiceStatus(result.new_state)

    def _transition_to(
        self,
        vendor_invoice: VendorInvoice,
        event: str,
    ) -> VendorInvoice:
        vendor_invoice.status = self._apply_transition(vendor_invoice, event)
        vendor_invoice.updated_at = datetime.now(UTC)
        return vendor_invoice

    # ------------------------------------------------------------------
    # Vendor invoice lifecycle operations
    # ------------------------------------------------------------------

    async def _get_invoice(self, invoice_id: str) -> VendorInvoice:
        """Fetch a vendor invoice by ID, raising VendorInvoiceNotFoundError."""
        invoice = await self._invoice_repo.get_by_id(invoice_id)
        if invoice is None:
            raise VendorInvoiceNotFoundError(f"Vendor invoice '{invoice_id}' not found")
        return invoice

    async def create_vendor_invoice(
        self,
        *,
        supplier_id: str,
        po_id: str,
        grn_id: str,
        invoice_date: date | str | None = None,
        due_date: date | str | None = None,
        currency: str = "USD",
        discounts: float = 0.0,
        remarks: str = "",
        items: list[VendorInvoiceItem] | None = None,
        metadata: dict[str, str] | None = None,
    ) -> VendorInvoice:
        """Create a new draft vendor invoice against an issued purchase order.

        Validates the purchase order (issued or acknowledged), supplier
        (active and matching the purchase order), goods receipt (received
        or completed and matching the purchase order), dates, currency,
        discounts, and line items, then persists the draft.

        Raises:
            VendorInvoiceValidationError: If any field is missing or invalid.
            PurchaseOrderNotFoundError: If the purchase order does not exist.
            InvalidPurchaseOrderStateError: If the purchase order cannot be invoiced.
            SupplierNotFoundError: If the supplier does not exist.
            InvalidSupplierStateError: If the supplier is not active.
        """
        po = await self.validate_po(po_id)
        await self.validate_supplier(supplier_id)
        if po.supplier_id != supplier_id.strip():
            raise VendorInvoiceValidationError(
                f"Supplier '{supplier_id}' does not match purchase order supplier "
                f"'{po.supplier_id}'"
            )
        await self.validate_grn(grn_id, po_id)
        self.validate_invoice_date(invoice_date)
        self.validate_due_date(due_date, invoice_date)
        self.validate_currency(currency)
        self.validate_discounts(discounts)
        line_items = list(items) if items else []
        self.validate_items(line_items, po)
        invoice_number = await self.generate_invoice_number()
        invoice = VendorInvoice(
            invoice_number=invoice_number,
            supplier_id=supplier_id.strip(),
            po_id=po_id.strip(),
            grn_id=grn_id.strip(),
            invoice_date=parse_invoice_date(invoice_date),
            due_date=parse_invoice_date(due_date),
            currency=currency.strip(),
            status=VendorInvoiceStatus.DRAFT,
            discounts=discounts,
            remarks=remarks,
            items=line_items,
            metadata=metadata,
        )
        await self._invoice_repo.add(invoice)
        return invoice

    async def approve_vendor_invoice(self, invoice_id: str) -> VendorInvoice:
        """Approve a draft vendor invoice (DRAFT → APPROVED).

        Raises:
            VendorInvoiceNotFoundError: If the vendor invoice does not exist.
            InvalidVendorInvoiceStateError: If the vendor invoice is not in DRAFT state.
        """
        invoice = await self._get_invoice(invoice_id)
        self._transition_to(invoice, EVENT_APPROVE)
        await self._invoice_repo.update(invoice)
        return invoice

    async def pay_vendor_invoice(self, invoice_id: str) -> VendorInvoice:
        """Mark an approved vendor invoice as paid (APPROVED → PAID).

        Raises:
            VendorInvoiceNotFoundError: If the vendor invoice does not exist.
            InvalidVendorInvoiceStateError: If the vendor invoice is not in APPROVED state.
        """
        invoice = await self._get_invoice(invoice_id)
        self._transition_to(invoice, EVENT_PAY)
        await self._invoice_repo.update(invoice)
        return invoice

    async def cancel_vendor_invoice(
        self, invoice_id: str, *, reason: str = ""
    ) -> VendorInvoice:
        """Cancel a draft or approved vendor invoice.

        Raises:
            VendorInvoiceNotFoundError: If the vendor invoice does not exist.
            InvalidVendorInvoiceStateError: If the vendor invoice is not in
                DRAFT or APPROVED state.
        """
        invoice = await self._get_invoice(invoice_id)
        self._transition_to(invoice, EVENT_CANCEL)
        invoice.remarks = f"{invoice.remarks}\nCancelled: {reason}".strip()
        await self._invoice_repo.update(invoice)
        return invoice
