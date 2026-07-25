"""Inventory domain events.

Events published when inventory state changes.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any


@dataclass(frozen=True)
class InventoryEvent:
    """Base class for all inventory events."""

    event_type: str
    entity_type: str = ""
    entity_id: str = ""
    timestamp: datetime = field(default_factory=lambda: datetime.now(UTC))
    data: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class CategoryCreated(InventoryEvent):
    """Raised when a new category is created."""

    event_type: str = "inventory.category_created"


@dataclass(frozen=True)
class CategoryUpdated(InventoryEvent):
    """Raised when a category is updated."""

    event_type: str = "inventory.category_updated"


@dataclass(frozen=True)
class CategoryDeleted(InventoryEvent):
    """Raised when a category is deleted."""

    event_type: str = "inventory.category_deleted"


@dataclass(frozen=True)
class ProductCreated(InventoryEvent):
    """Raised when a new product is created."""

    event_type: str = "inventory.product_created"


@dataclass(frozen=True)
class ProductUpdated(InventoryEvent):
    """Raised when a product is updated."""

    event_type: str = "inventory.product_updated"


@dataclass(frozen=True)
class ProductDeleted(InventoryEvent):
    """Raised when a product is deleted."""

    event_type: str = "inventory.product_deleted"


@dataclass(frozen=True)
class SupplierCreated(InventoryEvent):
    """Raised when a new supplier is created."""

    event_type: str = "inventory.supplier_created"


@dataclass(frozen=True)
class SupplierUpdated(InventoryEvent):
    """Raised when a supplier is updated."""

    event_type: str = "inventory.supplier_updated"


@dataclass(frozen=True)
class SupplierDeleted(InventoryEvent):
    """Raised when a supplier is deleted."""

    event_type: str = "inventory.supplier_deleted"


@dataclass(frozen=True)
class StockAdded(InventoryEvent):
    """Raised when stock is added to inventory."""

    event_type: str = "inventory.stock_added"


@dataclass(frozen=True)
class StockRemoved(InventoryEvent):
    """Raised when stock is removed from inventory."""

    event_type: str = "inventory.stock_removed"


@dataclass(frozen=True)
class StockAdjusted(InventoryEvent):
    """Raised when stock is adjusted (correction, write-off, etc.)."""

    event_type: str = "inventory.stock_adjusted"


@dataclass(frozen=True)
class LowStockDetected(InventoryEvent):
    """Raised when stock falls below the reorder level."""

    event_type: str = "inventory.low_stock_detected"
