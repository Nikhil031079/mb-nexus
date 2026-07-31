"""Procurement intent domain events for MB Nexus.

Typed DomainEvents published during the procurement supplier creation
intent pipeline. Use the platform DomainEvent base class.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from app.core.events.domain import DomainEvent


@dataclass(frozen=True)
class ProcurementSupplierCreateRequested(DomainEvent):
    """Published when a supplier creation intent is created."""

    event_type: str = field(default="procurement.supplier.create.requested", init=False)
    intent_id: str = ""
    company_name: str = ""
    email: str = ""
    credit_limit: float = 0.0
    payment_terms: str = ""


@dataclass(frozen=True)
class ProcurementSupplierCreated(DomainEvent):
    """Published after a supplier is successfully created via the intent pipeline."""

    event_type: str = field(default="procurement.supplier.created", init=False)
    intent_id: str = ""
    supplier_id: str = ""
    company_name: str = ""
    status: str = ""


@dataclass(frozen=True)
class ProcurementSupplierCreateFailed(DomainEvent):
    """Published when supplier creation execution fails."""

    event_type: str = field(default="procurement.supplier.create.failed", init=False)
    intent_id: str = ""
    company_name: str = ""
    error: str = ""


@dataclass(frozen=True)
class ProcurementRequisitionCreateRequested(DomainEvent):
    """Published when a purchase requisition creation intent is created."""

    event_type: str = field(default="procurement.requisition.create.requested", init=False)
    intent_id: str = ""
    requestor_id: str = ""
    department_id: str = ""
    warehouse_id: str = ""
    total_amount: float = 0.0
    priority: str = "medium"


@dataclass(frozen=True)
class ProcurementRequisitionSubmitRequested(DomainEvent):
    """Published when a purchase requisition submission intent is created."""

    event_type: str = field(default="procurement.requisition.submit.requested", init=False)
    intent_id: str = ""
    requisition_id: str = ""
    requestor_id: str = ""
    total_amount: float = 0.0


@dataclass(frozen=True)
class ProcurementRequisitionCancelRequested(DomainEvent):
    """Published when a purchase requisition cancellation intent is created."""

    event_type: str = field(default="procurement.requisition.cancel.requested", init=False)
    intent_id: str = ""
    requisition_id: str = ""
    reason: str = ""


@dataclass(frozen=True)
class ProcurementRequisitionCreated(DomainEvent):
    """Published after a purchase requisition is created via the intent pipeline."""

    event_type: str = field(default="procurement.requisition.created", init=False)
    intent_id: str = ""
    requisition_id: str = ""
    pr_number: str = ""
    requestor_id: str = ""
    status: str = ""
    total_amount: float = 0.0


@dataclass(frozen=True)
class ProcurementRequisitionUpdated(DomainEvent):
    """Published after a purchase requisition draft is updated."""

    event_type: str = field(default="procurement.requisition.updated", init=False)
    intent_id: str = ""
    requisition_id: str = ""
    pr_number: str = ""
    status: str = ""


@dataclass(frozen=True)
class ProcurementRequisitionSubmitted(DomainEvent):
    """Published when a purchase requisition is submitted for review."""

    event_type: str = field(default="procurement.requisition.submitted", init=False)
    intent_id: str = ""
    requisition_id: str = ""
    pr_number: str = ""
    status: str = ""


@dataclass(frozen=True)
class ProcurementRequisitionApproved(DomainEvent):
    """Published when a purchase requisition is fully approved."""

    event_type: str = field(default="procurement.requisition.approved", init=False)
    intent_id: str = ""
    requisition_id: str = ""
    pr_number: str = ""
    status: str = ""


@dataclass(frozen=True)
class ProcurementRequisitionRejected(DomainEvent):
    """Published when a purchase requisition is rejected."""

    event_type: str = field(default="procurement.requisition.rejected", init=False)
    intent_id: str = ""
    requisition_id: str = ""
    reason: str = ""


@dataclass(frozen=True)
class ProcurementRequisitionCancelled(DomainEvent):
    """Published when a purchase requisition is cancelled."""

    event_type: str = field(default="procurement.requisition.cancelled", init=False)
    intent_id: str = ""
    requisition_id: str = ""
    reason: str = ""


@dataclass(frozen=True)
class ProcurementRequisitionCreateFailed(DomainEvent):
    """Published when purchase requisition creation execution fails."""

    event_type: str = field(default="procurement.requisition.create.failed", init=False)
    intent_id: str = ""
    error: str = ""


@dataclass(frozen=True)
class ProcurementRequisitionSubmitFailed(DomainEvent):
    """Published when purchase requisition submission execution fails."""

    event_type: str = field(default="procurement.requisition.submit.failed", init=False)
    intent_id: str = ""
    requisition_id: str = ""
    error: str = ""


@dataclass(frozen=True)
class ProcurementRequisitionCancelFailed(DomainEvent):
    """Published when purchase requisition cancellation execution fails."""

    event_type: str = field(default="procurement.requisition.cancel.failed", init=False)
    intent_id: str = ""
    requisition_id: str = ""
    error: str = ""
