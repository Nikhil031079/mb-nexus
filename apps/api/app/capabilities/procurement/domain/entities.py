"""Procurement domain entities.

Core domain model for the Procurement capability.
"""

from __future__ import annotations

import uuid
from datetime import UTC, date, datetime
from enum import Enum


class SupplierStatus(Enum):
    """Supplier lifecycle status."""

    PENDING_APPROVAL = "pending_approval"
    ACTIVE = "active"
    INACTIVE = "inactive"
    BLACKLISTED = "blacklisted"


class SupplierCategory(Enum):
    """Supplier type category."""

    PRODUCT = "product"
    SERVICE = "service"
    RAW_MATERIAL = "raw_material"
    LOGISTICS = "logistics"


class Supplier:
    """Procurement supplier entity.

    Represents a vendor the business sources goods or services from.
    Carries commercial details (payment terms, credit limit, lead time)
    that drive policy evaluation during the supplier creation intent
    pipeline.
    """

    def __init__(
        self,
        company_name: str,
        legal_name: str = "",
        contact_name: str = "",
        email: str = "",
        phone: str = "",
        website: str = "",
        gst_number: str = "",
        tax_id: str = "",
        address: str = "",
        city: str = "",
        state: str = "",
        country: str = "",
        postal_code: str = "",
        currency: str = "USD",
        payment_terms: str = "net_30",
        credit_limit: float = 0.0,
        lead_time_days: int = 0,
        category: SupplierCategory = SupplierCategory.PRODUCT,
        status: SupplierStatus = SupplierStatus.PENDING_APPROVAL,
        is_certified: bool = False,
        notes: str = "",
        tags: list[str] | None = None,
        metadata: dict[str, str] | None = None,
        id: str | None = None,
    ) -> None:
        self.id = id or uuid.uuid4().hex[:12]
        self.company_name = company_name.strip()
        self.legal_name = legal_name.strip() or self.company_name
        self.contact_name = contact_name
        self.email = email
        self.phone = phone
        self.website = website
        self.gst_number = gst_number.strip()
        self.tax_id = tax_id.strip()
        self.address = address
        self.city = city
        self.state = state
        self.country = country
        self.postal_code = postal_code
        self.currency = currency
        self.payment_terms = payment_terms
        self.credit_limit = credit_limit
        self.lead_time_days = lead_time_days
        self.category = category
        self.status = status
        self.is_certified = is_certified
        self.notes = notes
        self.tags = list(tags) if tags else []
        self.metadata = dict(metadata) if metadata else {}
        self.created_at = datetime.now(UTC)
        self.updated_at = datetime.now(UTC)

    @property
    def is_active(self) -> bool:
        """Whether the supplier is currently active."""
        return self.status == SupplierStatus.ACTIVE

    def mark_pending(self) -> None:
        """Mark the supplier as pending approval."""
        self.status = SupplierStatus.PENDING_APPROVAL
        self.updated_at = datetime.now(UTC)

    def activate(self) -> None:
        """Activate the supplier."""
        self.status = SupplierStatus.ACTIVE
        self.updated_at = datetime.now(UTC)

    def deactivate(self) -> None:
        """Deactivate the supplier."""
        self.status = SupplierStatus.INACTIVE
        self.updated_at = datetime.now(UTC)

    def blacklist(self) -> None:
        """Blacklist the supplier."""
        self.status = SupplierStatus.BLACKLISTED
        self.updated_at = datetime.now(UTC)

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, Supplier):
            return NotImplemented
        return self.id == other.id

    def __hash__(self) -> int:
        return hash(self.id)

    def __repr__(self) -> str:
        return f"Supplier(id={self.id!r}, company={self.company_name!r})"


class PurchaseRequisitionStatus(Enum):
    """Purchase requisition lifecycle status.

    The requisition moves through these states as it is drafted,
    submitted, reviewed, and (optionally) converted into an RFQ.
    """

    DRAFT = "draft"
    SUBMITTED = "submitted"
    UNDER_REVIEW = "under_review"
    APPROVED = "approved"
    REJECTED = "rejected"
    CANCELLED = "cancelled"
    CONVERTED_TO_RFQ = "converted_to_rfq"


