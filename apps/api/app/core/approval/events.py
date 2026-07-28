"""Approval domain events for MB Nexus.

Typed DomainEvents published by the ApprovalEngine during processing.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from app.core.events.domain import DomainEvent


@dataclass(frozen=True)
class ApprovalRequested(DomainEvent):
    """Published when an approval request is created."""

    event_type: str = field(default="approval.requested", init=False)
    approval_request_id: str = ""
    intent_id: str = ""
    intent_type: str = ""
    required_levels: int = 0


@dataclass(frozen=True)
class ApprovalGranted(DomainEvent):
    """Published when an approver approves."""

    event_type: str = field(default="approval.granted", init=False)
    approval_request_id: str = ""
    intent_id: str = ""
    approver_id: str = ""
    level: int = 0


@dataclass(frozen=True)
class ApprovalRejected(DomainEvent):
    """Published when an approver rejects."""

    event_type: str = field(default="approval.rejected", init=False)
    approval_request_id: str = ""
    intent_id: str = ""
    approver_id: str = ""
    reason: str = ""


@dataclass(frozen=True)
class ApprovalDelegated(DomainEvent):
    """Published when an approver delegates their approval."""

    event_type: str = field(default="approval.delegated", init=False)
    approval_request_id: str = ""
    intent_id: str = ""
    approver_id: str = ""
    delegated_to: str = ""


@dataclass(frozen=True)
class ApprovalCompleted(DomainEvent):
    """Published when all required approvals are received."""

    event_type: str = field(default="approval.completed", init=False)
    approval_request_id: str = ""
    intent_id: str = ""
    intent_type: str = ""
    total_decisions: int = 0
