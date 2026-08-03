"""Vendor invoice domain events for MB Nexus.

Typed DomainEvents published when vendor invoice state changes. All
inherit the platform DomainEvent base class.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from app.core.events.domain import DomainEvent


@dataclass(frozen=True)
class VendorInvoiceCreatedEvent(DomainEvent):
    """Published when a new vendor invoice is created."""

    event_type: str = field(default="procurement.vendor_invoice.created", init=False)
    invoice_id: str = ""
    invoice_number: str = ""
    po_id: str = ""
    supplier_id: str = ""
    grn_id: str = ""
    currency: str = ""
    total: float = 0.0
    status: str = ""


@dataclass(frozen=True)
class VendorInvoiceApprovedEvent(DomainEvent):
    """Published when a draft vendor invoice is approved."""

    event_type: str = field(default="procurement.vendor_invoice.approved", init=False)
    invoice_id: str = ""
    invoice_number: str = ""
    po_id: str = ""
    supplier_id: str = ""
    total: float = 0.0
    status: str = ""


@dataclass(frozen=True)
class VendorInvoicePaidEvent(DomainEvent):
    """Published when an approved vendor invoice is marked as paid."""

    event_type: str = field(default="procurement.vendor_invoice.paid", init=False)
    invoice_id: str = ""
    invoice_number: str = ""
    po_id: str = ""
    supplier_id: str = ""
    total: float = 0.0
    status: str = ""


@dataclass(frozen=True)
class VendorInvoiceCancelledEvent(DomainEvent):
    """Published when a vendor invoice is cancelled."""

    event_type: str = field(default="procurement.vendor_invoice.cancelled", init=False)
    invoice_id: str = ""
    invoice_number: str = ""
    po_id: str = ""
    reason: str = ""
    status: str = ""


@dataclass(frozen=True)
class VendorInvoiceCreateFailed(DomainEvent):
    """Published when vendor invoice creation execution fails."""

    event_type: str = field(
        default="procurement.vendor_invoice.create.failed",
        init=False,
    )
    intent_id: str = ""
    error: str = ""


@dataclass(frozen=True)
class VendorInvoiceApproveFailed(DomainEvent):
    """Published when vendor invoice approval execution fails."""

    event_type: str = field(
        default="procurement.vendor_invoice.approve.failed",
        init=False,
    )
    intent_id: str = ""
    invoice_id: str = ""
    error: str = ""


@dataclass(frozen=True)
class VendorInvoicePayFailed(DomainEvent):
    """Published when vendor invoice payment execution fails."""

    event_type: str = field(
        default="procurement.vendor_invoice.pay.failed",
        init=False,
    )
    intent_id: str = ""
    invoice_id: str = ""
    error: str = ""


@dataclass(frozen=True)
class VendorInvoiceCancelFailed(DomainEvent):
    """Published when vendor invoice cancellation execution fails."""

    event_type: str = field(
        default="procurement.vendor_invoice.cancel.failed",
        init=False,
    )
    intent_id: str = ""
    invoice_id: str = ""
    error: str = ""