class PurchaseRequisitionPriority(Enum):
    """Purchase requisition priority levels."""

    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    URGENT = "urgent"


class Department:
    """Reference entity for a department that raises requisitions.

    Departments are lightweight reference data used by the policy engine
    to validate that a requisition references a real department.
    """

    def __init__(
        self,
        name: str,
        code: str = "",
        description: str = "",
        is_active: bool = True,
        id: str | None = None,
    ) -> None:
        self.id = id or uuid.uuid4().hex[:12]
        self.name = name.strip()
        self.code = code.strip()
        self.description = description
        self.is_active = is_active
        self.created_at = datetime.now(UTC)
        self.updated_at = datetime.now(UTC)

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, Department):
            return NotImplemented
        return self.id == other.id

    def __hash__(self) -> int:
        return hash(self.id)

    def __repr__(self) -> str:
        return f"Department(id={self.id!r}, name={self.name!r})"


class Warehouse:
    """Reference entity for a receiving warehouse.

    Warehouses are lightweight reference data used by the policy engine
    to validate that a requisition references a real warehouse.
    """

    def __init__(
        self,
        name: str,
        code: str = "",
        location: str = "",
        is_active: bool = True,
        id: str | None = None,
    ) -> None:
        self.id = id or uuid.uuid4().hex[:12]
        self.name = name.strip()
        self.code = code.strip()
        self.location = location
        self.is_active = is_active
        self.created_at = datetime.now(UTC)
        self.updated_at = datetime.now(UTC)

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, Warehouse):
            return NotImplemented
        return self.id == other.id

    def __hash__(self) -> int:
        return hash(self.id)

    def __repr__(self) -> str:
        return f"Warehouse(id={self.id!r}, name={self.name!r})"


class PurchaseRequisitionItem:
    """A single line item on a purchase requisition.

    Carries the product reference, requested quantity, and an estimated
    unit price used to compute the requisition totals.
    """

    def __init__(
        self,
        product_id: str = "",
        description: str = "",
        quantity: float = 0.0,
        unit: str = "ea",
        estimated_price: float = 0.0,
        tax: float = 0.0,
        id: str | None = None,
    ) -> None:
        self.id = id or uuid.uuid4().hex[:12]
        self.product_id = product_id
        self.description = description
        self.quantity = quantity
        self.unit = unit
        self.estimated_price = estimated_price
        self.tax = tax

    @property
    def line_total(self) -> float:
        """Subtotal for this line item (quantity * unit price)."""
        return self.quantity * self.estimated_price

    @property
    def tax_amount(self) -> float:
        """Tax amount for this line item (percentage based)."""
        return self.line_total * self.tax / 100.0

    def to_dict(self) -> dict[str, object]:
        """Serialize to a dictionary for API responses."""
        return {
            "id": self.id,
            "product_id": self.product_id,
            "description": self.description,
            "quantity": self.quantity,
            "unit": self.unit,
            "estimated_price": self.estimated_price,
            "tax": self.tax,
            "line_total": self.line_total,
            "tax_amount": self.tax_amount,
        }

    @classmethod
    def from_dict(cls, data: dict[str, object]) -> PurchaseRequisitionItem:
        """Build an item from a dictionary payload."""
        return cls(
            product_id=str(data.get("product_id", "")),
            description=str(data.get("description", "")),
            quantity=float(data.get("quantity", 0) or 0),
            unit=str(data.get("unit", "ea")),
            estimated_price=float(data.get("estimated_price", 0) or 0),
            tax=float(data.get("tax", 0) or 0),
        )

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, PurchaseRequisitionItem):
            return NotImplemented
        return self.id == other.id

    def __hash__(self) -> int:
        return hash(self.id)

    def __repr__(self) -> str:
        return f"PurchaseRequisitionItem(id={self.id!r}, product={self.product_id!r}, qty={self.quantity})"


