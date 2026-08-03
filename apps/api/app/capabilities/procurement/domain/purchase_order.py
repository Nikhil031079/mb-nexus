"""Purchase Order domain entities.

Domain model for the purchase order and its line items (Sprint 4.1 M4).
A purchase order is raised against an approved supplier quotation and
tracks the committed purchase through issue, acknowledgement, receiving,
and closure. Follows the same conventions as the other procurement
aggregates: identity by ID, UTC timestamps, dictionary serialization,
and percentage-based discount/tax line item arithmetic.
"""

from __future__ import annotations

import uuid
from datetime import UTC, date, datetime
from enum import Enum


class PurchaseOrderStatus(Enum):
    """Purchase order lifecycle status."""

    DRAFT = "draft"
    ISSUED = "issued"
    ACKNOWLEDGED = "acknowledged"
    PARTIALLY_RECEIVED = "partially_received"
    RECEIVED = "received"
    CANCELLED = "cancelled"
    CLOSED = "closed"


class PurchaseOrderItem:
    """A single line item on a purchase order.

    ``discount`` and ``tax`` are percentage values applied to the line
    total: the discount reduces the line, then tax is charged on the
    discounted amount. The unit price is the agreed price carried over
    from the accepted supplier quotation.
    """

    def __init__(
        self,
        product_id: str = "",
        description: str = "",
        quantity: float = 0.0,
        unit: str = "ea",
        unit_price: float = 0.0,
        discount: float = 0.0,
        tax: float = 0.0,
        remarks: str = "",
        purchase_order_id: str = "",
        id: str | None = None,
    ) -> None:
        self.id = id or uuid.uuid4().hex[:12]
        self.purchase_order_id = purchase_order_id
        self.product_id = product_id
        self.description = description
        self.quantity = quantity
        self.unit = unit
        self.unit_price = unit_price
        self.discount = discount
        self.tax = tax
        self.remarks = remarks

    @property
    def line_total(self) -> float:
        """Subtotal for this line item (quantity * unit price)."""
        return self.quantity * self.unit_price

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
            "purchase_order_id": self.purchase_order_id,
            "product_id": self.product_id,
            "description": self.description,
            "quantity": self.quantity,
            "unit": self.unit,
            "unit_price": self.unit_price,
            "discount": self.discount,
            "tax": self.tax,
            "line_total": self.line_total,
            "discount_amount": self.discount_amount,
            "tax_amount": self.tax_amount,
            "net_total": self.net_total,
            "remarks": self.remarks,
        }

    @classmethod
    def from_dict(cls, data: dict[str, object]) -> PurchaseOrderItem:
        """Build an item from a dictionary payload."""
        return cls(
            product_id=str(data.get("product_id", "")),
            description=str(data.get("description", "")),
            quantity=float(data.get("quantity", 0) or 0),
            unit=str(data.get("unit", "ea")),
            unit_price=float(data.get("unit_price", 0) or 0),
            discount=float(data.get("discount", 0) or 0),
            tax=float(data.get("tax", 0) or 0),
            remarks=str(data.get("remarks", "")),
        )

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, PurchaseOrderItem):
            return NotImplemented
        return self.id == other.id

    def __hash__(self) -> int:
        return hash(self.id)

    def __repr__(self) -> str:
        return (
            f"PurchaseOrderItem(id={self.id!r}, product={self.product_id!r}, "
            f"qty={self.quantity})"
        )


