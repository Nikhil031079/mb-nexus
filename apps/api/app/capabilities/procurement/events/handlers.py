"""Event handlers for procurement events.

Registers handlers with the EventBus for audit logging and metrics.
"""

from __future__ import annotations

from app.capabilities.procurement.domain.events import (
    ProcurementEvent,
)
from app.core.audit.service import AuditService
from app.core.events.bus import EventBus
from app.core.metrics.service import MetricsService


def register_procurement_handlers(
    event_bus: EventBus,
    audit_service: AuditService,
    metrics_service: MetricsService,
) -> None:
    """Register all procurement event handlers."""

    def _on_procurement_event(event: ProcurementEvent) -> None:
        audit_service.record(
            action=f"procurement.{event.event_type.split('.')[-1]}",
            resource_type=event.entity_type,
            resource_id=event.entity_id,
            details=event.data,
        )
        metrics_service.increment(f"procurement.events.{event.event_type}")

    for event_type in [
        "procurement.supplier_created",
        "procurement.supplier_updated",
        "procurement.supplier_deleted",
        "procurement.supplier_activated",
        "procurement.supplier_deactivated",
        "procurement.supplier_blacklisted",
    ]:
        event_bus.subscribe(event_type, _on_procurement_event)


def register_purchase_requisition_handlers(
    event_bus: EventBus,
    audit_service: AuditService,
    metrics_service: MetricsService,
) -> None:
    """Register purchase requisition event handlers (Sprint 4.1 M2)."""

    def _on_requisition_event(event: object) -> None:
        event_type = getattr(event, "event_type", "procurement.requisition.unknown")
        intent_id = getattr(event, "intent_id", "")
        requisition_id = getattr(event, "requisition_id", "")
        resource_id = requisition_id or intent_id
        audit_service.record(
            action=f"procurement.{event_type.split('.')[-1]}",
            resource_type="purchase_requisition" if requisition_id else "intent",
            resource_id=resource_id,
            details={"intent_id": intent_id},
        )
        metrics_service.increment(f"procurement.events.{event_type}")

    for event_type in [
        "procurement.requisition.create.requested",
        "procurement.requisition.submit.requested",
        "procurement.requisition.cancel.requested",
        "procurement.requisition.created",
        "procurement.requisition.updated",
        "procurement.requisition.submitted",
        "procurement.requisition.approved",
        "procurement.requisition.rejected",
        "procurement.requisition.cancelled",
        "procurement.requisition.create.failed",
        "procurement.requisition.submit.failed",
        "procurement.requisition.cancel.failed",
    ]:
        event_bus.subscribe(event_type, _on_requisition_event)
