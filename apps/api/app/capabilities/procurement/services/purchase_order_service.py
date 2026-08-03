"""Purchase order domain service.

Pure business logic for the purchase order aggregate: number generation,
supplier and quotation validation, totals, and lifecycle operations
(create, issue, close, cancel). No API, workflow, approval, or intent
orchestration lives here — those arrive in later phases.
"""

from __future__ import annotations

from datetime import UTC, date, datetime

from app.capabilities.procurement.domain.entities import SupplierStatus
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
from app.capabilities.procurement.domain.rfq_entities import SupplierQuotationStatus
from app.capabilities.procurement.repositories.purchase_order_repo import (
    PurchaseOrderRepository,
)
from app.capabilities.procurement.repositories.supplier_quotation_repo import (
    SupplierQuotationRepository,
)
from app.capabilities.procurement.repositories.supplier_repo import SupplierRepository


def parse_po_date(raw: date | str | None) -> date | None:
    """Parse an ISO date string into a ``datetime.date``."""
    if raw is None or raw == "":
        return None
    if isinstance(raw, date):
        return raw
    return datetime.fromisoformat(raw).date() if "T" in raw else date.fromisoformat(raw)


class PurchaseOrderService:
    """Domain service for purchase order business rules."""

    def __init__(
        self,
        po_repo: PurchaseOrderRepository | None = None,
        supplier_repo: SupplierRepository | None = None,
        quotation_repo: SupplierQuotationRepository | None = None,
    ) -> None:
        self._po_repo = po_repo or PurchaseOrderRepository()
        self._supplier_repo = supplier_repo or SupplierRepository()
        self._quotation_repo = quotation_repo or SupplierQuotationRepository()

    @property
    def po_repo(self) -> PurchaseOrderRepository:
        """Access the purchase order repository."""
        return self._po_repo

    @property
    def supplier_repo(self) -> SupplierRepository:
        """Access the supplier repository."""
        return self._supplier_repo

    @property
    def quotation_repo(self) -> SupplierQuotationRepository:
        """Access the supplier quotation repository."""
        return self._quotation_repo

    # ------------------------------------------------------------------
    # Number generation
    # ------------------------------------------------------------------

    async def generate_po_number(self) -> str:
        """Generate the next PO number in the form PO-YYYYMMDD-XXXX."""
        date_part = datetime.now(UTC).strftime("%Y%m%d")
        sequence = (await self._po_repo.count()) + 1
        candidate = f"PO-{date_part}-{sequence:04d}"
        while await self._po_repo.po_number_exists(candidate):
            sequence += 1
            candidate = f"PO-{date_part}-{sequence:04d}"
        return candidate

    # ------------------------------------------------------------------
    # Validation
    # ------------------------------------------------------------------

    def validate_order_dates(
        self,
        order_date: date | str | None,
        expected_delivery: date | str | None,
    ) -> None:
        """Ensure purchase order dates are present and consistent.

        Raises:
            PurchaseOrderValidationError: If either date is missing,
                malformed, or the expected delivery is before the order date.
        """
        if order_date is None or order_date == "":
            raise PurchaseOrderValidationError("order_date is required")
        if expected_delivery is None or expected_delivery == "":
            raise PurchaseOrderValidationError("expected_delivery is required")
        try:
            ordered = parse_po_date(order_date)
            expected = parse_po_date(expected_delivery)
        except ValueError:
            raise PurchaseOrderValidationError(
                "order_date and expected_delivery must be valid ISO dates"
            ) from None
        assert ordered is not None and expected is not None
        if expected < ordered:
            raise PurchaseOrderValidationError(
                f"expected_delivery '{expected.isoformat()}' cannot be before "
                f"order_date '{ordered.isoformat()}'"
            )

    async def validate_supplier(self, supplier_id: str) -> None:
        """Ensure a supplier exists and is active before ordering from them.

        Raises:
            PurchaseOrderValidationError: If the supplier ID is missing.
            SupplierNotFoundError: If the supplier does not exist.
            InvalidSupplierStateError: If the supplier is not active.
        """
        if not supplier_id or not supplier_id.strip():
            raise PurchaseOrderValidationError("supplier_id is required")
        supplier = await self._supplier_repo.get_by_id(supplier_id.strip())
        if supplier is None:
            raise SupplierNotFoundError(f"Supplier '{supplier_id}' not found")
        if supplier.status != SupplierStatus.ACTIVE:
            raise InvalidSupplierStateError(
                f"Supplier '{supplier_id}' must be active to receive a purchase order"
            )

    async def validate_quotation(self, quotation_id: str) -> None:
        """Ensure a referenced quotation exists and has been accepted.

        Raises:
            PurchaseOrderValidationError: If the quotation ID is missing.
            SupplierQuotationNotFoundError: If the quotation does not exist.
            PurchaseOrderValidationError: If the quotation has not been accepted.
        """
        if not quotation_id or not quotation_id.strip():
            raise PurchaseOrderValidationError("quotation_id is required")
        quotation = await self._quotation_repo.get_by_id(quotation_id.strip())
        if quotation is None:
            raise SupplierQuotationNotFoundError(
                f"Supplier quotation '{quotation_id}' not found"
            )
        if quotation.status != SupplierQuotationStatus.ACCEPTED:
            raise PurchaseOrderValidationError(
                f"Quotation '{quotation_id}' must be accepted to raise a purchase order"
            )

    # ------------------------------------------------------------------
    # Purchase order calculations
    # ------------------------------------------------------------------

    @staticmethod
    def calculate_totals(purchase_order: PurchaseOrder) -> dict[str, float]:
        """Compute the totals for a purchase order from its line items.

        Returns subtotal, total discount, total tax, and the net total
        amount payable (subtotal - discount + tax).
        """
        subtotal = sum(item.line_total for item in purchase_order.items)
        total_discount = sum(item.discount_amount for item in purchase_order.items)
        total_tax = sum(item.tax_amount for item in purchase_order.items)
        return {
            "subtotal": subtotal,
            "total_discount": total_discount,
            "total_tax": total_tax,
            "total_amount": subtotal - total_discount + total_tax,
        }

    # ------------------------------------------------------------------
    # Purchase order lifecycle operations
    # ------------------------------------------------------------------

    async def _get_po(self, po_id: str) -> PurchaseOrder:
        """Fetch a purchase order by ID, raising PurchaseOrderNotFoundError."""
        po = await self._po_repo.get_by_id(po_id)
        if po is None:
            raise PurchaseOrderNotFoundError(f"Purchase order '{po_id}' not found")
        return po

    async def create_purchase_order(
        self,
        *,
        supplier_id: str,
        purchase_requisition_id: str = "",
        rfq_id: str = "",
        quotation_id: str = "",
        order_date: date | str | None = None,
        expected_delivery: date | str | None = None,
        currency: str = "USD",
        remarks: str = "",
        items: list[PurchaseOrderItem] | None = None,
        metadata: dict[str, str] | None = None,
    ) -> PurchaseOrder:
        """Create a new draft purchase order.

        Validates the supplier (and quotation when provided), generates
        the PO number, persists the draft, and returns the aggregate.

        Raises:
            PurchaseOrderValidationError: If the supplier ID is missing or
                the dates are inconsistent.
            SupplierNotFoundError: If the supplier does not exist.
            InvalidSupplierStateError: If the supplier is not active.
            SupplierQuotationNotFoundError: If the quotation does not exist.
        """
        await self.validate_supplier(supplier_id)
        if quotation_id:
            await self.validate_quotation(quotation_id)
        if order_date is not None or expected_delivery is not None:
            self.validate_order_dates(order_date, expected_delivery)
        po_number = await self.generate_po_number()
        po = PurchaseOrder(
            po_number=po_number,
            purchase_requisition_id=purchase_requisition_id,
            rfq_id=rfq_id,
            supplier_id=supplier_id.strip(),
            quotation_id=quotation_id,
            order_date=parse_po_date(order_date),
            expected_delivery=parse_po_date(expected_delivery),
            status=PurchaseOrderStatus.DRAFT,
            currency=currency,
            remarks=remarks,
            items=items,
            metadata=metadata,
        )
        await self._po_repo.add(po)
        return po

    async def issue_purchase_order(
        self,
        po_id: str,
        *,
        order_date: date | str | None = None,
        expected_delivery: date | str | None = None,
    ) -> PurchaseOrder:
        """Issue a draft purchase order to the supplier (DRAFT → ISSUED).

        Validates the dates, applies them, and transitions the purchase
        order into the issued state.

        Raises:
            PurchaseOrderNotFoundError: If the purchase order does not exist.
            PurchaseOrderValidationError: If the dates are missing or inconsistent.
            InvalidPurchaseOrderStateError: If the purchase order is not in DRAFT state.
        """
        self.validate_order_dates(order_date, expected_delivery)
        po = await self._get_po(po_id)
        if not po.is_draft:
            raise InvalidPurchaseOrderStateError(
                f"Cannot issue purchase order '{po_id}' in state '{po.status.value}'"
            )
        po.order_date = parse_po_date(order_date)
        po.expected_delivery = parse_po_date(expected_delivery)
        po.status = PurchaseOrderStatus.ISSUED
        po.updated_at = datetime.now(UTC)
        await self._po_repo.update(po)
        return po

    async def close_purchase_order(self, po_id: str) -> PurchaseOrder:
        """Close an issued or acknowledged purchase order as fulfilled.

        Raises:
            PurchaseOrderNotFoundError: If the purchase order does not exist.
            InvalidPurchaseOrderStateError: If the purchase order is not in
                ISSUED or ACKNOWLEDGED state.
        """
        po = await self._get_po(po_id)
        if not (po.is_issued or po.is_acknowledged):
            raise InvalidPurchaseOrderStateError(
                f"Cannot close purchase order '{po_id}' in state '{po.status.value}'"
            )
        po.status = PurchaseOrderStatus.CLOSED
        po.updated_at = datetime.now(UTC)
        await self._po_repo.update(po)
        return po

    async def cancel_purchase_order(self, po_id: str, *, reason: str = "") -> PurchaseOrder:
        """Cancel a draft or issued purchase order.

        Raises:
            PurchaseOrderNotFoundError: If the purchase order does not exist.
            InvalidPurchaseOrderStateError: If the purchase order is not in
                DRAFT or ISSUED state.
        """
        po = await self._get_po(po_id)
        if not (po.is_draft or po.is_issued):
            raise InvalidPurchaseOrderStateError(
                f"Cannot cancel purchase order '{po_id}' in state '{po.status.value}'"
            )
        po.status = PurchaseOrderStatus.CANCELLED
        po.remarks = f"{po.remarks}\nCancelled: {reason}".strip()
        po.updated_at = datetime.now(UTC)
        await self._po_repo.update(po)
        return po
