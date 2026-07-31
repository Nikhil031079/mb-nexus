"""RFQ (Request for Quotation) domain entities.

Domain model for the Request for Quotation and its supplier quotations
(Sprint 4.1 M3). Follows the same conventions as the other procurement
aggregates: identity by ID, UTC timestamps, dictionary serialization,
and percentage-based discount/tax line item arithmetic.
"""

from __future__ import annotations

import uuid
from datetime import UTC, date, datetime
from enum import Enum


class RFQStatus(Enum):
    """RFQ lifecycle status."""

    DRAFT = "draft"
    ISSUED = "issued"
    OPEN = "open"
    CLOSED = "closed"
    UNDER_EVALUATION = "under_evaluation"
    AWARDED = "awarded"
    CANCELLED = "cancelled"


class SupplierQuotationStatus(Enum):
    """Supplier quotation lifecycle status."""

    SUBMITTED = "submitted"
    UNDER_EVALUATION = "under_evaluation"
    ACCEPTED = "accepted"
    REJECTED = "rejected"


class RFQItem:
    """A single line item on an RFQ.

    Carries the product reference, requested quantity, and an estimated
    unit price used to gauge the expected spend for the RFQ.
    """

    def __init__(
        self,
        product_id: str = "",
        description: str = "",
        quantity: float = 0.0,
        unit: str = "ea",
        estimated_price: float = 0.0,
        remarks: str = "",
        rfq_id: str = "",
        id: str | None = None,
    ) -> None:
        self.id = id or uuid.uuid4().hex[:12]
        self.rfq_id = rfq_id
        self.product_id = product_id
        self.description = description
        self.quantity = quantity
        self.unit = unit
        self.estimated_price = estimated_price
        self.remarks = remarks

    @property
    def line_total(self) -> float:
        """Subtotal for this line item (quantity * estimated unit price)."""
        return self.quantity * self.estimated_price

    def to_dict(self) -> dict[str, object]:
        """Serialize to a dictionary for API responses."""
        return {
            "id": self.id,
            "rfq_id": self.rfq_id,
            "product_id": self.product_id,
            "description": self.description,
            "quantity": self.quantity,
            "unit": self.unit,
            "estimated_price": self.estimated_price,
            "line_total": self.line_total,
            "remarks": self.remarks,
        }

    @classmethod
    def from_dict(cls, data: dict[str, object]) -> RFQItem:
        """Build an item from a dictionary payload."""
        return cls(
            product_id=str(data.get("product_id", "")),
            description=str(data.get("description", "")),
            quantity=float(data.get("quantity", 0) or 0),
            unit=str(data.get("unit", "ea")),
            estimated_price=float(data.get("estimated_price", 0) or 0),
            remarks=str(data.get("remarks", "")),
        )

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, RFQItem):
            return NotImplemented
        return self.id == other.id

    def __hash__(self) -> int:
        return hash(self.id)

    def __repr__(self) -> str:
        return f"RFQItem(id={self.id!r}, product={self.product_id!r}, qty={self.quantity})"


