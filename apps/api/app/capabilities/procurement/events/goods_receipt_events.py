"""Goods receipt domain events for MB Nexus.

Typed DomainEvents published when goods receipt state changes. All
inherit the platform DomainEvent base class.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from app.core.events.domain import DomainEvent


@dataclass(frozen=True)
class GoodsReceiptCreatedEvent(DomainEvent):
    """Published when a new goods receipt is created."""

    event_type: str = field(default="procurement.goods_receipt.created", init=False)
    grn_id: str = ""
    grn_number: str = ""
    po_id: str = ""
    supplier_id: str = ""
    warehouse_id: str = ""
    total_received: float = 0.0
    status: str = ""


@dataclass(frozen=True)
class GoodsReceiptReceivedEvent(DomainEvent):
    """Published when a draft goods receipt is received into stock."""

    event_type: str = field(default="procurement.goods_receipt.received", init=False)
    grn_id: str = ""
    grn_number: str = ""
    po_id: str = ""
    supplier_id: str = ""
    received_date: str = ""
    total_accepted: float = 0.0
    total_rejected: float = 0.0
    status: str = ""


@dataclass(frozen=True)
class GoodsReceiptCompletedEvent(DomainEvent):
    """Published when a received goods receipt is completed."""

    event_type: str = field(default="procurement.goods_receipt.completed", init=False)
    grn_id: str = ""
    grn_number: str = ""
    po_id: str = ""
    status: str = ""


@dataclass(frozen=True)
class GoodsReceiptCancelledEvent(DomainEvent):
    """Published when a goods receipt is cancelled."""

    event_type: str = field(default="procurement.goods_receipt.cancelled", init=False)
    grn_id: str = ""
    grn_number: str = ""
    po_id: str = ""
    reason: str = ""
    status: str = ""


@dataclass(frozen=True)
class GoodsReceiptCreateFailed(DomainEvent):
    """Published when goods receipt creation execution fails."""

    event_type: str = field(
        default="procurement.goods_receipt.create.failed",
        init=False,
    )
    intent_id: str = ""
    error: str = ""


@dataclass(frozen=True)
class GoodsReceiptReceiveFailed(DomainEvent):
    """Published when goods receipt receiving execution fails."""

    event_type: str = field(
        default="procurement.goods_receipt.receive.failed",
        init=False,
    )
    intent_id: str = ""
    grn_id: str = ""
    error: str = ""


@dataclass(frozen=True)
class GoodsReceiptCompleteFailed(DomainEvent):
    """Published when goods receipt completion execution fails."""

    event_type: str = field(
        default="procurement.goods_receipt.complete.failed",
        init=False,
    )
    intent_id: str = ""
    grn_id: str = ""
    error: str = ""


@dataclass(frozen=True)
class GoodsReceiptCancelFailed(DomainEvent):
    """Published when goods receipt cancellation execution fails."""

    event_type: str = field(
        default="procurement.goods_receipt.cancel.failed",
        init=False,
    )
    intent_id: str = ""
    grn_id: str = ""
    error: str = ""
