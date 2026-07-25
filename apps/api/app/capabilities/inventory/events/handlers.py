"""Event handlers for inventory events.

Registers handlers with the EventBus for audit logging and metrics.
"""

from __future__ import annotations

from app.capabilities.inventory.domain.events import (
    InventoryEvent,
)
from app.core.audit.service import AuditService
from app.core.events.bus import EventBus
from app.core.metrics.service import MetricsService


def register_inventory_handlers(
    event_bus: EventBus,
    audit_service: AuditService,
    metrics_service: MetricsService,
) -> None:
    """Register all inventory event handlers."""

    def _on_inventory_event(event: InventoryEvent) -> None:
        audit_service.record(
            action=f"inventory.{event.event_type.split('.')[-1]}",
            resource_type=event.entity_type,
            resource_id=event.entity_id,
            details=event.data,
        )
        metrics_service.increment(f"inventory.events.{event.event_type}")

    for event_type in [
        "inventory.category_created",
        "inventory.category_updated",
        "inventory.category_deleted",
        "inventory.product_created",
        "inventory.product_updated",
        "inventory.product_deleted",
        "inventory.supplier_created",
        "inventory.supplier_updated",
        "inventory.supplier_deleted",
        "inventory.stock_added",
        "inventory.stock_removed",
        "inventory.stock_adjusted",
        "inventory.low_stock_detected",
    ]:
        event_bus.subscribe(event_type, _on_inventory_event)
