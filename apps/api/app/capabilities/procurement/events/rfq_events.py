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
class RFQUpdatedEvent(DomainEvent):
    """Published when an RFQ is updated."""

    event_type: str = field(default="procurement.rfq.updated", init=False)
    rfq_id: str = ""
    rfq_number: str = ""
    title: str = ""
    issue_date: str = ""
    closing_date: str = ""
    currency: str = ""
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


@dataclass(frozen=True)
class RFQCreateFailed(DomainEvent):
    """Published when RFQ creation execution fails."""

    event_type: str = field(default="procurement.rfq.create.failed", init=False)
    intent_id: str = ""
    error: str = ""


@dataclass(frozen=True)
class RFQIssueFailed(DomainEvent):
    """Published when RFQ issuance execution fails."""

    event_type: str = field(default="procurement.rfq.issue.failed", init=False)
    intent_id: str = ""
    rfq_id: str = ""
    error: str = ""


@dataclass(frozen=True)
class SupplierQuotationSubmitFailed(DomainEvent):
    """Published when supplier quotation submission execution fails."""

    event_type: str = field(
        default="procurement.supplier_quotation.submit.failed",
        init=False,
    )
    intent_id: str = ""
    rfq_id: str = ""
    supplier_id: str = ""
    error: str = ""


@dataclass(frozen=True)
class RFQUpdateFailed(DomainEvent):
    """Published when RFQ update execution fails."""

    event_type: str = field(default="procurement.rfq.update.failed", init=False)
    intent_id: str = ""
    rfq_id: str = ""
    error: str = ""


@dataclass(frozen=True)
class RFQCloseFailed(DomainEvent):
    """Published when RFQ close execution fails."""

    event_type: str = field(default="procurement.rfq.close.failed", init=False)
    intent_id: str = ""
    rfq_id: str = ""
    error: str = ""


@dataclass(frozen=True)
class RFQAwardFailed(DomainEvent):
    """Published when RFQ award execution fails."""

    event_type: str = field(default="procurement.rfq.award.failed", init=False)
    intent_id: str = ""
    rfq_id: str = ""
    quotation_id: str = ""
    error: str = ""
