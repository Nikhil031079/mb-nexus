"""Vendor invoice domain entities.

Domain model for the vendor invoice (Sprint 4.1 M6) and its line items.
A vendor invoice bills a supplier against an issued purchase order and
its goods receipt, capturing unit prices, taxes, and discounts. Follows
the same conventions as the other procurement aggregates: identity by ID,
UTC timestamps, dictionary serialization, and lifecycle statuses modelled
by the generic Lifecycle StateMachine.
"""

from __future__ import annotations

import uuid
from datetime import UTC, date, datetime
from enum import Enum


class VendorInvoiceStatus(Enum):
    """Vendor invoice lifecycle status."""

    DRAFT = "draft"
    APPROVED = "approved"
    PAID = "paid"
    CANCELLED = "cancelled"


class VendorInvoiceItem:
    """A single line item on a vendor invoice.

    References the purchase order line being billed (``po_item_id``) and
    records the billed quantity, unit price, and applicable tax rate. The
    line total and tax amount are derived from these values.
    """

    def __init__(
        self,
        po_item_id: str = "",
        product_id: str = "",
        description: str = "",
        quantity: float = 0.0,
        unit_price: float = 0.0,
        tax_rate: float = 0.0,
        remarks: str = "",
        vendor_invoice_id: str = "",
        id: str | None = None,
    ) -> None:
        self.id = id or uuid.uuid4().hex[:12]
        self.vendor_invoice_id = vendor_invoice_id
        self.po_item_id = po_item_id
        self.product_id = product_id
        self.description = description
        self.quantity = quantity
        self.unit_price = unit_price
        self.tax_rate = tax_rate
        self.remarks = remarks

    @property
    def line_total(self) -> float:
        """Billed line total (quantity × unit price), rounded to cents."""
        return round(self.quantity * self.unit_price, 2)

    @property
    def tax_amount(self) -> float:
        """Tax charge for this line, rounded to cents."""
        return round(self.line_total * self.tax_rate / 100.0, 2)

    @property
    def has_positive_quantity(self) -> bool:
        """Whether the billed quantity is positive."""
        return self.quantity > 0

    @property
    def has_non_negative_price(self) -> bool:
        """Whether the unit price is non-negative."""
        return self.unit_price >= 0

    def to_dict(self) -> dict[str, object]:
        """Serialize to a dictionary for API responses."""
        return {
            "id": self.id,
            "vendor_invoice_id": self.vendor_invoice_id,
            "po_item_id": self.po_item_id,
            "product_id": self.product_id,
            "description": self.description,
            "quantity": self.quantity,
            "unit_price": self.unit_price,
            "tax_rate": self.tax_rate,
            "line_total": self.line_total,
            "tax_amount": self.tax_amount,
            "remarks": self.remarks,
        }

    @classmethod
    def from_dict(cls, data: dict[str, object]) -> VendorInvoiceItem:
        """Build an item from a dictionary payload."""
        return cls(
            po_item_id=str(data.get("po_item_id", "")),
            product_id=str(data.get("product_id", "")),
            description=str(data.get("description", "")),
            quantity=float(data.get("quantity", 0) or 0),
            unit_price=float(data.get("unit_price", 0) or 0),
            tax_rate=float(data.get("tax_rate", 0) or 0),
            remarks=str(data.get("remarks", "")),
        )

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, VendorInvoiceItem):
            return NotImplemented
        return self.id == other.id

    def __hash__(self) -> int:
        return hash(self.id)

    def __repr__(self) -> str:
        return (
            f"VendorInvoiceItem(id={self.id!r}, product={self.product_id!r}, "
            f"quantity={self.quantity}, unit_price={self.unit_price})"
        )


