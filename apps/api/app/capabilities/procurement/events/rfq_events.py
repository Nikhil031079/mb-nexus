"""RFQ domain events for MB Nexus.

Typed DomainEvents published when RFQ and supplier quotation state
changes. All inherit the platform DomainEvent base class.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from app.core.events.domain import DomainEvent


@dataclass(frozen=True)
class RFQCreatedEvent(DomainEvent):
    """Published when a new RFQ is created."""

    event_type: str = field(default="procurement.rfq.created", init=False)
    rfq_id: str = ""
    rfq_number: str = ""
    title: str = ""
    purchase_requisition_id: str = ""
    status: str = ""


@dataclass(frozen=True)
class RFQIssuedEvent(DomainEvent):
    """Published when an RFQ is issued to suppliers."""

    event_type: str = field(default="procurement.rfq.issued", init=False)
    rfq_id: str = ""
    rfq_number: str = ""
    issue_date: str = ""
    closing_date: str = ""
    status: str = ""


@dataclass(frozen=True)
class SupplierQuotationSubmittedEvent(DomainEvent):
    """Published when a supplier submits a quotation for an RFQ."""

    event_type: str = field(default="procurement.supplier_quotation.submitted", init=False)
    rfq_id: str = ""
    quotation_id: str = ""
    quotation_number: str = ""
    supplier_id: str = ""
    total_amount: float = 0.0
    status: str = ""


@dataclass(frozen=True)
class RFQClosedEvent(DomainEvent):
    """Published when an RFQ is closed to further quotations."""

    event_type: str = field(default="procurement.rfq.closed", init=False)
    rfq_id: str = ""
    rfq_number: str = ""
    status: str = ""


@dataclass(frozen=True)
class RFQAwardedEvent(DomainEvent):
    """Published when an RFQ is awarded to a winning supplier."""

    event_type: str = field(default="procurement.rfq.awarded", init=False)
    rfq_id: str = ""
    rfq_number: str = ""
    quotation_id: str = ""
    supplier_id: str = ""
    total_amount: float = 0.0
    status: str = ""
