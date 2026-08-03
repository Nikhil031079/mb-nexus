"""Purchase order domain events for MB Nexus.

Typed DomainEvents published when purchase order state changes. All
inherit the platform DomainEvent base class.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from app.core.events.domain import DomainEvent


@dataclass(frozen=True)
class PurchaseOrderCreatedEvent(DomainEvent):
    """Published when a new purchase order is created."""

    event_type: str = field(default="procurement.purchase_order.created", init=False)
    po_id: str = ""
    po_number: str = ""
    supplier_id: str = ""
    purchase_requisition_id: str = ""
    quotation_id: str = ""
    total_amount: float = 0.0
    status: str = ""


@dataclass(frozen=True)
class PurchaseOrderIssuedEvent(DomainEvent):
    """Published when a purchase order is issued to a supplier."""

    event_type: str = field(default="procurement.purchase_order.issued", init=False)
    po_id: str = ""
    po_number: str = ""
    supplier_id: str = ""
    order_date: str = ""
    expected_delivery: str = ""
    status: str = ""


@dataclass(frozen=True)
class PurchaseOrderCancelledEvent(DomainEvent):
    """Published when a purchase order is cancelled."""

    event_type: str = field(default="procurement.purchase_order.cancelled", init=False)
    po_id: str = ""
    po_number: str = ""
    supplier_id: str = ""
    reason: str = ""
    status: str = ""


@dataclass(frozen=True)
class PurchaseOrderClosedEvent(DomainEvent):
    """Published when a purchase order is closed."""

    event_type: str = field(default="procurement.purchase_order.closed", init=False)
    po_id: str = ""
    po_number: str = ""
    supplier_id: str = ""
    status: str = ""


@dataclass(frozen=True)
class PurchaseOrderCreateFailed(DomainEvent):
    """Published when purchase order creation execution fails."""

    event_type: str = field(
        default="procurement.purchase_order.create.failed",
        init=False,
    )
    intent_id: str = ""
    error: str = ""


@dataclass(frozen=True)
class PurchaseOrderIssueFailed(DomainEvent):
    """Published when purchase order issuance execution fails."""

    event_type: str = field(
        default="procurement.purchase_order.issue.failed",
        init=False,
    )
    intent_id: str = ""
    po_id: str = ""
    error: str = ""


@dataclass(frozen=True)
class PurchaseOrderCancelFailed(DomainEvent):
    """Published when purchase order cancellation execution fails."""

    event_type: str = field(
        default="procurement.purchase_order.cancel.failed",
        init=False,
    )
    intent_id: str = ""
    po_id: str = ""
    error: str = ""


@dataclass(frozen=True)
class PurchaseOrderCloseFailed(DomainEvent):
    """Published when purchase order closure execution fails."""

    event_type: str = field(
        default="procurement.purchase_order.close.failed",
        init=False,
    )
    intent_id: str = ""
    po_id: str = ""
    error: str = ""