class RFQ:
    """RFQ aggregate root.

    Represents a request for quotations issued to suppliers for the line
    items on an approved purchase requisition. Its lifecycle statuses are
    modelled by the generic Lifecycle StateMachine in a later phase.
    """

    def __init__(
        self,
        rfq_number: str = "",
        purchase_requisition_id: str = "",
        title: str = "",
        description: str = "",
        issue_date: date | None = None,
        closing_date: date | None = None,
        status: RFQStatus = RFQStatus.DRAFT,
        currency: str = "USD",
        remarks: str = "",
        items: list[RFQItem] | None = None,
        metadata: dict[str, str] | None = None,
        id: str | None = None,
    ) -> None:
        self.id = id or uuid.uuid4().hex[:12]
        self.rfq_number = rfq_number
        self.purchase_requisition_id = purchase_requisition_id
        self.title = title
        self.description = description
        self.issue_date = issue_date
        self.closing_date = closing_date
        self.status = status
        self.currency = currency
        self.remarks = remarks
        self.items = list(items) if items else []
        self.metadata = dict(metadata) if metadata else {}
        self.created_at = datetime.now(UTC)
        self.updated_at = datetime.now(UTC)

    @property
    def total_estimated_amount(self) -> float:
        """Total estimated value of all line items."""
        return sum(item.line_total for item in self.items)

    @property
    def item_count(self) -> int:
        """Number of line items."""
        return len(self.items)

    @property
    def is_draft(self) -> bool:
        return self.status == RFQStatus.DRAFT

    @property
    def is_issued(self) -> bool:
        return self.status == RFQStatus.ISSUED

    @property
    def is_open(self) -> bool:
        return self.status == RFQStatus.OPEN

    @property
    def is_closed(self) -> bool:
        return self.status == RFQStatus.CLOSED

    @property
    def is_under_evaluation(self) -> bool:
        return self.status == RFQStatus.UNDER_EVALUATION

    @property
    def is_awarded(self) -> bool:
        return self.status == RFQStatus.AWARDED

    @property
    def is_cancelled(self) -> bool:
        return self.status == RFQStatus.CANCELLED

    @property
    def is_terminal(self) -> bool:
        """True if the RFQ is in a final state."""
        return self.status in (
            RFQStatus.CLOSED,
            RFQStatus.AWARDED,
            RFQStatus.CANCELLED,
        )

    def add_item(self, item: RFQItem) -> None:
        """Add a line item to the RFQ."""
        self.items.append(item)
        self.updated_at = datetime.now(UTC)

    def remove_item(self, item_id: str) -> bool:
        """Remove a line item by ID."""
        before = len(self.items)
        self.items = [i for i in self.items if i.id != item_id]
        changed = len(self.items) != before
        if changed:
            self.updated_at = datetime.now(UTC)
        return changed

    def set_items(self, items: list[RFQItem]) -> None:
        """Replace the line items on the RFQ."""
        self.items = list(items)
        self.updated_at = datetime.now(UTC)

    def to_dict(self) -> dict[str, object]:
        """Serialize to a dictionary for API responses."""
        return {
            "id": self.id,
            "rfq_number": self.rfq_number,
            "purchase_requisition_id": self.purchase_requisition_id,
            "title": self.title,
            "description": self.description,
            "issue_date": self.issue_date.isoformat() if self.issue_date else None,
            "closing_date": self.closing_date.isoformat() if self.closing_date else None,
            "status": self.status.value,
            "currency": self.currency,
            "remarks": self.remarks,
            "items": [item.to_dict() for item in self.items],
            "total_estimated_amount": self.total_estimated_amount,
            "item_count": self.item_count,
            "metadata": self.metadata,
            "created_at": self.created_at.isoformat(),
            "updated_at": self.updated_at.isoformat(),
        }

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, RFQ):
            return NotImplemented
        return self.id == other.id

    def __hash__(self) -> int:
        return hash(self.id)

    def __repr__(self) -> str:
        return f"RFQ(id={self.id!r}, rfq_number={self.rfq_number!r}, status={self.status.value})"


class SupplierQuotationItem:
    """A single quoted line on a supplier quotation.

    ``discount`` and ``tax`` are percentage values applied to the quoted
    line total: the discount reduces the line, then tax is charged on the
    discounted amount.
    """

    def __init__(
        self,
        product_id: str = "",
        quoted_price: float = 0.0,
        discount: float = 0.0,
        tax: float = 0.0,
        quantity: float = 0.0,
        remarks: str = "",
        quotation_id: str = "",
        id: str | None = None,
    ) -> None:
        self.id = id or uuid.uuid4().hex[:12]
        self.quotation_id = quotation_id
        self.product_id = product_id
        self.quoted_price = quoted_price
        self.discount = discount
        self.tax = tax
        self.quantity = quantity
        self.remarks = remarks

    @property
    def line_total(self) -> float:
        """Subtotal for this quoted line (quantity * quoted unit price)."""
        return self.quantity * self.quoted_price

    @property
    def discount_amount(self) -> float:
        """Discount amount for this line (percentage based)."""
        return self.line_total * self.discount / 100.0

    @property
    def tax_amount(self) -> float:
        """Tax amount for this line, charged on the discounted amount."""
        return (self.line_total - self.discount_amount) * self.tax / 100.0

    @property
    def net_total(self) -> float:
        """Net amount for this line including tax."""
        return self.line_total - self.discount_amount + self.tax_amount

    def to_dict(self) -> dict[str, object]:
        """Serialize to a dictionary for API responses."""
        return {
            "id": self.id,
            "quotation_id": self.quotation_id,
            "product_id": self.product_id,
            "quoted_price": self.quoted_price,
            "discount": self.discount,
            "tax": self.tax,
            "quantity": self.quantity,
            "line_total": self.line_total,
            "discount_amount": self.discount_amount,
            "tax_amount": self.tax_amount,
            "net_total": self.net_total,
            "remarks": self.remarks,
        }

    @classmethod
    def from_dict(cls, data: dict[str, object]) -> SupplierQuotationItem:
        """Build an item from a dictionary payload."""
        return cls(
            product_id=str(data.get("product_id", "")),
            quoted_price=float(data.get("quoted_price", 0) or 0),
            discount=float(data.get("discount", 0) or 0),
            tax=float(data.get("tax", 0) or 0),
            quantity=float(data.get("quantity", 0) or 0),
            remarks=str(data.get("remarks", "")),
        )

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, SupplierQuotationItem):
            return NotImplemented
        return self.id == other.id

    def __hash__(self) -> int:
        return hash(self.id)

    def __repr__(self) -> str:
        return (
            f"SupplierQuotationItem(id={self.id!r}, product={self.product_id!r}, "
            f"qty={self.quantity})"
        )


