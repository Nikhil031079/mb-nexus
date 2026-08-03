"""Goods Receipt domain entities.

Domain model for the goods receipt (Sprint 4.1 M5) and its line items.
A goods receipt records the physical receipt of goods against an issued
purchase order, capturing the received, accepted, and rejected quantities
per purchase order line. Follows the same conventions as the other
procurement aggregates: identity by ID, UTC timestamps, dictionary
serialization, and lifecycle statuses modelled by the generic Lifecycle
StateMachine.
"""

from __future__ import annotations

import uuid
from datetime import UTC, date, datetime
from enum import Enum


class GoodsReceiptStatus(Enum):
    """Goods receipt lifecycle status."""

    DRAFT = "draft"
    RECEIVED = "received"
    COMPLETED = "completed"
    CANCELLED = "cancelled"


class GoodsReceiptItem:
    """A single line item on a goods receipt.

    References the purchase order line being received (``po_item_id``)
    and records how much of the ordered quantity was received, accepted,
    and rejected. The accepted and rejected quantities must not exceed
    the received quantity.
    """

    def __init__(
        self,
        po_item_id: str = "",
        product_id: str = "",
        description: str = "",
        quantity_ordered: float = 0.0,
        quantity_received: float = 0.0,
        quantity_accepted: float = 0.0,
        quantity_rejected: float = 0.0,
        unit: str = "ea",
        remarks: str = "",
        goods_receipt_id: str = "",
        id: str | None = None,
    ) -> None:
        self.id = id or uuid.uuid4().hex[:12]
        self.goods_receipt_id = goods_receipt_id
        self.po_item_id = po_item_id
        self.product_id = product_id
        self.description = description
        self.quantity_ordered = quantity_ordered
        self.quantity_received = quantity_received
        self.quantity_accepted = quantity_accepted
        self.quantity_rejected = quantity_rejected
        self.unit = unit
        self.remarks = remarks

    @property
    def is_fully_received(self) -> bool:
        """Whether the received quantity meets the ordered quantity."""
        return self.quantity_received >= self.quantity_ordered

    @property
    def is_partially_received(self) -> bool:
        """Whether only part of the ordered quantity has been received."""
        return 0 < self.quantity_received < self.quantity_ordered

    @property
    def has_rejection(self) -> bool:
        """Whether any received quantity was rejected."""
        return self.quantity_rejected > 0

    @property
    def rejection_rate(self) -> float:
        """Percentage of the received quantity that was rejected."""
        if self.quantity_received <= 0:
            return 0.0
        return self.quantity_rejected * 100.0 / self.quantity_received

    def to_dict(self) -> dict[str, object]:
        """Serialize to a dictionary for API responses."""
        return {
            "id": self.id,
            "goods_receipt_id": self.goods_receipt_id,
            "po_item_id": self.po_item_id,
            "product_id": self.product_id,
            "description": self.description,
            "quantity_ordered": self.quantity_ordered,
            "quantity_received": self.quantity_received,
            "quantity_accepted": self.quantity_accepted,
            "quantity_rejected": self.quantity_rejected,
            "unit": self.unit,
            "is_fully_received": self.is_fully_received,
            "is_partially_received": self.is_partially_received,
            "has_rejection": self.has_rejection,
            "rejection_rate": self.rejection_rate,
            "remarks": self.remarks,
        }

    @classmethod
    def from_dict(cls, data: dict[str, object]) -> GoodsReceiptItem:
        """Build an item from a dictionary payload."""
        return cls(
            po_item_id=str(data.get("po_item_id", "")),
            product_id=str(data.get("product_id", "")),
            description=str(data.get("description", "")),
            quantity_ordered=float(data.get("quantity_ordered", 0) or 0),
            quantity_received=float(data.get("quantity_received", 0) or 0),
            quantity_accepted=float(data.get("quantity_accepted", 0) or 0),
            quantity_rejected=float(data.get("quantity_rejected", 0) or 0),
            unit=str(data.get("unit", "ea")),
            remarks=str(data.get("remarks", "")),
        )

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, GoodsReceiptItem):
            return NotImplemented
        return self.id == other.id

    def __hash__(self) -> int:
        return hash(self.id)

    def __repr__(self) -> str:
        return (
            f"GoodsReceiptItem(id={self.id!r}, product={self.product_id!r}, "
            f"received={self.quantity_received})"
        )