class PurchaseRequisition:
    """Purchase requisition aggregate root.

    Represents a request to procure goods or services on behalf of a
    department. Its lifecycle is governed by the generic lifecycle
    StateMachine (see ``workflow/purchase_requisition_lifecycle.py``).
    """

    def __init__(
        self,
        pr_number: str = "",
        requestor_id: str = "",
        department_id: str = "",
        warehouse_id: str = "",
        priority: PurchaseRequisitionPriority = PurchaseRequisitionPriority.MEDIUM,
        required_date: date | None = None,
        currency: str = "USD",
        remarks: str = "",
        status: PurchaseRequisitionStatus = PurchaseRequisitionStatus.DRAFT,
        items: list[PurchaseRequisitionItem] | None = None,
        metadata: dict[str, str] | None = None,
        id: str | None = None,
    ) -> None:
        self.id = id or uuid.uuid4().hex[:12]
        self.pr_number = pr_number
        self.requestor_id = requestor_id
        self.department_id = department_id
        self.warehouse_id = warehouse_id
        self.priority = priority
        self.required_date = required_date
        self.currency = currency
        self.remarks = remarks
        self.status = status
        self.items = list(items) if items else []
        self.metadata = dict(metadata) if metadata else {}
        self.created_at = datetime.now(UTC)
        self.updated_at = datetime.now(UTC)

    @property
    def total_amount(self) -> float:
        """Total estimated value of all line items (before tax)."""
        return sum(item.line_total for item in self.items)

    @property
    def total_tax(self) -> float:
        """Total estimated tax across all line items."""
        return sum(item.tax_amount for item in self.items)

    @property
    def grand_total(self) -> float:
        """Grand total including tax."""
        return self.total_amount + self.total_tax

    @property
    def item_count(self) -> int:
        """Number of line items."""
        return len(self.items)

    @property
    def is_draft(self) -> bool:
        return self.status == PurchaseRequisitionStatus.DRAFT

    @property
    def is_submitted(self) -> bool:
        return self.status == PurchaseRequisitionStatus.SUBMITTED

    @property
    def is_under_review(self) -> bool:
        return self.status == PurchaseRequisitionStatus.UNDER_REVIEW

    @property
    def is_approved(self) -> bool:
        return self.status == PurchaseRequisitionStatus.APPROVED

    @property
    def is_rejected(self) -> bool:
        return self.status == PurchaseRequisitionStatus.REJECTED

    @property
    def is_cancelled(self) -> bool:
        return self.status == PurchaseRequisitionStatus.CANCELLED

    @property
    def is_terminal(self) -> bool:
        """True if the requisition is in a final state."""
        return self.status in (
            PurchaseRequisitionStatus.REJECTED,
            PurchaseRequisitionStatus.CANCELLED,
            PurchaseRequisitionStatus.CONVERTED_TO_RFQ,
        )

    def add_item(self, item: PurchaseRequisitionItem) -> None:
        """Add a line item to the requisition."""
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

    def set_items(self, items: list[PurchaseRequisitionItem]) -> None:
        """Replace the line items on the requisition."""
        self.items = list(items)
        self.updated_at = datetime.now(UTC)

    def to_dict(self) -> dict[str, object]:
        """Serialize to a dictionary for API responses."""
        return {
            "id": self.id,
            "pr_number": self.pr_number,
            "requestor_id": self.requestor_id,
            "department_id": self.department_id,
            "warehouse_id": self.warehouse_id,
            "priority": self.priority.value,
            "required_date": self.required_date.isoformat() if self.required_date else None,
            "currency": self.currency,
            "remarks": self.remarks,
            "status": self.status.value,
            "items": [item.to_dict() for item in self.items],
            "total_amount": self.total_amount,
            "total_tax": self.total_tax,
            "grand_total": self.grand_total,
            "item_count": self.item_count,
            "metadata": self.metadata,
            "created_at": self.created_at.isoformat(),
            "updated_at": self.updated_at.isoformat(),
        }

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, PurchaseRequisition):
            return NotImplemented
        return self.id == other.id

    def __hash__(self) -> int:
        return hash(self.id)

    def __repr__(self) -> str:
        return f"PurchaseRequisition(id={self.id!r}, pr_number={self.pr_number!r}, status={self.status.value})"