class VendorInvoice:
    """Vendor invoice aggregate root.

    Represents a supplier's bill against an issued purchase order and its
    goods receipt. Its lifecycle (draft → approved → paid, cancellable)
    is governed by the generic Lifecycle StateMachine. The subtotal, tax,
    and grand total are derived from the line items and the invoice-level
    discount.
    """

    def __init__(
        self,
        invoice_number: str = "",
        supplier_id: str = "",
        po_id: str = "",
        grn_id: str = "",
        invoice_date: date | None = None,
        due_date: date | None = None,
        currency: str = "USD",
        status: VendorInvoiceStatus = VendorInvoiceStatus.DRAFT,
        discounts: float = 0.0,
        remarks: str = "",
        items: list[VendorInvoiceItem] | None = None,
        metadata: dict[str, str] | None = None,
        id: str | None = None,
    ) -> None:
        self.id = id or uuid.uuid4().hex[:12]
        self.invoice_number = invoice_number
        self.supplier_id = supplier_id
        self.po_id = po_id
        self.grn_id = grn_id
        self.invoice_date = invoice_date
        self.due_date = due_date
        self.currency = currency
        self.status = status
        self.discounts = discounts
        self.remarks = remarks
        self.items = list(items) if items else []
        self.metadata = dict(metadata) if metadata else {}
        self.created_at = datetime.now(UTC)
        self.updated_at = datetime.now(UTC)

    @property
    def subtotal(self) -> float:
        """Total billed amount across all line items before tax and discounts."""
        return round(sum(item.line_total for item in self.items), 2)

    @property
    def tax(self) -> float:
        """Total tax charge across all line items."""
        return round(sum(item.tax_amount for item in self.items), 2)

    @property
    def total(self) -> float:
        """Grand total after adding tax and subtracting discounts."""
        return round(self.subtotal + self.tax - self.discounts, 2)

    @property
    def item_count(self) -> int:
        """Number of line items."""
        return len(self.items)

    @property
    def is_draft(self) -> bool:
        return self.status == VendorInvoiceStatus.DRAFT

    @property
    def is_approved(self) -> bool:
        return self.status == VendorInvoiceStatus.APPROVED

    @property
    def is_paid(self) -> bool:
        return self.status == VendorInvoiceStatus.PAID

    @property
    def is_cancelled(self) -> bool:
        return self.status == VendorInvoiceStatus.CANCELLED

    @property
    def is_terminal(self) -> bool:
        """True if the vendor invoice is in a final state."""
        return self.status in (
            VendorInvoiceStatus.PAID,
            VendorInvoiceStatus.CANCELLED,
        )

    @property
    def all_items_have_positive_quantity(self) -> bool:
        """True when every line item carries a positive quantity."""
        return bool(self.items) and all(item.has_positive_quantity for item in self.items)

    def add_item(self, item: VendorInvoiceItem) -> None:
        """Add a line item to the vendor invoice."""
        item.vendor_invoice_id = self.id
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

    def set_items(self, items: list[VendorInvoiceItem]) -> None:
        """Replace the line items on the vendor invoice."""
        for item in items:
            item.vendor_invoice_id = self.id
        self.items = list(items)
        self.updated_at = datetime.now(UTC)

    def to_dict(self) -> dict[str, object]:
        """Serialize to a dictionary for API responses."""
        return {
            "id": self.id,
            "invoice_number": self.invoice_number,
            "supplier_id": self.supplier_id,
            "po_id": self.po_id,
            "grn_id": self.grn_id,
            "invoice_date": self.invoice_date.isoformat() if self.invoice_date else None,
            "due_date": self.due_date.isoformat() if self.due_date else None,
            "currency": self.currency,
            "status": self.status.value,
            "discounts": self.discounts,
            "remarks": self.remarks,
            "items": [item.to_dict() for item in self.items],
            "subtotal": self.subtotal,
            "tax": self.tax,
            "total": self.total,
            "item_count": self.item_count,
            "all_items_have_positive_quantity": self.all_items_have_positive_quantity,
            "metadata": self.metadata,
            "created_at": self.created_at.isoformat(),
            "updated_at": self.updated_at.isoformat(),
        }

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, VendorInvoice):
            return NotImplemented
        return self.id == other.id

    def __hash__(self) -> int:
        return hash(self.id)

    def __repr__(self) -> str:
        return (
            f"VendorInvoice(id={self.id!r}, invoice_number={self.invoice_number!r}, "
            f"po={self.po_id!r}, status={self.status.value})"
        )