class PurchaseOrder:
    """Purchase order aggregate root.

    Represents a commitment to purchase goods or services from a
    supplier, typically raised from an accepted supplier quotation. Its
    lifecycle statuses are modelled by the generic Lifecycle StateMachine
    in a later phase.
    """

    def __init__(
        self,
        po_number: str = "",
        purchase_requisition_id: str = "",
        rfq_id: str = "",
        supplier_id: str = "",
        quotation_id: str = "",
        order_date: date | None = None,
        expected_delivery: date | None = None,
        status: PurchaseOrderStatus = PurchaseOrderStatus.DRAFT,
        currency: str = "USD",
        remarks: str = "",
        items: list[PurchaseOrderItem] | None = None,
        metadata: dict[str, str] | None = None,
        id: str | None = None,
    ) -> None:
        self.id = id or uuid.uuid4().hex[:12]
        self.po_number = po_number
        self.purchase_requisition_id = purchase_requisition_id
        self.rfq_id = rfq_id
        self.supplier_id = supplier_id
        self.quotation_id = quotation_id
        self.order_date = order_date
        self.expected_delivery = expected_delivery
        self.status = status
        self.currency = currency
        self.remarks = remarks
        self.items = list(items) if items else []
        self.metadata = dict(metadata) if metadata else {}
        self.created_at = datetime.now(UTC)
        self.updated_at = datetime.now(UTC)

    @property
    def subtotal(self) -> float:
        """Sum of the line totals (before discount and tax)."""
        return sum(item.line_total for item in self.items)

    @property
    def total_discount(self) -> float:
        """Total discount across all line items."""
        return sum(item.discount_amount for item in self.items)

    @property
    def total_tax(self) -> float:
        """Total tax across all line items, charged on discounted amounts."""
        return sum(item.tax_amount for item in self.items)

    @property
    def total_amount(self) -> float:
        """Net amount payable for the purchase order (subtotal - discount + tax)."""
        return self.subtotal - self.total_discount + self.total_tax

    @property
    def item_count(self) -> int:
        """Number of line items."""
        return len(self.items)

    @property
    def is_draft(self) -> bool:
        return self.status == PurchaseOrderStatus.DRAFT

    @property
    def is_issued(self) -> bool:
        return self.status == PurchaseOrderStatus.ISSUED

    @property
    def is_acknowledged(self) -> bool:
        return self.status == PurchaseOrderStatus.ACKNOWLEDGED

    @property
    def is_partially_received(self) -> bool:
        return self.status == PurchaseOrderStatus.PARTIALLY_RECEIVED

    @property
    def is_received(self) -> bool:
        return self.status == PurchaseOrderStatus.RECEIVED

    @property
    def is_cancelled(self) -> bool:
        return self.status == PurchaseOrderStatus.CANCELLED

    @property
    def is_closed(self) -> bool:
        return self.status == PurchaseOrderStatus.CLOSED

    @property
    def is_terminal(self) -> bool:
        """True if the purchase order is in a final state."""
        return self.status in (
            PurchaseOrderStatus.CANCELLED,
            PurchaseOrderStatus.CLOSED,
        )

    def add_item(self, item: PurchaseOrderItem) -> None:
        """Add a line item to the purchase order."""
        item.purchase_order_id = self.id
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

    def set_items(self, items: list[PurchaseOrderItem]) -> None:
        """Replace the line items on the purchase order."""
        for item in items:
            item.purchase_order_id = self.id
        self.items = list(items)
        self.updated_at = datetime.now(UTC)

    def to_dict(self) -> dict[str, object]:
        """Serialize to a dictionary for API responses."""
        return {
            "id": self.id,
            "po_number": self.po_number,
            "purchase_requisition_id": self.purchase_requisition_id,
            "rfq_id": self.rfq_id,
            "supplier_id": self.supplier_id,
            "quotation_id": self.quotation_id,
            "order_date": self.order_date.isoformat() if self.order_date else None,
            "expected_delivery": self.expected_delivery.isoformat()
            if self.expected_delivery
            else None,
            "status": self.status.value,
            "currency": self.currency,
            "remarks": self.remarks,
            "items": [item.to_dict() for item in self.items],
            "subtotal": self.subtotal,
            "total_discount": self.total_discount,
            "total_tax": self.total_tax,
            "total_amount": self.total_amount,
            "item_count": self.item_count,
            "metadata": self.metadata,
            "created_at": self.created_at.isoformat(),
            "updated_at": self.updated_at.isoformat(),
        }

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, PurchaseOrder):
            return NotImplemented
        return self.id == other.id

    def __hash__(self) -> int:
        return hash(self.id)

    def __repr__(self) -> str:
        return (
            f"PurchaseOrder(id={self.id!r}, po_number={self.po_number!r}, "
            f"supplier={self.supplier_id!r}, status={self.status.value})"
        )