class SupplierQuotation:
    """Supplier quotation aggregate root.

    A quotation is a supplier's priced response to an RFQ. ``total_amount``
    is the agreed/persisted total; line-level totals are computed by
    ``RFQService.calculate_quotation_totals``.
    """

    def __init__(
        self,
        rfq_id: str = "",
        supplier_id: str = "",
        quotation_number: str = "",
        submission_date: date | None = None,
        currency: str = "USD",
        total_amount: float = 0.0,
        delivery_days: int = 0,
        payment_terms: str = "",
        status: SupplierQuotationStatus = SupplierQuotationStatus.SUBMITTED,
        remarks: str = "",
        items: list[SupplierQuotationItem] | None = None,
        id: str | None = None,
    ) -> None:
        self.id = id or uuid.uuid4().hex[:12]
        self.rfq_id = rfq_id
        self.supplier_id = supplier_id
        self.quotation_number = quotation_number
        self.submission_date = submission_date
        self.currency = currency
        self.total_amount = total_amount
        self.delivery_days = delivery_days
        self.payment_terms = payment_terms
        self.status = status
        self.remarks = remarks
        self.items = list(items) if items else []
        self.created_at = datetime.now(UTC)
        self.updated_at = datetime.now(UTC)

    @property
    def subtotal(self) -> float:
        """Sum of the quoted line totals (before discount and tax)."""
        return sum(item.line_total for item in self.items)

    @property
    def item_count(self) -> int:
        """Number of quoted line items."""
        return len(self.items)

    @property
    def is_submitted(self) -> bool:
        return self.status == SupplierQuotationStatus.SUBMITTED

    @property
    def is_under_evaluation(self) -> bool:
        return self.status == SupplierQuotationStatus.UNDER_EVALUATION

    @property
    def is_accepted(self) -> bool:
        return self.status == SupplierQuotationStatus.ACCEPTED

    @property
    def is_rejected(self) -> bool:
        return self.status == SupplierQuotationStatus.REJECTED

    @property
    def is_terminal(self) -> bool:
        """True if the quotation is in a final state."""
        return self.status in (
            SupplierQuotationStatus.ACCEPTED,
            SupplierQuotationStatus.REJECTED,
        )

    def add_item(self, item: SupplierQuotationItem) -> None:
        """Add a quoted line item to the quotation."""
        self.items.append(item)
        self.updated_at = datetime.now(UTC)

    def remove_item(self, item_id: str) -> bool:
        """Remove a quoted line item by ID."""
        before = len(self.items)
        self.items = [i for i in self.items if i.id != item_id]
        changed = len(self.items) != before
        if changed:
            self.updated_at = datetime.now(UTC)
        return changed

    def set_items(self, items: list[SupplierQuotationItem]) -> None:
        """Replace the quoted line items on the quotation."""
        self.items = list(items)
        self.updated_at = datetime.now(UTC)

    def to_dict(self) -> dict[str, object]:
        """Serialize to a dictionary for API responses."""
        return {
            "id": self.id,
            "rfq_id": self.rfq_id,
            "supplier_id": self.supplier_id,
            "quotation_number": self.quotation_number,
            "submission_date": self.submission_date.isoformat() if self.submission_date else None,
            "currency": self.currency,
            "total_amount": self.total_amount,
            "delivery_days": self.delivery_days,
            "payment_terms": self.payment_terms,
            "status": self.status.value,
            "remarks": self.remarks,
            "items": [item.to_dict() for item in self.items],
            "subtotal": self.subtotal,
            "item_count": self.item_count,
            "created_at": self.created_at.isoformat(),
            "updated_at": self.updated_at.isoformat(),
        }

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, SupplierQuotation):
            return NotImplemented
        return self.id == other.id

    def __hash__(self) -> int:
        return hash(self.id)

    def __repr__(self) -> str:
        return (
            f"SupplierQuotation(id={self.id!r}, number={self.quotation_number!r}, "
            f"supplier={self.supplier_id!r}, status={self.status.value})"
        )
