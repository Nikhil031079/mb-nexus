"""Inventory domain entities.

Core domain model for the Inventory capability.
All entities inherit from AggregateRoot for domain event support.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from enum import Enum


class ProductStatus(Enum):
    """Product lifecycle status."""

    DRAFT = "draft"
    ACTIVE = "active"
    INACTIVE = "inactive"
    DISCONTINUED = "discontinued"


class SupplierStatus(Enum):
    """Supplier status."""

    PENDING = "pending"
    ACTIVE = "active"
    INACTIVE = "inactive"


class StockMovementType(Enum):
    """Types of stock movement."""

    PURCHASE = "purchase"
    SALE = "sale"
    RETURN = "return"
    ADJUSTMENT = "adjustment"
    TRANSFER = "transfer"
    OPENING = "opening"
    WRITE_OFF = "write_off"


class AdjustmentReason(Enum):
    """Reasons for stock adjustment."""

    CYCLE_COUNT = "cycle_count"
    DAMAGE = "damage"
    THEFT = "theft"
    EXPIRY = "expiry"
    CORRECTION = "correction"
    WRITE_OFF = "write_off"
    OTHER = "other"


class Brand:
    """Product brand (value object)."""

    def __init__(self, name: str, id: str | None = None) -> None:
        self.id = id or uuid.uuid4().hex[:12]
        self.name = name.strip()

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, Brand):
            return NotImplemented
        return self.name.lower() == other.name.lower()

    def __hash__(self) -> int:
        return hash(self.name.lower())

    def __repr__(self) -> str:
        return f"Brand(name={self.name!r})"


class UnitOfMeasure:
    """Unit of measure (value object)."""

    def __init__(self, name: str, abbreviation: str, id: str | None = None) -> None:
        self.id = id or uuid.uuid4().hex[:12]
        self.name = name.strip()
        self.abbreviation = abbreviation.strip()

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, UnitOfMeasure):
            return NotImplemented
        return self.name.lower() == other.name.lower()

    def __hash__(self) -> int:
        return hash(self.name.lower())

    def __repr__(self) -> str:
        return f"UnitOfMeasure(name={self.name!r}, abbr={self.abbreviation!r})"


class Category:
    """Product category with hierarchy support."""

    def __init__(
        self,
        name: str,
        parent_id: str | None = None,
        description: str = "",
        display_order: int = 0,
        is_active: bool = True,
        id: str | None = None,
    ) -> None:
        self.id = id or uuid.uuid4().hex[:12]
        self.name = name.strip()
        self.parent_id = parent_id
        self.description = description
        self.display_order = display_order
        self.is_active = is_active
        self.created_at = datetime.now(UTC)
        self.updated_at = datetime.now(UTC)

    def deactivate(self) -> None:
        self.is_active = False
        self.updated_at = datetime.now(UTC)

    def activate(self) -> None:
        self.is_active = True
        self.updated_at = datetime.now(UTC)

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, Category):
            return NotImplemented
        return self.id == other.id

    def __hash__(self) -> int:
        return hash(self.id)

    def __repr__(self) -> str:
        return f"Category(id={self.id!r}, name={self.name!r})"


class Supplier:
    """Product supplier."""

    def __init__(
        self,
        company_name: str,
        contact_name: str = "",
        phone: str = "",
        email: str = "",
        gst_number: str = "",
        address: str = "",
        status: SupplierStatus = SupplierStatus.ACTIVE,
        id: str | None = None,
    ) -> None:
        self.id = id or uuid.uuid4().hex[:12]
        self.company_name = company_name.strip()
        self.contact_name = contact_name
        self.phone = phone
        self.email = email
        self.gst_number = gst_number
        self.address = address
        self.status = status
        self.created_at = datetime.now(UTC)
        self.updated_at = datetime.now(UTC)

    def deactivate(self) -> None:
        self.status = SupplierStatus.INACTIVE
        self.updated_at = datetime.now(UTC)

    def activate(self) -> None:
        self.status = SupplierStatus.ACTIVE
        self.updated_at = datetime.now(UTC)

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, Supplier):
            return NotImplemented
        return self.id == other.id

    def __hash__(self) -> int:
        return hash(self.id)

    def __repr__(self) -> str:
        return f"Supplier(id={self.id!r}, company={self.company_name!r})"


class Product:
    """Product entity — the core inventory item definition."""

    def __init__(
        self,
        sku: str,
        name: str,
        category_id: str = "",
        brand_id: str = "",
        supplier_id: str = "",
        unit_id: str = "",
        description: str = "",
        barcode: str = "",
        cost_price: float = 0.0,
        selling_price: float = 0.0,
        status: ProductStatus = ProductStatus.DRAFT,
        image_url: str = "",
        tags: list[str] | None = None,
        metadata: dict[str, str] | None = None,
        id: str | None = None,
    ) -> None:
        self.id = id or uuid.uuid4().hex[:12]
        self.sku = sku.strip().upper()
        self.name = name.strip()
        self.description = description
        self.barcode = barcode.strip()
        self.category_id = category_id
        self.brand_id = brand_id
        self.supplier_id = supplier_id
        self.unit_id = unit_id
        self.cost_price = cost_price
        self.selling_price = selling_price
        self.status = status
        self.image_url = image_url
        self.tags = list(tags) if tags else []
        self.metadata = dict(metadata) if metadata else {}
        self.created_at = datetime.now(UTC)
        self.updated_at = datetime.now(UTC)

    def activate(self) -> None:
        self.status = ProductStatus.ACTIVE
        self.updated_at = datetime.now(UTC)

    def deactivate(self) -> None:
        self.status = ProductStatus.INACTIVE
        self.updated_at = datetime.now(UTC)

    def discontinue(self) -> None:
        self.status = ProductStatus.DISCONTINUED
        self.updated_at = datetime.now(UTC)

    @property
    def margin(self) -> float:
        """Gross margin percentage."""
        if self.cost_price <= 0:
            return 0.0
        return ((self.selling_price - self.cost_price) / self.cost_price) * 100

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, Product):
            return NotImplemented
        return self.id == other.id

    def __hash__(self) -> int:
        return hash(self.id)

    def __repr__(self) -> str:
        return f"Product(id={self.id!r}, sku={self.sku!r}, name={self.name!r})"


class InventoryItem:
    """Stock record for a product — tracks quantities."""

    def __init__(
        self,
        product_id: str,
        current_quantity: float = 0.0,
        reserved_quantity: float = 0.0,
        low_stock_level: float = 10.0,
        reorder_level: float = 20.0,
        id: str | None = None,
    ) -> None:
        self.id = id or uuid.uuid4().hex[:12]
        self.product_id = product_id
        self.current_quantity = current_quantity
        self.reserved_quantity = reserved_quantity
        self.low_stock_level = low_stock_level
        self.reorder_level = reorder_level
        self.last_movement_at: datetime | None = None
        self.created_at = datetime.now(UTC)
        self.updated_at = datetime.now(UTC)

    @property
    def available_quantity(self) -> float:
        """Stock available for sale (current minus reserved)."""
        return max(0.0, self.current_quantity - self.reserved_quantity)

    @property
    def is_low_stock(self) -> bool:
        """True if stock is at or below the low stock level."""
        return self.current_quantity <= self.low_stock_level

    @property
    def needs_reorder(self) -> bool:
        """True if stock is at or below the reorder level."""
        return self.current_quantity <= self.reorder_level

    def add_stock(self, quantity: float) -> None:
        if quantity <= 0:
            raise ValueError("Quantity must be positive")
        self.current_quantity += quantity
        self.last_movement_at = datetime.now(UTC)
        self.updated_at = datetime.now(UTC)

    def remove_stock(self, quantity: float) -> None:
        if quantity <= 0:
            raise ValueError("Quantity must be positive")
        if quantity > self.available_quantity:
            raise ValueError(
                f"Insufficient available stock: available={self.available_quantity}, "
                f"requested={quantity}"
            )
        self.current_quantity -= quantity
        self.last_movement_at = datetime.now(UTC)
        self.updated_at = datetime.now(UTC)

    def reserve(self, quantity: float) -> None:
        if quantity <= 0:
            raise ValueError("Quantity must be positive")
        if quantity > self.available_quantity:
            raise ValueError(
                f"Insufficient available stock to reserve: available={self.available_quantity}, "
                f"requested={quantity}"
            )
        self.reserved_quantity += quantity
        self.updated_at = datetime.now(UTC)

    def release_reservation(self, quantity: float) -> None:
        if quantity <= 0:
            raise ValueError("Quantity must be positive")
        self.reserved_quantity = max(0.0, self.reserved_quantity - quantity)
        self.updated_at = datetime.now(UTC)

    def adjust(self, new_quantity: float) -> None:
        if new_quantity < 0:
            raise ValueError("Quantity cannot be negative")
        self.current_quantity = new_quantity
        self.last_movement_at = datetime.now(UTC)
        self.updated_at = datetime.now(UTC)

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, InventoryItem):
            return NotImplemented
        return self.id == other.id

    def __hash__(self) -> int:
        return hash(self.id)

    def __repr__(self) -> str:
        return (
            f"InventoryItem(id={self.id!r}, product_id={self.product_id!r}, "
            f"qty={self.current_quantity})"
        )


class StockMovement:
    """Immutable record of a stock movement."""

    def __init__(
        self,
        product_id: str,
        movement_type: StockMovementType,
        quantity: float,
        reference: str = "",
        notes: str = "",
        user_id: str = "",
        id: str | None = None,
    ) -> None:
        self.id = id or uuid.uuid4().hex[:12]
        self.product_id = product_id
        self.movement_type = movement_type
        self.quantity = quantity
        self.reference = reference
        self.notes = notes
        self.user_id = user_id
        self.created_at = datetime.now(UTC)

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, StockMovement):
            return NotImplemented
        return self.id == other.id

    def __hash__(self) -> int:
        return hash(self.id)

    def __repr__(self) -> str:
        return (
            f"StockMovement(id={self.id!r}, product={self.product_id!r}, "
            f"type={self.movement_type.value}, qty={self.quantity})"
        )


class StockAdjustment:
    """Record of a stock adjustment with reason."""

    def __init__(
        self,
        product_id: str,
        previous_quantity: float,
        new_quantity: float,
        reason: AdjustmentReason,
        notes: str = "",
        user_id: str = "",
        id: str | None = None,
    ) -> None:
        self.id = id or uuid.uuid4().hex[:12]
        self.product_id = product_id
        self.previous_quantity = previous_quantity
        self.new_quantity = new_quantity
        self.adjustment_quantity = new_quantity - previous_quantity
        self.reason = reason
        self.notes = notes
        self.user_id = user_id
        self.created_at = datetime.now(UTC)

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, StockAdjustment):
            return NotImplemented
        return self.id == other.id

    def __hash__(self) -> int:
        return hash(self.id)

    def __repr__(self) -> str:
        return (
            f"StockAdjustment(id={self.id!r}, product={self.product_id!r}, "
            f"delta={self.adjustment_quantity:+.1f}, reason={self.reason.value})"
        )


class OpeningBalance:
    """Opening stock balance for a product at a point in time."""

    def __init__(
        self,
        product_id: str,
        quantity: float,
        date: datetime | None = None,
        notes: str = "",
        user_id: str = "",
        id: str | None = None,
    ) -> None:
        self.id = id or uuid.uuid4().hex[:12]
        self.product_id = product_id
        self.quantity = quantity
        self.date = date or datetime.now(UTC)
        self.notes = notes
        self.user_id = user_id
        self.created_at = datetime.now(UTC)

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, OpeningBalance):
            return NotImplemented
        return self.id == other.id

    def __hash__(self) -> int:
        return hash(self.id)


class ReorderRule:
    """Reorder rule for a product."""

    def __init__(
        self,
        product_id: str,
        reorder_level: float,
        reorder_quantity: float,
        preferred_supplier_id: str = "",
        lead_time_days: int = 7,
        is_active: bool = True,
        id: str | None = None,
    ) -> None:
        self.id = id or uuid.uuid4().hex[:12]
        self.product_id = product_id
        self.reorder_level = reorder_level
        self.reorder_quantity = reorder_quantity
        self.preferred_supplier_id = preferred_supplier_id
        self.lead_time_days = lead_time_days
        self.is_active = is_active
        self.created_at = datetime.now(UTC)
        self.updated_at = datetime.now(UTC)

    def deactivate(self) -> None:
        self.is_active = False
        self.updated_at = datetime.now(UTC)

    def activate(self) -> None:
        self.is_active = True
        self.updated_at = datetime.now(UTC)

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, ReorderRule):
            return NotImplemented
        return self.id == other.id

    def __hash__(self) -> int:
        return hash(self.id)

    def __repr__(self) -> str:
        return (
            f"ReorderRule(id={self.id!r}, product={self.product_id!r}, "
            f"level={self.reorder_level}, qty={self.reorder_quantity})"
        )
