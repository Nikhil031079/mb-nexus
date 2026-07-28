"""Inventory intent domain events for MB Nexus.

Typed DomainEvents published during the inventory stock adjustment
intent pipeline. Use the platform DomainEvent base class.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from app.core.events.domain import DomainEvent


@dataclass(frozen=True)
class InventoryStockAdjustmentRequested(DomainEvent):
    """Published when an inventory stock adjustment intent is created."""

    event_type: str = field(default="inventory.stock_adjustment.requested", init=False)
    intent_id: str = ""
    product_id: str = ""
    quantity: float = 0.0
    adjustment_type: str = ""
    reason: str = ""


@dataclass(frozen=True)
class InventoryStockAdjusted(DomainEvent):
    """Published after stock is successfully adjusted via intent pipeline."""

    event_type: str = field(default="inventory.stock_adjustment.adjusted", init=False)
    intent_id: str = ""
    product_id: str = ""
    previous_quantity: float = 0.0
    new_quantity: float = 0.0
    adjustment_id: str = ""


@dataclass(frozen=True)
class InventoryStockAdjustmentFailed(DomainEvent):
    """Published when stock adjustment execution fails."""

    event_type: str = field(default="inventory.stock_adjustment.failed", init=False)
    intent_id: str = ""
    product_id: str = ""
    error: str = ""