class GoodsReceipt:
    """Goods receipt aggregate root.

    Represents the physical receipt of goods against an issued purchase
    order at a warehouse. Its lifecycle (draft → received → completed,
    cancellable) is governed by the generic Lifecycle StateMachine.
    """

    def __init__(
        self,
        grn_number: str = "",
        po_id: str = "",
        supplier_id: str = "",
        warehouse_id: str = "",
        received_date: date | None = None,
        status: GoodsReceiptStatus = GoodsReceiptStatus.DRAFT,
        remarks: str = "",
        items: list[GoodsReceiptItem] | None = None,
        metadata: dict[str, str] | None = None,
        id: str | None = None,
    ) -> None:
        self.id = id or uuid.uuid4().hex[:12]
        self.grn_number = grn_number
        self.po_id = po_id
        self.supplier_id = supplier_id
        self.warehouse_id = warehouse_id
        self.received_date = received_date
        self.status = status
        self.remarks = remarks
        self.items = list(items) if items else []
        self.metadata = dict(metadata) if metadata else {}
        self.created_at = datetime.now(UTC)
        self.updated_at = datetime.now(UTC)

    @property
    def total_received(self) -> float:
        """Total received quantity across all line items."""
        return sum(item.quantity_received for item in self.items)

    @property
    def total_accepted(self) -> float:
        """Total accepted quantity across all line items."""
        return sum(item.quantity_accepted for item in self.items)

    @property
    def total_rejected(self) -> float:
        """Total rejected quantity across all line items."""
        return sum(item.quantity_rejected for item in self.items)

    @property
    def item_count(self) -> int:
        """Number of line items."""
        return len(self.items)

    @property
    def is_draft(self) -> bool:
        return self.status == GoodsReceiptStatus.DRAFT

    @property
    def is_received(self) -> bool:
        return self.status == GoodsReceiptStatus.RECEIVED

    @property
    def is_completed(self) -> bool:
        return self.status == GoodsReceiptStatus.COMPLETED

    @property
    def is_cancelled(self) -> bool:
        return self.status == GoodsReceiptStatus.CANCELLED

    @property
    def is_terminal(self) -> bool:
        """True if the goods receipt is in a final state."""
        return self.status in (
            GoodsReceiptStatus.COMPLETED,
            GoodsReceiptStatus.CANCELLED,
        )

    @property
    def all_items_fully_received(self) -> bool:
        """True when every line item has been fully received."""
        return bool(self.items) and all(item.is_fully_received for item in self.items)

    def add_item(self, item: GoodsReceiptItem) -> None:
        """Add a line item to the goods receipt."""
        item.goods_receipt_id = self.id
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

    def set_items(self, items: list[GoodsReceiptItem]) -> None:
        """Replace the line items on the goods receipt."""
        for item in items:
            item.goods_receipt_id = self.id
        self.items = list(items)
        self.updated_at = datetime.now(UTC)

    def to_dict(self) -> dict[str, object]:
        """Serialize to a dictionary for API responses."""
        return {
            "id": self.id,
            "grn_number": self.grn_number,
            "po_id": self.po_id,
            "supplier_id": self.supplier_id,
            "warehouse_id": self.warehouse_id,
            "received_date": self.received_date.isoformat() if self.received_date else None,
            "status": self.status.value,
            "remarks": self.remarks,
            "items": [item.to_dict() for item in self.items],
            "total_received": self.total_received,
            "total_accepted": self.total_accepted,
            "total_rejected": self.total_rejected,
            "item_count": self.item_count,
            "all_items_fully_received": self.all_items_fully_received,
            "metadata": self.metadata,
            "created_at": self.created_at.isoformat(),
            "updated_at": self.updated_at.isoformat(),
        }

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, GoodsReceipt):
            return NotImplemented
        return self.id == other.id

    def __hash__(self) -> int:
        return hash(self.id)

    def __repr__(self) -> str:
        return (
            f"GoodsReceipt(id={self.id!r}, grn_number={self.grn_number!r}, "
            f"po={self.po_id!r}, status={self.status.value})"
        )
